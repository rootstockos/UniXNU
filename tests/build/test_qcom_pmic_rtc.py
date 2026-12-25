"""QcomPmicRtc reads the clock chip's counter through a made-up SPMI arbiter that answers wrongly in planted ways."""
from pathlib import Path
import os
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
DRIVER = Path(os.environ.get('QCOM_PMIC_RTC', ROOT / 'drivers/QcomPmicRtc/QcomPmicRtc.cpp'))

HOST = r'''
#include <cstdint>
#include <cstdio>
#include <cstdarg>
#include <cstring>
extern "C" { volatile int32_t qcom_pmic_rtc_stats[8] = {}; }
struct IOLock {};
static void IOLockLock (IOLock *) {}
static void IOLockUnlock (IOLock *) {}
static unsigned lines;
static void IOLog (const char *, ...) { ++lines; }

// The arbiter's channel: a command is answered `takes` us later. Plans are bits by command number.
static struct Hardware {
  uint64_t now, second;            // us; when the counter ticks next to `counter`
  uint32_t counter, status, data, pendingData, pendingStatus;
  uint64_t ready; bool pending;
  unsigned commands, takes;
  uint32_t stale, sticky, shortened, torn, wrong, error, silent;   // plans
  uint32_t at (uint64_t t) const { return counter + (t >= second ? 1 + (uint32_t)((t - second) / 1000000) : 0); }
  static bool on (uint32_t plan, unsigned n) { return n < 32 ? plan >> n & 1 : plan >> 31; }
  void command (uint32_t cmd) {
    unsigned n = commands++, bytes = (cmd & 7) + 1;
    uint32_t reg = cmd >> 4 & 0xff, value = reg == 0x46 ? 0x80 : at (now);
    if (cmd >> 27 != 1 || (reg != 0x46 && reg != 0x48)) { printf ("odd command %08x\n", cmd); }
    if (on (torn, n)) { value = (value & ~0xffu) | ((value - 1) & 0xff); }     // low byte from before the carry
    if (on (wrong, n)) { value = value * 2654435761u + n * 977; }
    if (bytes < 4) { value &= (1u << 8 * bytes) - 1; }
    if (on (shortened, n)) { value &= 0xff; }
    pendingData = value; pendingStatus = on (error, n) ? 0x5 : 0x1; pending = !on (silent, n); ready = now + takes;
    if (!on (stale, n) && !on (sticky, n)) { status = 0; }                    // else the old Done stands
  }
  void run () { if (pending && now >= ready) { status = pendingStatus; data = pendingData; pending = false; } }
} hw;
static void IODelay (unsigned us) { hw.now += us; }
struct Register {
  unsigned index;
  void operator= (uint32_t value) { if (index == 0) { hw.command (value); } }
  operator uint32_t () const { hw.run (); return index == 2 ? hw.status : index == 6 ? hw.data : 0; }
};
struct Channel { Register operator[] (unsigned index) const { return Register {index}; } };
namespace {
@CONSTANTS@
}
struct QcomPmicRtc {
  Channel channel_; uint8_t base_ = 0; IOLock *lock_ = nullptr;
  int read (uint8_t reg, uint8_t count, uint32_t *value);
  bool counter (uint32_t *seconds);
};
@READ@
@COUNTER@

static int bad;
static const uint32_t kNow = 0x121101;
// One reading in the middle of a start: the control register and an earlier counter were read before.
// expect: the counter, or 0 for "no reading".
static void check (const char *name, void (*plant) (), uint32_t expect, unsigned mostCommands, uint32_t start = kNow)
{
  hw = Hardware (); hw.counter = start - 30; hw.second = 1u << 30; hw.takes = 5; lines = 0;
  QcomPmicRtc rtc; uint32_t value = 0, seconds = 0;
  if (rtc.read (kRtcCtrl, 1, &value) != 0 || value != 0x80 || !rtc.counter (&seconds)) { ++bad; printf ("no start: %s\n", name); return; }
  rtc.read (kRtcRead, 1, &value);                   // the worst leftover: a counter's lowest byte
  hw.counter = start; hw.commands = 0; lines = 0;
  plant ();
  seconds = 0; uint64_t from = hw.now;
  bool ok = rtc.counter (&seconds);
  if (ok != (expect != 0) || seconds != expect || hw.commands > mostCommands || hw.now - from > 6000 || (!ok && lines == 0)) {
    ++bad; printf ("%s: %s %#x after %u commands, %llu us\n", name, ok ? "read" : "no reading", seconds, hw.commands, (unsigned long long)(hw.now - from));
  }
}
int main ()
{
  check ("nothing wrong", [] {}, kNow, 2);
  check ("an answer before the first look", [] { hw.takes = 0; }, kNow, 2);
  check ("the old Done stands, once", [] { hw.stale = 1; }, kNow, 2);
  check ("the old Done stands, every time", [] { hw.stale = ~0u; }, kNow, 2);
  check ("Done never goes away", [] { hw.sticky = ~0u; hw.takes = 15; }, kNow, 2);
  check ("the old Done stands for longer than we wait", [] { hw.stale = 1; hw.takes = 60; }, kNow, 3);
  check ("only the lowest byte, once", [] { hw.shortened = 1; }, kNow, 3);
  check ("only the lowest byte, the second time", [] { hw.shortened = 2; }, kNow, 4);
  check ("a wrong first read", [] { hw.wrong = 1; }, kNow, 3);
  check ("right, wrong, right, right", [] { hw.wrong = 2; }, kNow, 4);
  check ("every second read wrong", [] { hw.wrong = 0xaaaaaaaa; }, 0, 5);
  check ("every read wrong", [] { hw.wrong = ~0u; }, 0, 5);
  check ("one failed transfer", [] { hw.error = 1; }, kNow, 3);
  check ("a failed transfer between two wrong reads", [] { hw.shortened = 5; hw.error = 2; }, kNow, 5);
  check ("every transfer fails", [] { hw.error = ~0u; }, 0, 5);
  check ("no answer at all", [] { hw.silent = ~0u; }, 0, 5);
  check ("a second passes between the reads", [] { hw.second = hw.now + 3; }, kNow + 1, 2);
  check ("a carry torn in the first read", [] { hw.torn = 1; }, 0x121100, 3, 0x121100);
  check ("a carry torn in the second read", [] { hw.torn = 2; }, 0x121100, 4, 0x121100);
  check ("the lowest byte goes round", [] { hw.second = hw.now + 3; }, 0x121100, 2, 0x1210ff);
  return bad != 0;
}
'''


