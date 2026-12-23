"""A lab image must not take a kernel that was built without its live access."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from unixnu import payload
from unixnu.util import Error

MARKS = ['bench side', 'driver side']


class LiveKernelTests(unittest.TestCase):
    def check(self, content, live):
        with tempfile.TemporaryDirectory() as directory:
            kernel = Path(directory) / 'kernel.macho'
            kernel.write_bytes(content)
            with patch.dict(os.environ, {'UNIXNU_LIVE_ACCESS': live}):
                payload.check_live_kernel(kernel, MARKS)

    def test_complete_kernel_is_taken(self):
        self.check(b'..bench side\0..driver side\0', 'key.pub')

    def test_each_missing_part_is_refused_and_named(self):
        for content, missing in ((b'bench side', 'driver side'), (b'driver side', 'bench side')):
            with self.assertRaisesRegex(Error, missing):
                self.check(content, 'key.pub')

    def test_without_live_access_any_kernel_is_taken(self):
        self.check(b'', '')


if __name__ == '__main__':
    unittest.main()
