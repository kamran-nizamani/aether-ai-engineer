import copy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from aether.__main__ import plan
from aether.contract import validate_result


class ResultContractTest(unittest.TestCase):
    def test_plan_shapes_for_review_and_abstention(self):
        for issue, selective in [('shipping total', True), ('unrelated telescope', False)]:
            with self.subTest(issue=issue):
                plan_result = plan(Path('examples/sample'), issue, selective=selective)
                self.assertEqual(plan_result['schema_version'], 1)
                self.assertIn('review' if selective else 'insufficient_evidence', plan_result['status'])
                self.assertEqual('selection' in plan_result, selective)
                plan_result['future_optional_data'] = {}
                validate_result(plan_result)

    def test_missing_and_wrong_type_fields(self):
        result = plan(Path('examples/sample'), 'shipping total')
        for field in ('snapshot_sha256', 'mode', 'status', 'evidence',
                      'review_steps', 'tests_executed'):
            with self.subTest(field=field):
                missing = copy.deepcopy(result)
                del missing[field]
                with self.assertRaisesRegex(ValueError, field):
                    validate_result(missing)
        for wrong in (True, '1', 2, None):
            with self.subTest(version=wrong):
                with self.assertRaisesRegex(ValueError, 'unsupported result schema_version'):
                    validate_result(dict(result, schema_version=wrong))
        for key in ('path', 'symbol', 'matched_terms', 'citation_terms',
                    'file_sha256', 'span_sha256', 'start_line', 'end_line'):
            with self.subTest(key=key):
                broken = copy.deepcopy(result)
                del broken['evidence'][0][key]
                with self.assertRaises(ValueError):
                    validate_result(broken)

    def test_cli_version_errors_and_duplicate_keys(self):
        sample = 'examples/sample'
        issue = 'shipping total'
        emitted = subprocess.run([sys.executable, '-m', 'aether', sample, '--issue', issue],
                                 check=True, capture_output=True, text=True)
        result = json.loads(emitted.stdout)
        self.assertEqual(result['schema_version'], 1)
        with TemporaryDirectory() as directory:
            data = Path(directory) / 'result.json'
            command = [sys.executable, '-m', 'aether.provenance', sample, str(data), '--issue', issue]
            for body, message in (
                (json.dumps({k: v for k, v in result.items() if k != 'schema_version'}),
                 'missing result schema_version'),
                (json.dumps(dict(result, schema_version=9)), 'unsupported result schema_version: 9'),
                ('{"schema_version":1,"schema_version":9}', 'duplicate result key: schema_version'),
            ):
                with self.subTest(message=message):
                    data.write_text(body)
                    proc = subprocess.run(command, capture_output=True, text=True)
                    self.assertEqual(proc.returncode, 2)
                    self.assertIn(message, proc.stderr)
                    self.assertEqual(proc.stdout, '')
