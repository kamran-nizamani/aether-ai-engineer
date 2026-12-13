import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from evaluation.acceptance import assess


def run_report(hits, reviews, *, size=16, negatives=12):
    return {
        'positives': [
            {'id': f'p{i}', 'top5': i in hits, 'review': i in hits}
            for i in range(size)
        ],
        'negatives': {f'n{i}': i in reviews for i in range(negatives)},
    }


class AcceptanceTest(unittest.TestCase):
    def test_inclusive_thresholds_and_negative_transitions(self):
        result = assess(run_report(range(10), [0, 1, 2, 3]),
                        run_report(range(8), [0, 1, 4]))
        self.assertEqual(result['status'], 'pass')
        self.assertEqual(result['retention']['rate'], 0.8)
        self.assertEqual(result['negative_review_rate']['rate'], 0.25)
        self.assertEqual(result['negative_control_transitions']['removed'], ['n2', 'n3'])
        self.assertEqual(result['negative_control_transitions']['introduced'], ['n4'])

    def test_new_hits_cannot_hide_losses(self):
        result = assess(run_report(range(10), []), run_report(range(3, 13), []))
        self.assertEqual(result['status'], 'fail')
        self.assertEqual(result['top5'], dict(baseline=10, candidate=10, retained=7, lost=3, gained=3))

    def test_false_reviews_fail_even_with_perfect_retention(self):
        self.assertEqual(assess(run_report(range(10), []),
                                run_report(range(10), range(4)))['status'], 'fail')

    def test_empty_cases_and_small_samples_cannot_pass(self):
        empty = run_report([], [], size=0, negatives=0)
        report = assess(empty, empty)
        self.assertEqual(report['status'], 'insufficient_sample')
        self.assertIsNone(report['retention']['rate'])
        self.assertIsNone(report['negative_review_rate']['rate'])
        small = run_report(range(9), [], negatives=12)
        self.assertEqual(assess(small, small)['status'], 'insufficient_sample')

    def test_invalid_rows_rejected(self):
        base = run_report(range(10), [])
        candidate = run_report(range(10), [])
        candidate['positives'][0]['id'] = 'other'
        with self.assertRaisesRegex(ValueError, 'aligned'):
            assess(base, candidate)
        candidate['positives'][0]['id'] = 'p1'
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            assess(base, candidate)
        candidate['positives'][0].update(id='p0', review=False)
        with self.assertRaisesRegex(ValueError, 'Hit without a review'):
            assess(base, candidate)

    def test_cli_status_codes_and_json(self):
        base = run_report(range(10), [])
        with TemporaryDirectory() as local:
            data = Path(local) / 'report.json'
            cmd = [sys.executable, '-m', 'evaluation.acceptance', str(data), '--candidate', 'option']
            for candidate, expected in [(base, 0), (run_report(range(7), []), 1)]:
                data.write_text(json.dumps({'hybrid': base, 'option': candidate}))
                proc = subprocess.run(cmd, capture_output=True, text=True)
                self.assertEqual(proc.returncode, expected, proc.stderr)
                self.assertEqual(json.loads(proc.stdout)['status'], 'pass' if not expected else 'fail')
            data.write_text('{"hybrid":{},"hybrid":{},"option":{}}')
            proc = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 2)
            self.assertIn('Duplicate JSON key', proc.stderr)


if __name__ == '__main__':
    unittest.main()
