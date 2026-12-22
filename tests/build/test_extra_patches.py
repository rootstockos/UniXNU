#!/usr/bin/env python3
"""UNIXNU_EXTRA_PATCHES comes after the board's series, and never in CI."""
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from unixnu import patches
from unixnu.util import Error


class ExtraPatches(unittest.TestCase):
    def plan(self, **environment):
        base = {name: value for name, value in os.environ.items() if name not in ('CI', 'GITHUB_ACTIONS', 'UNIXNU_EXTRA_PATCHES')}
        with tempfile.TemporaryDirectory() as directory, mock.patch.dict(os.environ, {**base, **environment}, clear=True):
            series = Path(directory).resolve() / 'series'
            series.write_text('one.patch\n')
            (series.parent / 'one.patch').touch()
            context = SimpleNamespace(board={'kernel': {'patch_series': ['series']}}, profile_roots=())
            with mock.patch.object(patches, 'resolve_path', return_value=series):
                return [path.name for path in patches.plan(context, {})]

    def test_order(self):
        with tempfile.NamedTemporaryFile(suffix='.patch') as extra:
            self.assertEqual(self.plan(), ['one.patch'])
            self.assertEqual(self.plan(UNIXNU_EXTRA_PATCHES=''), ['one.patch'])
            self.assertEqual(self.plan(UNIXNU_EXTRA_PATCHES=extra.name), ['one.patch', Path(extra.name).name])
            for name in ('CI', 'GITHUB_ACTIONS'):
                with self.assertRaises(Error):
                    self.plan(UNIXNU_EXTRA_PATCHES=extra.name, **{name: 'true'})
        with self.assertRaises(Error):
            self.plan(UNIXNU_EXTRA_PATCHES='/nonexistent.patch')


if __name__ == '__main__':
    unittest.main()
