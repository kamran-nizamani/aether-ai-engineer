"""Snapshot enumeration failures must not masquerade as complete evidence."""
import errno
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from aether.__main__ import snapshot


class SnapshotErrorsTest(unittest.TestCase):
    def test_enumeration_failure_surfaces_but_excluded_directory_is_not_opened(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'visible.py').write_text('def shipping_total(): return 1\n')
            ignored = root / '.venv'
            ignored.mkdir()
            failing = root / 'blocked'
            failing.mkdir()
            scandir = os.scandir

            def guarded(path):
                if Path(path) in (ignored, failing):
                    raise PermissionError(errno.EACCES, 'Permission denied', str(path))
                return scandir(path)

            with patch('os.scandir', side_effect=guarded):
                with self.assertRaises(PermissionError) as error:
                    snapshot(root)
                self.assertEqual(error.exception.filename, str(failing))
                failing.rmdir()
                self.assertEqual([path for path, _, _ in snapshot(root)], ['visible.py'])

    def test_disappearing_python_file_cannot_produce_a_partial_snapshot(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'visible.py').write_text('def shipping_total(): return 1\n')
            disappearing = root / 'disappearing.py'
            disappearing.write_text('def shipping_weight(): return 2\n')
            walk = os.walk

            def remove_after_listing(*args, **kwargs):
                for base, dirs, names in walk(*args, **kwargs):
                    if disappearing.name in names:
                        disappearing.unlink()
                    yield base, dirs, names

            with patch('os.walk', side_effect=remove_after_listing):
                with self.assertRaises(FileNotFoundError) as error:
                    snapshot(root)
                self.assertEqual(error.exception.filename, str(disappearing))

    @unittest.skipUnless(os.name == 'posix', 'requires POSIX symlink and FIFO support')
    def test_snapshot_rejects_file_replacement_after_lstat(self):
        # Real temporary filesystem entries, deterministic replacement at the
        # lstat/open boundary. Isolate the FIFO case so a regression cannot hang
        # the test runner or require a writer to unblock it.
        script = r"""
import os
from pathlib import Path
import sys
from unittest.mock import patch
from aether.__main__ import main
from aether.provenance import main as verify

root, replacement, entrypoint = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
path = root / 'item.py'
original_lstat = Path.lstat

def replace_after_stat(self, *args, **kwargs):
    metadata = original_lstat(self, *args, **kwargs)
    if self == path:
        path.rename(root / 'original.txt')
        if replacement == 'symlink':
            path.symlink_to(root.parent / 'outside.py')
        elif replacement == 'fifo':
            os.mkfifo(path)
        elif replacement == 'regular':
            path.write_bytes((root / 'original.txt').read_bytes())
    return metadata

with patch.object(Path, 'lstat', replace_after_stat):
    if entrypoint == 'plan':
        main([str(root), '--issue', 'shipping'])
    else:
        verify([str(root), str(root.parent / 'plan.json'), '--issue', 'shipping'])
"""
        for entrypoint in ('plan', 'verify'):
            for replacement in ('symlink', 'fifo', 'regular'):
                with self.subTest(entrypoint=entrypoint, replacement=replacement), TemporaryDirectory() as directory:
                    base = Path(directory)
                    root = base / 'source'
                    root.mkdir()
                    original = 'def shipping_original(): return 1\n'
                    (root / 'item.py').write_text(original)
                    (base / 'outside.py').write_text(original)
                    result = subprocess.run([sys.executable, '-m', 'aether', str(root),
                                             '--issue', 'shipping'], check=True,
                                            capture_output=True, text=True)
                    (base / 'plan.json').write_text(result.stdout)
                    proc = subprocess.run([sys.executable, '-c', script, str(root), replacement, entrypoint],
                                          capture_output=True, text=True, timeout=5)
                    self.assertEqual(proc.returncode, 2, proc.stdout)
                    self.assertEqual(proc.stdout, '')
                    self.assertIn('item.py', proc.stderr)

    @unittest.skipUnless(os.name == 'posix', 'requires POSIX special files')
    def test_nonregular_python_entries_still_excluded(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            file = root / 'visible.py'
            file.write_text('def shipping_total(): return 1\n')
            (root / 'alias.py').symlink_to(file)
            (root / 'broken.py').symlink_to(root / 'missing.py')
            os.mkfifo(root / 'pipe.py')
            self.assertEqual([path for path, _, _ in snapshot(root)], ['visible.py'])

    @unittest.skipUnless(os.name == 'posix', 'requires POSIX directory permissions')
    def test_both_cli_entrypoints_reject_partial_snapshot(self):
        with TemporaryDirectory() as directory:
            base = Path(directory)
            root = base / 'source'
            root.mkdir()
            (root / 'visible.py').write_text('def shipping_total(): return 1\n')
            issue = 'shipping total'
            plan = [sys.executable, '-m', 'aether', str(root), '--issue', issue]
            issued = subprocess.run(plan, check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(issued.stdout)['status'], 'review')
            result = base / 'result.json'
            result.write_text(issued.stdout)
            verify = [sys.executable, '-m', 'aether.provenance', str(root),
                      str(result), '--issue', issue]
            self.assertEqual(subprocess.run(verify, check=True, capture_output=True,
                                           text=True).returncode, 0)

            blocked = root / 'blocked'
            blocked.mkdir()
            (blocked / 'missing.py').write_text('def shipping_weight(): return 2\n')
            blocked.chmod(0)
            try:
                try:
                    list(blocked.iterdir())
                except PermissionError:
                    pass
                else:
                    self.skipTest('filesystem permits enumeration despite mode 000')
                for command in (plan, verify):
                    with self.subTest(entrypoint=command[2]):
                        proc = subprocess.run(command, capture_output=True, text=True)
                        self.assertEqual(proc.returncode, 2, proc.stdout)
                        self.assertIn('blocked', proc.stderr)
                        self.assertEqual(proc.stdout, '')
            finally:
                blocked.chmod(0o700)


if __name__ == '__main__':
    unittest.main()
