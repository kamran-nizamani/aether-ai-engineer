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
