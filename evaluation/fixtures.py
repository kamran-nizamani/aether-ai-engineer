"""Validate benchmark fixtures before they can contribute to a score."""
from pathlib import Path
import re

from aether.__main__ import snapshot


def snapshot_id(value):
    if not isinstance(value, str) or not re.fullmatch(r'[\w.-]+', value, re.ASCII) or value in ('.', '..'):
        raise ValueError(f'Invalid snapshot ID: {value!r}')
    return value


def relative_parts(path):
    if not isinstance(path, str) or chr(92) in path or ':' in path or any(ord(c) < 32 for c in path):
        raise ValueError(f'Invalid relative path: {path!r}')
    parts = path.split('/')
    if any(part in ('', '.', '..') for part in parts):
        raise ValueError(f'Invalid relative path: {path!r}')
    return parts


def validate_fixtures(root, positives, negatives=()):
    """Reject missing input, not genuine no-evidence outputs."""
    root = Path(root).resolve(strict=True)
    gold = {}
    for case in positives:
        name = snapshot_id(case['id'])
        if name in gold:
            raise ValueError(f'Duplicate snapshot ID: {name}')
        expected = case['expected_files']
        if not expected:
            raise ValueError(f'No expected source paths: {name}')
        gold[name] = {'/'.join(relative_parts(path)) for path in expected}
    for case in negatives:
        gold.setdefault(snapshot_id(case['snapshot']), set())
    for name, expected in gold.items():
        candidate = root / name
        if candidate.is_symlink() or not candidate.is_dir():
            raise ValueError(f'Missing or invalid snapshot: {name}')
        files = {path for path, _, _ in snapshot(candidate)}
        if not files:
            raise ValueError(f'No eligible Python sources: {name}')
        missing = expected - files
        if missing:
            raise ValueError(f'Missing expected source in {name}: {sorted(missing)}')