def cut(source, start, end='\n}\n'):
    at = source.index(start)
    return source[at:source.index(end, at) + len(end)]


class QcomPmicRtcTest(unittest.TestCase):
    source = DRIVER.read_text()

    def run_host(self, source):
        constants = '\n'.join(re.findall(r'^constexpr (?:unsigned|uint\d+_t) .*;.*$', source, re.M))
        host = HOST.replace('@CONSTANTS@', constants).replace('@READ@', cut(source, 'int QcomPmicRtc::read (')) \
            .replace('@COUNTER@', cut(source, 'bool QcomPmicRtc::counter ('))
        with tempfile.TemporaryDirectory() as out:
            path = Path(out, 'host.cpp')
            path.write_text(host)
            subprocess.run([os.environ.get('CXX', 'c++'), '-std=c++17', '-Wall', '-Wno-unused', '-fsanitize=undefined', '-o',
                            Path(out, 'host'), path], check=True)
            return subprocess.run([Path(out, 'host')], capture_output=True, text=True)

    def test_planted_faults(self):
        result = self.run_host(self.source)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_every_rule_is_needed(self):
        for name, old, new in (
                ('waiting for Done to clear', 'cleared || poll >= kStandingDone', 'true'),
                ('taking a Done that stands', 'cleared || poll >= kStandingDone', 'cleared'),
                ('two reads that agree', 'paired && value - last <= 1', 'paired'),
                ('one second between them', 'value - last <= 1', 'value == last'),
                ('forgetting the read before a failed one', 'paired = false;\n      continue', 'continue'),
                ('the end after some reads', 'kCounterReads = 5', 'kCounterReads = 50')):
            with self.subTest(name):
                self.assertEqual(self.source.count(old), 1, old)
                self.assertNotEqual(self.run_host(self.source.replace(old, new)).returncode, 0, 'not noticed')


if __name__ == '__main__':
    unittest.main()
