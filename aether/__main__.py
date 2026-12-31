"""Offline evidence ranking for a user-selected Python source snapshot."""
import argparse
import ast
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import stat
import tokenize
from collections import Counter

from aether.contract import SCHEMA_VERSION
from aether.explicit import requested_flags, option_anchors
from aether.provenance import cite, same_file_revision, snapshot_digest, source_lines

SKIP = {'.git', '.venv', '__pycache__', 'node_modules', 'build', 'dist'}
STOP = set('a an and are as at be by can for from have i in is it of on or should the to was when will with'.split())
MAX_FILES, MAX_BYTES = 1000, 384_000
MAX_SNAPSHOT_BYTES = 32 * 1024 * 1024


def terms(text):
    text = re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', text)
    return set(re.findall(r'[a-z0-9]{2,}', text.lower())) - STOP


def read_snapshot_file(path, metadata):
    """Validate the opened descriptor before reading enumerated source bytes."""
    def open_regular(name, flags):
        # On POSIX, reject a final-component symlink and avoid blocking if a
        # regular file was replaced by a FIFO between lstat and open.
        flags |= getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
        fd = os.open(name, flags)
        try:
            opened = os.fstat(fd)
            if not same_file_revision(metadata, opened):
                raise ValueError(f'Python file changed before reading: {path}')
            return fd
        except BaseException:
            os.close(fd)
            raise

    with open(path, 'rb', opener=open_regular) as handle:
        data = handle.read(MAX_BYTES + 1)
        if not same_file_revision(metadata, os.fstat(handle.fileno())):
            raise ValueError(f'Python file changed while reading: {path}')
        return data


def snapshot(root):
    """Read regular Python files only. Never import repository modules."""
    files = []
    total_bytes = 0

    def fail_on_walk_error(error):
        # os.walk otherwise silently skips directories it cannot enumerate.
        # A partial tree must not acquire a successful snapshot digest.
        raise error

    for base, dirs, names in os.walk(root, followlinks=False, onerror=fail_on_walk_error):
        dirs[:] = sorted(d for d in dirs if not d.startswith('.') and d not in SKIP
                         and not (Path(base) / d).is_symlink())
        for name in sorted(names):
            path = Path(base) / name
            if not name.endswith('.py'):
                continue
            # An enumerated Python path that disappears or cannot be stat'ed
            # is a snapshot failure, not a non-file to silently skip. lstat
            # excludes symlinks and other nonregular files without following them.
            metadata = path.lstat()
            if not stat.S_ISREG(metadata.st_mode):
                continue
            if len(files) >= MAX_FILES:
                raise ValueError('Source snapshot exceeds 1,000 Python files')
            if metadata.st_size > MAX_BYTES:
                raise ValueError(f'Python file exceeds size limit: {path.relative_to(root)}')
            raw = read_snapshot_file(path, metadata)
            if len(raw) > MAX_BYTES:
                raise ValueError(f'Python file exceeds size limit: {path.relative_to(root)}')
            total_bytes += len(raw)
            if total_bytes > MAX_SNAPSHOT_BYTES:
                raise ValueError("Source snapshot exceeds 32 MiB")
            try:
                encoding, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
                source = raw.decode(encoding)
            except (SyntaxError, UnicodeError, LookupError) as exc:
                raise ValueError(f'Cannot decode {path.relative_to(root)}') from exc
            files.append((path.relative_to(root).as_posix(), source, hashlib.sha256(raw).hexdigest()))
    return sorted(files)


