"""Check citation provenance offline without rerunning ranking or importing sources."""
import argparse
import ast
import hashlib
import io
import json
import math
import os
import stat
from pathlib import Path

from aether.contract import validate_result

MAX_RESULT_BYTES = 1024 * 1024
MAX_RESULT_DEPTH = 64


def digest_text(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def source_lines(source):
    """Read Python physical lines; form-feed and Unicode separators are not EOL."""
    return list(io.StringIO(source, newline=''))


def snapshot_digest(files):
    manifest = json.dumps([(path, digest) for path, _, digest in files], separators=(',', ':'))
    return digest_text(manifest)


def cite(lines, start, end, file_digest, query, tokenize_terms):
    """Identify exact decoded inclusive source lines, including their line breaks."""
    if type(start) is not int or type(end) is not int or not 1 <= start <= end <= len(lines):
        raise ValueError(f'invalid citation range: {start!r} to {end!r}')
    excerpt = ''.join(lines[start - 1:end])
    return {
        'file_sha256': file_digest,
        'span_sha256': digest_text(excerpt),
        'citation_terms': sorted(query & tokenize_terms(excerpt)),
    }


def verify_symbol(source, mode, row):
    symbol = row['symbol']
    if symbol is None:
        # Line-only citations make no AST symbol claim.
        return
    if mode == 'hybrid':
        try:
            tree = ast.parse(source)
        except (SyntaxError, ValueError, RecursionError):
            tree = None
        if tree is not None and any(
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and (node.name, node.lineno, node.end_lineno)
            == (symbol, row['start_line'], row['end_line'])
            for node in ast.walk(tree)
        ):
            return
    raise ValueError('symbol identity mismatch')


def verify(files, issue, result, tokenize_terms):
    """Validate source identifiers, line bounds and citation terms, not diagnosis."""
    validate_result(result)
    if result['snapshot_sha256'] != snapshot_digest(files):
        raise ValueError('snapshot digest mismatch')
    by_path = {path: (source, digest) for path, source, digest in files}
    query = tokenize_terms(issue)
    seen = set()
    evidence = result['evidence']
    for row in evidence:
        path = row['path']
        if path not in by_path or path in seen:
            raise ValueError(f'unknown or repeated citation path: {path!r}')
        seen.add(path)
        source, digest = by_path[path]
        try:
            expected = cite(source_lines(source), row['start_line'],
                            row['end_line'], digest, query, tokenize_terms)
            for field, value in expected.items():
                if row[field] != value:
                    raise ValueError(f'{field} mismatch')
            verify_symbol(source, result['mode'], row)
            # Ranking matches include path terms as well as the entire file;
            # the citation span alone is not enough to check this claim.
            whole_file_matches = sorted(query & (tokenize_terms(source) | tokenize_terms(path)))
            if row['matched_terms'] != whole_file_matches:
                raise ValueError('matched_terms mismatch')
        except (KeyError, ValueError) as exc:
            raise ValueError(f'{path}: {exc}') from exc
    return {'status': 'verified', 'citations': len(seen)}


def unique_object(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f'duplicate result key: {key}')
        result[key] = value
    return result


def reject_nonfinite(value):
    raise ValueError(f'non-finite JSON number: {value}')


def finite_float(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError('non-finite JSON number')
    return number


def load_result(data):
    # Python's decoder accepts non-standard NaN/Infinity by default.
    # Validate even optional extension fields before trusting the document.
    try:
        result = json.loads(data, object_pairs_hook=unique_object,
                            parse_constant=reject_nonfinite, parse_float=finite_float)
    except RecursionError as exc:
        raise ValueError('result JSON exceeds nesting limit') from exc
    stack = [(result, 0)]
    while stack:
        value, depth = stack.pop()
        if depth > MAX_RESULT_DEPTH:
            raise ValueError('result JSON exceeds nesting limit')
        if isinstance(value, dict):
            stack.extend((child, depth + 1) for child in value.values())
        elif isinstance(value, list):
            stack.extend((child, depth + 1) for child in value)
    return result


def same_file_revision(expected, observed):
    """Compare observable identity, type, size and write metadata."""
    return (stat.S_ISREG(observed.st_mode)
            and os.path.samestat(expected, observed)
            and (expected.st_size, expected.st_mtime_ns, expected.st_ctime_ns)
            == (observed.st_size, observed.st_mtime_ns, observed.st_ctime_ns))


def read_result_file(path):
    """Bound a read to the regular result descriptor that was checked."""
    # Stable symlinks to regular files are supported; stat follows them.
    metadata = path.stat()
    if not stat.S_ISREG(metadata.st_mode):
        raise ValueError('result must be a regular file')

    def open_regular(name, flags):
        # A concurrent replacement with a FIFO must not block the verifier.
        fd = os.open(name, flags | getattr(os, 'O_NONBLOCK', 0))
        try:
            opened = os.fstat(fd)
            if not same_file_revision(metadata, opened):
                raise ValueError('result file changed before reading')
            return fd
        except BaseException:
            os.close(fd)
            raise

    with open(path, 'rb', opener=open_regular) as handle:
        data = handle.read(MAX_RESULT_BYTES + 1)
        if not same_file_revision(metadata, os.fstat(handle.fileno())):
            raise ValueError('result file changed while reading')
        # The descriptor may still be stable even if a result symlink was
        # redirected or removed. Follow the selected path once more without
        # opening it; reject an observable change to its target.
        try:
            current = path.stat()
        except OSError as exc:
            raise ValueError('result path changed while reading') from exc
        if not same_file_revision(metadata, current):
            raise ValueError('result path changed while reading')
        return data


def main(argv=None):
    from aether.__main__ import snapshot, terms

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('result', type=Path, help='JSON from python -m aether')
    parser.add_argument('--issue', required=True, help='Original issue text')
    args = parser.parse_args(argv)
    if not args.source.is_dir() or args.source.is_symlink():
        parser.error('source must be a local directory, not a symlink')
    if not args.issue.strip() or len(args.issue) > 16_000:
        parser.error('issue must contain between 1 and 16,000 characters')
    try:
        data = read_result_file(args.result)
        if len(data) > MAX_RESULT_BYTES:
            raise ValueError('result exceeds 1 MiB')
        result = load_result(data)
        validate_result(result)
        print(json.dumps(verify(snapshot(args.source), args.issue, result, terms)))
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
