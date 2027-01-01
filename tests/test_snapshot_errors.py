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

    def test_in_place_source_write_before_or_during_read_rejects_snapshot(self):
        # Preserve the inode and length. Mutation after read leaves the
        # returned bytes stale even though the actual source has changed.
        script = r"""
import builtins
import os
from pathlib import Path
import sys
from unittest.mock import patch
from aether.__main__ import main
from aether.provenance import main as verify

root, phase, entrypoint = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
path = root / 'item.py'
original_open = builtins.open
changed = False

def mutate():
    global changed
    if changed:
        return
    changed = True
    before = path.stat()
    with original_open(path, 'r+b') as handle:
        data = handle.read().replace(b'return 1', b'return 2')
        handle.seek(0)
        handle.write(data)
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns + 1000000000))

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
        mutate()
        return data

def wrapped_open(name, *args, **kwargs):
    if Path(name) == path and kwargs.get('opener'):
        if phase == 'before':
            mutate()
        handle = original_open(name, *args, **kwargs)
        return Reader(handle) if phase == 'during' else handle
    return original_open(name, *args, **kwargs)

with patch('builtins.open', wrapped_open):
    if entrypoint == 'plan':
        main([str(root), '--issue', 'shipping'])
    else:
        verify([str(root), str(root.parent / 'plan.json'), '--issue', 'shipping'])
"""
        # Before-read mutations make an old result fail its digest anyway;
        # the during-read mutation used to pass even that provenance check.
        for phase, entrypoint in (('before', 'plan'), ('during', 'plan'), ('during', 'verify')):
            with self.subTest(phase=phase, entrypoint=entrypoint), TemporaryDirectory() as directory:
                base = Path(directory)
                root = base / 'source'
                root.mkdir()
                (root / 'item.py').write_text('def shipping(): return 1\n')
                issued = subprocess.run([sys.executable, '-m', 'aether', str(root),
                                         '--issue', 'shipping'], check=True,
                                        capture_output=True, text=True)
                (base / 'plan.json').write_text(issued.stdout)
                proc = subprocess.run([sys.executable, '-c', script, str(root), phase, entrypoint],
                                      capture_output=True, text=True, timeout=5)
                self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
                self.assertIn('file changed', proc.stderr)
                self.assertEqual(proc.stdout, '')
                self.assertNotIn('Traceback', proc.stderr)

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
