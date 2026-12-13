"""Prepare the checked-in public benchmark snapshots without source checkout."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aether.__main__ import MAX_BYTES, MAX_FILES, MAX_SNAPSHOT_BYTES, SKIP
from evaluation.fixtures import relative_parts, snapshot_id, validate_fixtures


def git(repository, *args):
    return subprocess.run(
        ['git', '-c', 'core.hooksPath=/dev/null', '-c', 'protocol.file.allow=never',
         '-C', str(repository), *args],
        check=True, stdout=subprocess.PIPE, timeout=180,
    ).stdout


def validate_case(case):
    snapshot_id(case['id'])
    if not re.fullmatch(r'[\w.-]+/[\w.-]+', case['repo'], re.ASCII):
        raise ValueError(f'Invalid public repository: {case["repo"]!r}')
    relative_parts(case['repo'])
    if not re.fullmatch(r'[0-9a-f]{40}', case['revision']):
        raise ValueError(f'Expected full commit SHA for {case["id"]}')
    relative_parts(case['package'])


def copy_package(repository, case, output):
    validate_case(case)
    revision, package = case['revision'], case['package']
    tip = git(repository, 'rev-parse', '--verify', revision + '^{commit}').decode().strip()
    if tip != revision:
        raise ValueError(f'Unexpected commit for {case["id"]}')
    package_tree = tip + ':' + package
    if git(repository, 'cat-file', '-t', package_tree).strip() != b'tree':
        raise ValueError(f'Invalid package tree: {package}')
    listing = git(repository, 'ls-tree', '-rlz', package_tree)
    selected = []
    total = 0
    for line in listing.split(b'\x00'):
        if not line:
            continue
        meta, path = line.split(b'\t', 1)
        mode, kind, blob, size = meta.split()
        if kind != b'blob' or mode not in (b'100644', b'100755') or not path.endswith(b'.py'):
            continue
        parts = relative_parts(path.decode('utf-8'))
        if any(dir_name.startswith('.') or dir_name in SKIP for dir_name in parts[:-1]):
            continue
        size = int(size)
        total += size
        if size > MAX_BYTES or total > MAX_SNAPSHOT_BYTES or len(selected) >= MAX_FILES:
            raise ValueError(f'Snapshot exceeds source limits: {case["id"]}')
        selected.append((blob.decode('ascii'), size, parts))
    output.mkdir()
    for blob, size, parts in selected:
        data = git(repository, 'cat-file', 'blob', blob)
        if len(data) != size:
            raise ValueError(f'Unexpected blob size: {blob}')
        file = output.joinpath(*parts)
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)


def prepare(output, rows, negatives, *, negative_sources=(), validate=None):
    if output.is_symlink():
        raise ValueError(f'Destination is a symlink: {output}')
    output = output.resolve()
    if output.exists():
        raise ValueError(f'Destination already exists: {output}')
    groups = defaultdict(list)
    names = set()
    for case in [*rows, *negative_sources]:
        validate_case(case)
        if case['id'] in names:
            raise ValueError(f'Duplicate snapshot ID: {case["id"]}')
        names.add(case['id'])
        groups[case['repo']].append(case)
    with TemporaryDirectory(prefix='.aether-prep-', dir=output.parent) as temp:
        temp = Path(temp)
        staged = temp / 'snapshots'
        staged.mkdir()

        def prepare_group(group):
            i, (repo, cases) = group
            cache = temp / f'git-{i}'
            cache.mkdir()
            git(cache, 'init', '--bare', '--quiet')
            revisions = sorted({case['revision'] for case in cases})
            git(cache, 'fetch', '--no-tags', '--depth=1', f'https://github.com/{repo}.git',
                *revisions)
            for case in cases:
                copy_package(cache, case, staged / case['id'])

        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(prepare_group, enumerate(sorted(groups.items()))))
        validate_fixtures(staged, rows, negatives)
        if validate is not None:
            validate(staged)
        if output.exists():
            raise ValueError(f'Destination already exists: {output}')
        staged.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path, help='new directory to populate')
    args = parser.parse_args()
    directory = Path(__file__).parent
    first, second, negatives = [
        json.loads((directory / name).read_text(encoding='utf-8'))
        for name in ('real_issues.json', 'secondary_issues.json', 'out_of_scope.json')
    ]
    prepare(args.destination, first + second, negatives)
    print(f'Prepared {len(first) + len(second)} verified source snapshots.')


if __name__ == '__main__':
    main()
