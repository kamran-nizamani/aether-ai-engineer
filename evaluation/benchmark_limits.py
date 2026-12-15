"""Measure Aether CLI caps on generated, never-executed Python source."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import resource
import statistics
import subprocess
import sys
import tempfile
import time

FOUND = 'visible widget'
ABSENT = 'quasar nebula'
BODY = b'def visible_widget():\n    return "visible widget"\n'
COMMENT = b'# filler words for a synthetic offline input fixture.\n'


def source(size):
    if size < len(BODY):
        raise ValueError('source size too small')
    count, rem = divmod(size - len(BODY), len(COMMENT))
    return BODY + COMMENT * count + (b'#' + b' ' * (rem - 1) if rem else b'')


def measure(worktree, fixture, query, seed):
    before = time.perf_counter_ns()
    result = subprocess.run(
        [sys.executable, '-m', 'aether', str(fixture), '--issue', query, '--mode', 'hybrid'],
        cwd=worktree, env={**os.environ, 'PYTHONPATH': '', 'PYTHONNOUSERSITE': '1',
                            'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONHASHSEED': str(seed)},
        capture_output=True, timeout=90,
    )
    return {
        'exit': result.returncode, 'wall_ms': round((time.perf_counter_ns() - before) / 1e6, 3),
        'peak_rss_bytes': resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss * 1024,
        'output_digest': hashlib.sha256(result.stdout).hexdigest(),
        'stderr': result.stderr.decode().strip().splitlines()[-1:] or [],
        'status': json.loads(result.stdout)['status'] if result.returncode == 0 else None,
    }


def fixture_at(root, name, count, size, extra=0):
    place = root / name
    place.mkdir()
    for i in range(count):
        (place / f'module_{i:04}.py').write_bytes(source(size + (extra if i == count-1 else 0)))
    return place


def git_head(worktree):
    proc = subprocess.run(
        ['git', '-C', str(worktree), 'rev-parse', 'HEAD'],
        capture_output=True, text=True, check=True,
    )
    return proc.stdout.strip()


def clean_source(worktree):
    # Require runnable package bytes from the Git revision, not a modified
    # checkout or imported extras. The harness itself may live elsewhere.
    if not (worktree / 'aether' / '__main__.py').is_file():
        raise ValueError('worktree must be an Aether Git checkout')
    status = subprocess.run(
        ['git', '-C', str(worktree), 'status', '--porcelain',
         '--untracked-files=all', '--', 'aether'],
        capture_output=True, text=True, check=True,
    )
    if status.stdout:
        raise ValueError('Aether package must be clean before benchmarking')
    return git_head(worktree)


def run(worktree, repeat):
    commit = clean_source(worktree)
    scenarios = []
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        specs = [
            ('file_count_exact', 1000, len(BODY), 0, None),
            ('file_count_plus_one', 1001, len(BODY), 0, 'Source snapshot exceeds 1,000 Python files'),
            ('file_bytes_exact', 1, 384000, 0, None),
            ('file_bytes_plus_one', 1, 384000, 1, 'Python file exceeds size limit: module_0000.py'),
            ('snapshot_bytes_exact', 256, 131072, 0, None),
            ('snapshot_bytes_plus_one', 256, 131072, 1, 'Source snapshot exceeds 32 MiB'),
        ]
        for name, count, size, extra, error in specs:
            place = fixture_at(root, name, count, size, extra)
            assert len(list(place.glob('*.py'))) == count
            assert sum(f.stat().st_size for f in place.iterdir()) == count*size + extra
            for query in (ABSENT, FOUND) if error is None else (FOUND,):
                samples = []
                for seed in range(1, repeat+1):
                    # One fresh supervisor per run, so its child RSS cannot inherit
                    # the largest measurement from an earlier trial.
                    worker = subprocess.run(
                        [sys.executable, __file__, str(worktree), '--worker', str(place), query, str(seed)],
                        capture_output=True, text=True, check=True, timeout=100)
                    row = json.loads(worker.stdout)
                    if error:
                        assert row['exit'] == 2 and row['status'] is None and any(error in line for line in row['stderr']), row
                    else:
                        assert row['exit'] == 0 and row['status'] == ('review' if query == FOUND else 'insufficient_evidence'), row
                    samples.append(row)
                assert len({r['output_digest'] for r in samples}) == 1
                scenarios.append({
                    'case': name, 'files': count, 'raw_bytes': count*size + extra,
                    'query': query, 'repeats': samples,
                    'wall_ms_median': statistics.median(r['wall_ms'] for r in samples),
                    'peak_rss_bytes_max': max(r['peak_rss_bytes'] for r in samples),
                })
                print('checked', name, query, file=sys.stderr, flush=True)
    if clean_source(worktree) != commit:
        raise ValueError('Aether revision changed during benchmarking')
    return {'source_baseline_commit': commit, 'platform': platform.platform(),
            'cpu': next((line.split(':', 1)[1].strip() for line in Path('/proc/cpuinfo').read_text().splitlines()
                         if line.startswith('model name')), None),
            'python': platform.python_version(), 'mode': 'hybrid',
            'scope': 'Linux cloud; fresh processes; disk cache not controlled; synthetic inputs',
            'scenarios': scenarios}


if __name__ == '__main__':
    if sys.platform != 'linux':
        raise SystemExit('This script uses Linux peak RSS units')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('worktree', type=Path)
    p.add_argument('--repeat', type=int, choices=range(1, 6), default=3)
    p.add_argument('--worker', nargs=3, help=argparse.SUPPRESS)
    a = p.parse_args()
    if a.worker:
        print(json.dumps(measure(a.worktree, Path(a.worker[0]), a.worker[1], int(a.worker[2]))))
    else:
        print(json.dumps(run(a.worktree.resolve(), a.repeat), indent=2))
