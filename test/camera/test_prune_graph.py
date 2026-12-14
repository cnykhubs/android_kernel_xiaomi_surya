# SPDX-License-Identifier: Apache-2.0
import tempfile
import unittest
from pathlib import Path

import prune_graph


class GraphPruning(unittest.TestCase):
    def test_allowlist_preserves_sources_and_records_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for relative in prune_graph.EXCLUDED:
                path = root / relative
                path.mkdir(parents=True)
                (path / 'Android.bp').write_text('test module')
                (path / 'data').write_text('test data')
            report = root / 'report.txt'
            prune_graph.prune(root, report)
            for relative in prune_graph.EXCLUDED:
                path = root / relative
                self.assertEqual((path / 'Android.bp').read_text(), 'test module')
                self.assertEqual((path / 'data').read_text(), 'test data')
                self.assertTrue((path / '.find-ignore').is_file())
                self.assertIn(relative + ': 1 Android.bp', report.read_text())
            with self.assertRaises(ValueError):
                prune_graph.prune(root, report)

    def test_missing_path_is_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / prune_graph.EXCLUDED[0]).mkdir(parents=True)
            with self.assertRaises(ValueError):
                prune_graph.prune(root, root / 'report')
            self.assertFalse((root / prune_graph.EXCLUDED[0] / '.find-ignore').exists())