def has_specific_anchor(query, frequencies, file_count, anchor):
    '''Require two locally rare query terms together in the cited anchor.'''
    rare_limit = max(1, file_count // 10)
    return sum(0 < frequencies[t] <= rare_limit for t in query & terms(anchor)) >= 2


def has_supported_anchor(query, frequencies, file_count, anchor):
    '''Require two distinct matches together, at least one locally rare.'''
    matched = query & terms(anchor)
    rare_limit = max(1, file_count // 10)
    return len(matched) >= 2 and any(0 < frequencies[t] <= rare_limit for t in matched)


def plan(root, issue, mode='hybrid', limit=5, *, selective=False, anchored=False):
    if selective and anchored:
        raise ValueError('selective and anchored are mutually exclusive')
    query = terms(issue)
    flags = requested_flags(issue) if anchored and mode == "hybrid" else set()
    files = snapshot(root)
    index = [(path, source, terms(source) | terms(path)) for path, source, _ in files]
    frequencies = Counter(term for _, _, words in index for term in words & query)
    by_path = {path: (source, digest) for path, source, digest in files}
    ranked = []
    filtered_count = 0
    for path, source, words in index:
        matches = words & query
        if not matches:
            continue
        lines = source_lines(source)
        # Positive inverse-frequency weights can round differently in ordinary
        # set-order sum (notably Python 3.11), defeating explicit tie-breaks.
        anchors = [(math.fsum(1 / frequencies[t] for t in terms(line) & matches), i)
                   for i, line in enumerate(lines, start=1)]
        best_score, line = max(anchors, key=lambda x: (x[0], -x[1]), default=(0, 1))
        if not best_score:
            continue
        end, symbol, bonus = line, None, 0.0
        exact = []
        if mode == 'hybrid':
            try:
                tree = ast.parse(source)
            except (SyntaxError, ValueError, RecursionError):
                tree = None
            candidates = []
            if tree:
                if flags:
                    exact = option_anchors(tree, flags)
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        score = math.fsum(1 / frequencies[t] for t in terms(node.name) & matches)
                        if score and node.end_lineno:
                            candidates.append((score, -node.lineno, node))
            if candidates:
                bonus, _, node = max(candidates, key=lambda c: (c[0], c[1]))
                line, end, symbol = node.lineno, node.end_lineno, node.name
        anchor = symbol if symbol else lines[line - 1]
        if selective and not has_specific_anchor(query, frequencies, len(files), anchor):
            filtered_count += 1
            continue
        if anchored and not has_supported_anchor(query, frequencies, len(files), anchor):
            supported = (
                (score, index) for score, index in anchors
                if score and has_supported_anchor(query, frequencies, len(files), lines[index - 1])
            )
            fallback = max(supported, key=lambda item: (item[0], -item[1]), default=None)
            if fallback is not None:
                line = end = fallback[1]
                symbol = None
            elif exact:
                line, end = min(exact)
                symbol = None
            else:
                filtered_count += 1
                continue
        score = math.fsum(1 / frequencies[t] for t in matches) + 2 * bonus
        ranked.append((score, {'path': path, 'start_line': line, 'end_line': end,
                               'symbol': symbol, 'matched_terms': sorted(matches)}))
    evidence = [item for _, item in sorted(ranked, key=lambda row: (-row[0], row[1]['path']))[:limit]]
    for row in evidence:
        source, file_digest = by_path[row['path']]
        row.update(cite(source_lines(source), row['start_line'], row['end_line'],
                        file_digest, query, terms))
    result = {
        'schema_version': SCHEMA_VERSION,
        'snapshot_sha256': snapshot_digest(files),
        'mode': mode,
        'status': 'review' if evidence else 'insufficient_evidence',
        'evidence': evidence,
        'review_steps': (['Confirm the issue against the cited code.',
                          'Add a focused regression test before changing behavior.',
                          'Run neighboring behavior tests after the fix.'] if evidence else []),
        'tests_executed': False,
    }
    if selective or anchored:
        result['selection'] = {
            'policy': ('one_rare_plus_coterm_or_registered_option_v2'
                       if anchored and mode == 'hybrid' and flags
                       else 'one_rare_plus_coterm_in_anchor_v1' if anchored
                       else 'two_rare_terms_in_anchor'),
            'filtered_candidates': filtered_count,
            'reason': ('no_specific_anchor' if filtered_count else 'no_matching_source')
            if not evidence else None,
        }
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--issue', required=True)
    parser.add_argument('--mode', choices=['lexical', 'hybrid'], default='hybrid')
    parser.add_argument('--limit', type=int, choices=range(1, 6), default=5)
    gate = parser.add_mutually_exclusive_group()
    gate.add_argument('--selective', action='store_true',
                        help='experimental: only surface candidates with a specific source anchor')
    gate.add_argument('--anchored', action='store_true',
                      help='experimental: require two terms together, including one locally rare')
    args = parser.parse_args(argv)
    if not args.source.is_dir() or args.source.is_symlink():
        parser.error('source must be a local directory, not a symlink')
    if not args.issue.strip() or len(args.issue) > 16_000:
        parser.error('issue must contain between 1 and 16,000 characters')
    try:
        result = plan(args.source, args.issue, args.mode, args.limit, selective=args.selective,
                      anchored=args.anchored)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
