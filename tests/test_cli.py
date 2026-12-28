import json
import os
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

    def test_anchored_falls_back_from_symbol_to_cited_line(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'shipping.py').write_text(
                'def shipping_price(order):\n    return order.shipping + order.weight\n')
            self.assertEqual(plan(root, 'shipping weight')['evidence'][0]['symbol'],
                             'shipping_price')
            self.assertFalse(plan(root, 'shipping weight', selective=True)['evidence'])
            result = plan(root, 'shipping weight', anchored=True)
            self.assertEqual(result['selection']['policy'], 'one_rare_plus_coterm_in_anchor_v1')
            row = result['evidence'][0]
            self.assertEqual((row['start_line'], row['end_line'], row['symbol']), (2, 2, None))
            self.assertEqual(row['citation_terms'], ['shipping', 'weight'])

    def test_anchored_needs_rare_term_and_distinct_coterm(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'target.py').write_text('# shipping weight\n')
            (root / 'another.py').write_text('# weight\n')
            self.assertEqual(plan(root, 'shipping weight', anchored=True)['evidence'][0]['path'],
                             'target.py')
            self.assertFalse(plan(root, 'shipping weight', selective=True)['evidence'])
            self.assertFalse(plan(root, 'shipping shipping', anchored=True)['evidence'])
            (root / 'another.py').write_text('# shipping weight\n')
            self.assertFalse(plan(root, 'shipping weight', anchored=True)['evidence'])
            (root / 'another.py').write_text('# unrelated\n')
            (root / 'target.py').write_text('# shipping\n# weight\n')
            self.assertFalse(plan(root, 'shipping weight', anchored=True)['evidence'])

    def test_anchored_cli_uses_existing_schema_and_rejects_conflicting_flags(self):
        command = [sys.executable, '-m', 'aether', 'examples/sample',
                   '--issue', 'shipping total rounds weight price', '--anchored']
        result = subprocess.run(command, check=True, capture_output=True, text=True)
        data = json.loads(result.stdout)
        self.assertEqual(data['status'], 'review')
        self.assertEqual(data['schema_version'], 1)
        self.assertFalse(data['tests_executed'])
        result = subprocess.run(command + ['--selective'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)

    def test_weighted_ties_are_stable_across_hash_seeds(self):
        # Equal weight multisets (1/2, 1/3, 1/7) round differently under
        # unordered float addition on Python 3.11. Exercise real CLI output.
        for within_file in (False, True):
            with TemporaryDirectory() as directory:
                root = Path(directory)
                first = 'def alpha_beta_gamma(): pass\n'
                second = 'def delta_epsilon_zeta(): pass\n'
                if within_file:
                    (root / 'both.py').write_text(first + second)
                else:
                    (root / 'a.py').write_text(first)
                    (root / 'b.py').write_text(second)
                words = 'alpha beta gamma delta epsilon zeta'.split()
                for i, (term, count) in enumerate(zip(words, (2, 3, 7, 2, 3, 7))):
                    for j in range(count - 1):
                        (root / f'f{i}_{j}.py').write_text('# ' + term + '\n')
                for mode in ('lexical', 'hybrid'):
                    outputs = []
                    for seed in (0, 11, 12, 16, 17):
                        with self.subTest(within_file=within_file, mode=mode, seed=seed):
                            run = subprocess.run(
                                [sys.executable, '-m', 'aether', str(root),
                                 '--issue', ' '.join(words), '--mode', mode,
                                 '--limit', '1' if within_file else '2'],
                                env={**os.environ, 'PYTHONHASHSEED': str(seed)},
                                check=True, capture_output=True, text=True, timeout=10)
                            outputs.append(run.stdout)
                            rows = json.loads(run.stdout)['evidence']
                            if within_file:
                                self.assertEqual((rows[0]['path'], rows[0]['start_line']), ('both.py', 1))
                            else:
                                self.assertEqual([row['path'] for row in rows], ['a.py', 'b.py'])
                    self.assertTrue(all(output == outputs[0] for output in outputs),
                                    f'non-deterministic CLI output: {mode}, within_file={within_file}')

    def test_invalid_limit_uses_cli_error(self):
        result = subprocess.run([sys.executable, '-m', 'aether', 'examples/sample',
                                 '--issue', 'shipping', '--limit', '0'],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)


if __name__ == '__main__':
    unittest.main()
