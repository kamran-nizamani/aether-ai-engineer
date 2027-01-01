import copy
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from aether.__main__ import plan, snapshot, terms
from aether.provenance import verify


class ProvenanceTest(unittest.TestCase):
    def setUp(self):
        local = TemporaryDirectory()
        self.addCleanup(local.cleanup)
        self.root = Path(local.name)
        self.source = self.root / 'orders.py'
        self.anchor = b'def shipping_rate(order):\r\n    return order.total\r\n'
        self.source.write_bytes(self.anchor + b'\r\ndef parcel_mass(order):\r\n    return order.weight\r\n')
        self.issue = 'shipping weight'
        self.result = plan(self.root, self.issue)

    def verify(self, result):
        return verify(snapshot(self.root), self.issue, result, terms)

    def test_file_match_outside_span_does_not_become_citation_term(self):
        row = self.result['evidence'][0]
        self.assertEqual((row['start_line'], row['end_line']), (1, 2))
        self.assertEqual(row['matched_terms'], ['shipping', 'weight'])
        self.assertEqual(row['citation_terms'], ['shipping'])
        self.assertEqual(row['span_sha256'], sha256(self.anchor).hexdigest())
        self.assertEqual(row['file_sha256'], sha256(self.source.read_bytes()).hexdigest())
        self.assertEqual(self.verify(self.result), {'status': 'verified', 'citations': 1})

    def test_tampered_path_bounds_terms_and_hashes_rejected(self):
        for key, value in (('path', '../orders.py'), ('end_line', 99),
                           ('start_line', True), ('end_line', 3),
                           ('citation_terms', ['shipping', 'weight']),
                           ('span_sha256', '0' * 64), ('file_sha256', '0' * 64)):
            with self.subTest(key=key, value=value):
                changed = copy.deepcopy(self.result)
                changed['evidence'][0][key] = value
                with self.assertRaises(ValueError):
                    self.verify(changed)
        self.source.write_bytes(self.source.read_bytes().replace(b'weight', b'mass'))
        with self.assertRaisesRegex(ValueError, 'snapshot digest mismatch'):
            self.verify(self.result)

    def test_forged_or_incomplete_whole_file_matches_rejected(self):
        for matches in (['fabricated'], ['shipping'], ['shipping', 'shipping', 'weight'],
                        ['weight', 'shipping']):
            with self.subTest(matches=matches):
                changed = copy.deepcopy(self.result)
                changed['evidence'][0]['matched_terms'] = matches
                with self.assertRaisesRegex(ValueError, 'matched_terms mismatch'):
                    self.verify(changed)

    def test_nonnull_symbol_must_match_the_cited_ast_node(self):
        row = self.result['evidence'][0]
        self.assertEqual(row['symbol'], 'shipping_rate')
        for name in ('fabricated', 'parcel_mass', ''):
            changed = copy.deepcopy(self.result)
            changed['evidence'][0]['symbol'] = name
            with self.subTest(name=name):
                with self.assertRaisesRegex(ValueError, 'symbol identity mismatch'):
                    self.verify(changed)

        lexical = plan(self.root, self.issue, 'lexical')
        self.assertEqual(self.verify(lexical)['citations'], 1)
        lexical['evidence'][0]['symbol'] = 'shipping_rate'
        with self.assertRaisesRegex(ValueError, 'symbol identity mismatch'):
            self.verify(lexical)

        # A valid symbol and matching exact node span verify.
        for source, name in (('async def shipping():\n    return 1\n', 'shipping'),
                             ('class ShippingRate:\n    pass\n', 'ShippingRate')):
            self.source.write_text(source)
            result = plan(self.root, 'shipping')
            self.assertEqual(result['evidence'][0]['symbol'], name)
            self.assertEqual(verify(snapshot(self.root), 'shipping', result, terms)['citations'], 1)

    def test_path_only_match_is_valid_in_whole_file_metadata(self):
        issue = 'orders shipping'
        for mode in ('lexical', 'hybrid'):
            with self.subTest(mode=mode):
                result = plan(self.root, issue, mode)
                row = result['evidence'][0]
                self.assertEqual(row['matched_terms'], ['orders', 'shipping'])
                self.assertEqual(row['citation_terms'], ['shipping'])
                self.assertEqual(verify(snapshot(self.root), issue, result, terms)['citations'], 1)

    def test_end_to_end_via_both_cli_entrypoints(self):
        issued = subprocess.run([sys.executable, '-m', 'aether', str(self.root), '--issue', self.issue],
                                check=True, capture_output=True, text=True)
        result_file = self.root / 'result.json'
        result_file.write_text(issued.stdout)
        command = [sys.executable, '-m', 'aether.provenance', str(self.root),
                   str(result_file), '--issue', self.issue]
        proc = subprocess.run(command, check=True, capture_output=True, text=True)
        self.assertEqual(json.loads(proc.stdout), {'status': 'verified', 'citations': 1})
        result_file.write_text(issued.stdout.replace('"shipping"', '"forged"'))
        proc = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)
        self.assertIn('citation_terms mismatch', proc.stderr)
        forged_symbol = json.loads(issued.stdout)
        forged_symbol['evidence'][0]['symbol'] = 'parcel_mass'
        result_file.write_text(json.dumps(forged_symbol))
        proc = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)
        self.assertIn('symbol identity mismatch', proc.stderr)

        altered = json.loads(issued.stdout)
        altered['evidence'][0]['matched_terms'] = ['fabricated']
        result_file.write_text(json.dumps(altered))
        proc = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)
        self.assertIn('matched_terms mismatch', proc.stderr)

    def test_cli_rejects_nonfinite_numbers_and_excessive_nesting(self):
        result_file = self.root / 'result.json'
        command = [sys.executable, '-m', 'aether.provenance', str(self.root),
                   str(result_file), '--issue', self.issue]
        base = json.dumps(self.result)[:-1]
        for extension, diagnostic in (
            ('NaN', 'non-finite'),
            ('Infinity', 'non-finite'),
            ('-Infinity', 'non-finite'),
            ('1e999', 'non-finite'),
            ('[' * 2000 + '0' + ']' * 2000, 'nesting'),
        ):
            with self.subTest(extension=extension[:20]):
                result_file.write_text(base + ', "extension": ' + extension + '}')
                proc = subprocess.run(command, capture_output=True, text=True)
                self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
                self.assertEqual(proc.stdout, '')
                self.assertIn(diagnostic, proc.stderr)
                self.assertNotIn('Traceback', proc.stderr)
        # Valid forward-compatible extension fields still verify.
        result_file.write_text(base + ', "extension": {"score": 0.125, "items": [1, null]}}')
        proc = subprocess.run(command, check=True, capture_output=True, text=True)
        self.assertEqual(json.loads(proc.stdout), {'status': 'verified', 'citations': 1})

    @unittest.skipUnless(hasattr(os, 'mkfifo'), 'requires POSIX named pipes')
    def test_cli_rejects_named_pipe_results_without_waiting_for_a_writer(self):
        pipe = self.root / 'result.pipe'
        os.mkfifo(pipe)
        alias = self.root / 'alias.json'
        alias.symlink_to(pipe)
        for target in (pipe, alias, self.root):
            with self.subTest(target=target.name):
                command = [sys.executable, '-m', 'aether.provenance', str(self.root),
                           str(target), '--issue', self.issue]
                proc = subprocess.run(command, capture_output=True, text=True, timeout=3)
                self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
                self.assertEqual(proc.stdout, '')
                self.assertIn('regular file', proc.stderr)
                self.assertNotIn('Traceback', proc.stderr)

    @unittest.skipUnless(os.name == 'posix', 'requires POSIX special files')
    def test_result_replacement_after_stat_is_not_verified_or_blocking(self):
        # Replace a real result at the exact stat/open boundary. Preserve
        # identical bytes in regular/symlink cases to isolate file identity.
        script = r"""
import os
from pathlib import Path
import sys
from unittest.mock import patch
from aether.provenance import main

root, path, replacement = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
original_stat = Path.stat
changed = False

def swap_after_stat(self, *args, **kwargs):
    global changed
    metadata = original_stat(self, *args, **kwargs)
    if self == path and not changed:
        changed = True
        backup = path.with_suffix('.saved')
        path.rename(backup)
        if replacement == 'fifo':
            os.mkfifo(path)
        elif replacement == 'regular':
            path.write_bytes(backup.read_bytes())
        else:
            another = root / 'alternate.json'
            another.write_bytes(backup.read_bytes())
            path.symlink_to(another)
    return metadata

with patch.object(Path, 'stat', swap_after_stat):
    main([str(root), str(path), '--issue', sys.argv[4]])
"""
        for replacement in ('regular', 'symlink', 'fifo'):
            with self.subTest(replacement=replacement), TemporaryDirectory() as temp:
                path = Path(temp) / 'result.json'
                path.write_text(json.dumps(self.result))
                proc = subprocess.run([sys.executable, '-c', script, str(self.root),
                                       str(path), replacement, self.issue],
                                      capture_output=True, text=True, timeout=3)
                self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
                self.assertEqual(proc.stdout, '')
                self.assertIn('result file changed', proc.stderr)
                self.assertNotIn('Traceback', proc.stderr)

    def test_result_in_place_write_during_read_is_not_verified(self):
        # Real bytes change after the read but before the descriptor closes.
        script = r"""
import builtins
import os
from pathlib import Path
import sys
from unittest.mock import patch
from aether.provenance import main

path = Path(sys.argv[2])
original_open = builtins.open

class Reader:
    def __init__(self, handle):
        self.handle = handle
    def __enter__(self):
        return self
    def __exit__(self, *args):
        self.handle.close()
    def fileno(self):
        return self.handle.fileno()
    def read(self, size):
        data = self.handle.read(size)
        before = path.stat()
        with original_open(path, 'r+b') as writer:
            writer.write(data.replace(b'"review"', b'"xxxxxx"'))
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns + 1000000000))
        return data

def wrapped_open(name, *args, **kwargs):
    handle = original_open(name, *args, **kwargs)
    return Reader(handle) if Path(name) == path and kwargs.get('opener') else handle

with patch('builtins.open', wrapped_open):
    main(sys.argv[1:])
"""
        with TemporaryDirectory() as directory:
            result = Path(directory) / 'result.json'
            result.write_text(json.dumps(self.result))
            proc = subprocess.run([sys.executable, '-c', script, str(self.root),
                                   str(result), '--issue', self.issue],
                                  capture_output=True, text=True, timeout=5)
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            self.assertIn('result file changed', proc.stderr)
            self.assertEqual(proc.stdout, '')
            self.assertNotIn('Traceback', proc.stderr)

    @unittest.skipUnless(os.name == 'posix', 'requires POSIX symbolic links')
    def test_result_alias_change_during_read_is_not_verified(self):
        # The opened target itself is unchanged; the selected path is not.
        # Use actual symlink operations at a deterministic read boundary.
        script = r"""
import builtins
from pathlib import Path
import sys
from unittest.mock import patch
from aether.provenance import main

root, path, replacement, issue = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4]
original_open = builtins.open

class Reader:
    def __init__(self, handle):
        self.handle = handle
    def __enter__(self):
        return self
    def __exit__(self, *args):
        self.handle.close()
    def fileno(self):
        return self.handle.fileno()
    def read(self, size):
        data = self.handle.read(size)
        path.unlink()
        if replacement != 'missing':
            path.symlink_to(path.parent / replacement)
        return data

def wrapped_open(name, *args, **kwargs):
    handle = original_open(name, *args, **kwargs)
    return Reader(handle) if Path(name) == path and kwargs.get('opener') else handle

with patch('builtins.open', wrapped_open):
    main([str(root), str(path), '--issue', issue])
"""
        for replacement in ('different.json', 'invalid.json', 'missing', 'original.json'):
            with self.subTest(replacement=replacement), TemporaryDirectory() as directory:
                base = Path(directory)
                original = base / 'original.json'
                original.write_text(json.dumps(self.result))
                (base / 'different.json').write_bytes(original.read_bytes())
                (base / 'invalid.json').write_text('{}')
                alias = base / 'alias.json'
                alias.symlink_to(original)
                proc = subprocess.run([sys.executable, '-c', script, str(self.root),
                                       str(alias), replacement, self.issue],
                                      capture_output=True, text=True, timeout=5)
                if replacement == 'original.json':
                    self.assertEqual(proc.returncode, 0, proc.stderr)
                    self.assertEqual(json.loads(proc.stdout), {'status': 'verified', 'citations': 1})
                else:
                    self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
                    self.assertIn('result path changed', proc.stderr)
                    self.assertEqual(proc.stdout, '')
                    self.assertNotIn('Traceback', proc.stderr)

    @unittest.skipUnless(os.name == 'posix', 'requires POSIX symbolic links')
    def test_cli_accepts_symlink_to_regular_result(self):
        result = self.root / 'result.json'
        result.write_text(json.dumps(self.result))
        alias = self.root / 'alias.json'
        alias.symlink_to(result)
        proc = subprocess.run([sys.executable, '-m', 'aether.provenance', str(self.root),
                               str(alias), '--issue', self.issue],
                              check=True, capture_output=True, text=True, timeout=3)
        self.assertEqual(json.loads(proc.stdout), {'status': 'verified', 'citations': 1})

    def test_form_feed_is_not_a_python_line_break(self):
        self.source.write_text('# harmless\fcomment\ndef shipping(): return 1\n')
        result = plan(self.root, 'shipping')
        row = result['evidence'][0]
        self.assertEqual(row['start_line'], 2)
        self.assertEqual(row['citation_terms'], ['shipping'])
        self.assertEqual(row['span_sha256'], sha256(b'def shipping(): return 1\n').hexdigest())
        self.assertEqual(verify(snapshot(self.root), 'shipping', result, terms)['citations'], 1)

    def test_abstention_verifies_without_a_citation(self):
        issue = 'zzzz unrelated vocabulary'
        result = plan(self.root, issue)
        self.assertEqual(verify(snapshot(self.root), issue, result, terms),
                         {'status': 'verified', 'citations': 0})


if __name__ == '__main__':
    unittest.main()
