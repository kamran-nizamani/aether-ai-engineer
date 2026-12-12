import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from aether.__main__ import plan


class TriageTest(unittest.TestCase):
    def test_entrypoint(self):
        result = subprocess.run([sys.executable, '-m', 'aether', 'examples/sample',
                                 '--issue', 'shipping total rounds weight price'],
                                check=True, capture_output=True, text=True)
        data = json.loads(result.stdout)
        self.assertEqual(data['status'], 'review')
        self.assertEqual(data['evidence'][0]['symbol'], 'shipping_total')
        self.assertEqual(data['evidence'][0]['path'], 'shipping.py')
        self.assertEqual(data['evidence'][0]['end_line'], 3)
        self.assertFalse(data['tests_executed'])

    def test_snapshot_changes_and_unknown_abstains(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            f = root / 'item.py'
            f.write_text('def total():\n    return 1\n')
            a = plan(root, 'galaxy telescope')
            self.assertEqual(a['status'], 'insufficient_evidence')
            f.write_text('def total():\n    return 2\n')
            self.assertNotEqual(a['snapshot_sha256'], plan(root, 'total')['snapshot_sha256'])

    def test_never_imports_repository_code_or_reads_linked_files(self):
        with TemporaryDirectory() as directory:
            base = Path(directory)
            root = base / 'source'
            root.mkdir()
            (base / 'external.py').write_text('def forbidden_token(): pass\n')
            (root / 'link.py').symlink_to(base / 'external.py')
            (root / 'item.py').write_text('raise RuntimeError("not for execution")\ndef total(): pass\n')
            self.assertEqual(plan(root, 'forbidden token')['evidence'], [])
            self.assertEqual(plan(root, 'total')['evidence'][0]['symbol'], 'total')

    def test_bad_syntax_keeps_lexical_evidence(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'broken.py').write_text('invoice total ???')
            data = plan(root, 'invoice total')
            self.assertEqual(data['evidence'][0]['start_line'], 1)
            self.assertIsNone(data['evidence'][0]['symbol'])

    def test_larger_valid_source_and_bounded_input(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'item.py'
            source.write_text('# ' + 'a' * 140_000 + '\ndef total(): pass\n')
            self.assertEqual(plan(root, 'total')['evidence'][0]['symbol'], 'total')
            with patch('aether.__main__.MAX_SNAPSHOT_BYTES', 100):
                with self.assertRaisesRegex(ValueError, '32 MiB'):
                    plan(root, 'total')
            source.write_text('# ' + 'a' * 385_000)
            with self.assertRaisesRegex(ValueError, 'size limit'):
                plan(root, 'total')

    def test_selective_filters_matches_scattered_across_lines(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'code.py').write_text('# invoice\n# fiscal\n')
            self.assertEqual(plan(root, 'fiscal invoice', 'lexical')['status'], 'review')
            result = plan(root, 'fiscal invoice', 'lexical', selective=True)
            self.assertEqual(result['status'], 'insufficient_evidence')
            self.assertEqual(result['selection']['reason'], 'no_specific_anchor')
            self.assertEqual(result['selection']['filtered_candidates'], 1)

    def test_selective_cli_honors_specific_symbol_matches(self):
        result = subprocess.run([sys.executable, '-m', 'aether', 'examples/sample',
                                 '--issue', 'shipping total rounds weight price', '--selective'],
                                check=True, capture_output=True, text=True)
        data = json.loads(result.stdout)
        self.assertEqual(data['status'], 'review')
        self.assertEqual(data['evidence'][0]['symbol'], 'shipping_total')
        self.assertIsNone(data['selection']['reason'])

    def test_invalid_limit_uses_cli_error(self):
        result = subprocess.run([sys.executable, '-m', 'aether', 'examples/sample',
                                 '--issue', 'shipping', '--limit', '0'],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)


if __name__ == '__main__':
    unittest.main()
