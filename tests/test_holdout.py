from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys
import unittest

from evaluation.holdout import (DIRECTORY, DEVELOPMENT, LOCK, MANIFEST, check_manifest,
                                compute_lock, hash_file, matched_lock, read)


class HoldoutTests(unittest.TestCase):
    def test_manifest_alignment_and_cohort_labels(self):
        data = read(MANIFEST)
        dev = {row['repo'].casefold() for name in DEVELOPMENT for row in read(DIRECTORY / name)}
        pos, sources, neg = check_manifest(data, dev)
        self.assertEqual((len(pos), len(sources), len(neg)), (26, 2, 12))
        self.assertEqual(sum(row['kind'] == 'same_domain' for row in neg), 6)
        self.assertEqual(set(read(LOCK)['snapshots']), {row['id'] for row in pos + sources})
        self.assertEqual(read(LOCK)['manifest_sha256'], hash_file(MANIFEST))

        edits = (
            (lambda m: m['negatives'][0].update(kind='bad'), 'negative case'),
            (lambda m: m['positives'][0].update(fix_url='https://example.invalid'), 'fix provenance'),
            (lambda m: m['positives'][0].update(commit_url='https://example.invalid'), 'commit provenance'),
            (lambda m: m['negatives'][1].update(issue=m['negatives'][0]['issue']), 'repeated issue'),
            (lambda m: m['negatives'].pop(), 'six controls'),
        )
        for edit, message in edits:
            with self.subTest(message=message):
                changed = deepcopy(data)
                edit(changed)
                with self.assertRaisesRegex(ValueError, message):
                    check_manifest(changed, dev)
        with self.assertRaisesRegex(ValueError, 'disjoint'):
            check_manifest(data, dev | {data['negative_sources'][0]['repo']})

    def test_archived_holdout_v1_is_complete_and_matches_frozen_labels(self):
        # Verify the historical artifact, not a new ranker run. Its cases have
        # been seen and must not be used for further blind acceptance claims.
        report = DIRECTORY / 'reports' / 'holdout-v1.json'
        gates = DIRECTORY / 'reports' / 'holdout-v1-gates.json'
        for path, checksum in (
            (MANIFEST, 'ed52b9c48d28a0e8f76dc09cac360fb7a68a2823a63b51ae2809b6b40683303c'),
            (LOCK, 'eae8e46553e1c2e556a91564c4f64b61268dc8f4e48b5545de79fab04b28a767'),
            (report, 'b209751cdb4a59811e8e446ccc9dbe21af6f91b973e797c39ebb00439414cb87'),
            (gates, '78cfe9a2ddde86a50e66a9acb53352e5edf839f973d555f4a541118e46870dae'),
        ):
            with self.subTest(artifact=path.name):
                self.assertEqual(hash_file(path), checksum)
        manifest = read(MANIFEST)
        expected = {row['id']: set(row['expected_files']) for row in manifest['positives']}
        kinds = {row['id']: row['kind'] for row in manifest['negatives']}
        archived = read(report)
        self.assertEqual(set(archived), {'hybrid', 'hybrid+anchored'})
        for mode, outcomes in archived.items():
            with self.subTest(mode=mode):
                self.assertCountEqual([row['id'] for row in outcomes['positives']], expected)
                self.assertEqual(outcomes['negative_kinds'], kinds)
                self.assertEqual(set(outcomes['negative_paths']), set(kinds))
                self.assertEqual(set(outcomes['negatives']), set(kinds))
                for row in outcomes['positives']:
                    files = row['retrieved_paths']
                    self.assertIsInstance(files, list)
                    self.assertTrue(all(isinstance(path, str) for path in files))
                    self.assertLessEqual(len(files), 5)
                    self.assertEqual(len(files), len(set(files)))
                    self.assertIs(row['review'], bool(files))
                    self.assertIs(row['top5'], bool(expected[row['id']].intersection(files)))
                for case_id, files in outcomes['negative_paths'].items():
                    self.assertIsInstance(files, list)
                    self.assertTrue(all(isinstance(path, str) for path in files))
                    self.assertLessEqual(len(files), 5)
                    self.assertEqual(len(files), len(set(files)))
                    self.assertIs(outcomes['negatives'][case_id], bool(files))
                cohort_counts = {
                    kind: sum(outcomes['negatives'][key] for key, label in kinds.items()
                              if label == kind)
                    for kind in ('unrelated', 'same_domain')
                }
                self.assertEqual(cohort_counts, {'unrelated': 6, 'same_domain': 6}
                                 if mode == 'hybrid' else {'unrelated': 0, 'same_domain': 5})
        lock = read(LOCK)['snapshots']
        self.assertEqual((len(lock), sum(row['python_files'] for row in lock.values())),
                         (28, 9231))

    def test_archived_holdout_v1_gate_replay_retains_failure(self):
        report = DIRECTORY / 'reports' / 'holdout-v1.json'
        gates = DIRECTORY / 'reports' / 'holdout-v1-gates.json'
        run = subprocess.run([sys.executable, '-m', 'evaluation.acceptance', str(report),
                              '--baseline', 'hybrid', '--candidate', 'hybrid+anchored'],
                             capture_output=True, check=False)
        self.assertEqual(run.returncode, 1, run.stderr.decode())
        self.assertEqual(run.stdout, gates.read_bytes())
        result = read(gates)
        self.assertEqual(result['status'], 'fail')
        self.assertEqual(result['top5'], dict(baseline=12, candidate=13, retained=11, lost=1, gained=2))
        self.assertEqual((result['negative_review_rate']['numerator'],
                          result['negative_review_rate']['denominator']), (5, 12))

    def test_lock_catches_snapshot_changes_and_requires_positive_paths(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'positive').mkdir()
            (root / 'negative').mkdir()
            positive = root / 'positive' / 'total.py'
            positive.write_text('raise RuntimeError("benchmark must never import source")\n')
            (root / 'negative' / 'other.py').write_text('total = 2\n')
            p = [{'id': 'positive', 'expected_files': ['total.py']}]
            ns = [{'id': 'negative'}]
            n = [{'id': 'different', 'snapshot': 'negative'}]
            data = compute_lock(root, p, ns, n, 'sample-manifest')
            self.assertEqual(data['snapshots']['positive']['python_files'], 1)
            matched_lock(root, p, ns, n, 'sample-manifest', data)

            with self.assertRaisesRegex(ValueError, 'frozen lock'):
                matched_lock(root, p, ns, n, 'changed-manifest', data)
            positive.write_text('total = 3\n')
            with self.assertRaisesRegex(ValueError, 'frozen lock'):
                matched_lock(root, p, ns, n, 'sample-manifest', data)
            positive.unlink()
            (root / 'positive' / 'other.py').write_text('total = 2\n')
            with self.assertRaisesRegex(ValueError, 'Missing expected source'):
                matched_lock(root, p, ns, n, 'sample-manifest', data)

    def test_verify_cli_rejects_missing_sources(self):
        with TemporaryDirectory() as folder:
            run = subprocess.run([sys.executable, '-m', 'evaluation.holdout', 'verify', folder],
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 2)
            self.assertIn('Missing or invalid snapshot', run.stderr)


if __name__ == '__main__':
    unittest.main()
