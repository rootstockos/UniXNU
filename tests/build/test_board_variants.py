"""board.toml [variants."<name>"] and --variant."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from unixnu import profiles  # noqa: E402
from unixnu.config import load_toml  # noqa: E402
from unixnu.util import Error  # noqa: E402

BOARD = """
[board]
name = "phone"
soc_source = "soc"
os_profile = "one"
[userdata]
first_lba = 1
last_lba = 10
[os_overrides."one".payload]
data = 1
args = ["a"]
"""
VARIANT = """
[variants."big".board]
name = "phone-big"
[variants."big".userdata]
last_lba = 20
[variants."big".os_overrides."one".payload]
data = 2
[variants."big".os_overrides."two".payload]
data = 3
"""


class BoardVariants(unittest.TestCase):
    def load(self, board, variant=None):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            for part in ('profiles/os/one', 'profiles/arch/arm64', 'soc', 'device'):
                (root / part).mkdir(parents=True)
            for part in ('profiles/os/one/profile.toml', 'profiles/arch/arm64/profile.toml', 'soc/soc.toml'):
                (root / part).write_text('')
            (root / 'device/board.toml').write_text(board)
            ctx = SimpleNamespace(root=root, device=root / 'device', raw_board=load_toml(root / 'device/board.toml'),
                                  args=SimpleNamespace(os=None, variant=variant))
            with mock.patch('unixnu.feeds.resolve_soc', return_value=SimpleNamespace(path=root / 'soc')):
                return profiles.load(ctx)

    def test_without_the_option_the_board_is_unchanged(self):
        self.assertEqual(self.load(BOARD + VARIANT), self.load(BOARD))

    def test_variant_and_its_os_overrides_win(self):
        board = self.load(BOARD + VARIANT, 'big')
        self.assertEqual(board['board']['name'], 'phone-big')
        self.assertEqual(board['userdata'], {'first_lba': 1, 'last_lba': 20})
        self.assertEqual(board['payload'], {'data': 2, 'args': ['a']})
        self.assertNotIn('variants', board)

    def test_unknown_variant_is_refused(self):
        with self.assertRaisesRegex(Error, 'board.toml has big'):
            self.load(BOARD + VARIANT, 'small')
        with self.assertRaisesRegex(Error, 'no variants'):
            self.load(BOARD, 'big')


if __name__ == '__main__':
    unittest.main()
