"""Prepare and authenticate the frozen Aether holdout without ranking any cases."""
import argparse
import json
from hashlib import sha256
from pathlib import Path

from aether.__main__ import snapshot
from aether.provenance import snapshot_digest
from evaluation.fixtures import relative_parts, snapshot_id, validate_fixtures
from evaluation.prepare import prepare, validate_case

DIRECTORY = Path(__file__).resolve().parent
MANIFEST = DIRECTORY / 'holdout_v1.json'
LOCK = DIRECTORY / 'holdout_v1_lock.json'
DEVELOPMENT = ('real_issues.json', 'secondary_issues.json')
KINDS = ('unrelated', 'same_domain')
MIN_POSITIVES = 20
MIN_PER_KIND = 6


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def hash_file(path):
    return sha256(path.read_bytes()).hexdigest()


def commit_url(row):
    return f"https://github.com/{row['repo']}/commit/{row['revision']}"


def check_manifest(manifest, development_repos):
    """Check frozen case-label structure and prevent cross-repository leakage."""
    if type(manifest.get('version')) is not int or manifest['version'] != 1:
        raise ValueError('Expected holdout manifest version 1')
    positives, negative_sources, negatives = [
        manifest[field] for field in ('positives', 'negative_sources', 'negatives')
    ]
    seen, positive_repos, negative_repos = set(), set(), set()
    for rows, repositories in ((positives, positive_repos), (negative_sources, negative_repos)):
        for row in rows:
            validate_case(row)
            if row['id'] in seen:
                raise ValueError(f"Repeated case or snapshot ID: {row['id']}")
            seen.add(row['id'])
            repositories.add(row['repo'].casefold())
            if row['commit_url'] != commit_url(row):
                raise ValueError(f"Non-canonical commit provenance: {row['id']}")
    if positive_repos & negative_repos or (positive_repos | negative_repos) & development_repos:
        raise ValueError('Holdout source repositories must be disjoint')
    if len(positive_repos) < 3 or len(negative_repos) < 2 or len(positives) < MIN_POSITIVES:
        raise ValueError('Holdout needs 20 positives, three positive repos and two negative repos')
    distinct_issues = set()
    for row in positives:
        marker = row['id'].removeprefix(row['repo'].replace('/', '__') + '-')
        if not marker.isascii() or not marker.isdecimal() or row['fix_url'] != (
                f"https://github.com/{row['repo']}/pull/{marker}"):
            raise ValueError(f"Non-canonical fix provenance: {row['id']}")
        if row['label'] != 'ordinary_non_security_bug':
            raise ValueError(f"Unexpected positive label: {row['id']}")
        if not row['expected_files'] or any(not path.endswith('.py') for path in row['expected_files']):
            raise ValueError(f"Missing expected production Python paths: {row['id']}")
        for path in row['expected_files']:
            relative_parts(path)
        check_question(row, distinct_issues)
    available = {case['id'] for case in negative_sources}
    used = set()
    totals = dict.fromkeys(KINDS, 0)
    for row in negatives:
        snapshot_id(row['id'])
        if row['id'] in seen or row['snapshot'] not in available or row['kind'] not in KINDS:
            raise ValueError(f"Invalid or conflicting negative case: {row['id']}")
        seen.add(row['id'])
        used.add(row['snapshot'])
        totals[row['kind']] += 1
        if not row['why_out_of_scope'].strip():
            raise ValueError(f"Missing negative-label rationale: {row['id']}")
        check_question(row, distinct_issues)
    if available != used or any(count < MIN_PER_KIND for count in totals.values()):
        raise ValueError('Each negative cohort must have at least six controls and every snapshot must be used')
    return positives, negative_sources, negatives


def check_question(row, seen):
    issue = row['issue'].strip().casefold()
    if not issue or issue in seen:
        raise ValueError(f"Missing or repeated issue text: {row['id']}")
    seen.add(issue)


def compute_lock(root, positives, negative_sources, negatives, manifest_sha256):
    validate_fixtures(root, positives, negatives)
    root = Path(root)
    rows = {}
    for case in sorted([*positives, *negative_sources], key=lambda row: row['id']):
        files = snapshot(root / case['id'])
        rows[case['id']] = {
            'snapshot_sha256': snapshot_digest(files),
            'python_files': len(files),
        }
    return {'manifest_sha256': manifest_sha256, 'snapshots': rows}


def matched_lock(root, positives, negative_sources, negatives, manifest_sha256, lock):
    computed = compute_lock(root, positives, negative_sources, negatives, manifest_sha256)
    if computed != lock:
        raise ValueError('Holdout manifest or source bytes do not match the frozen lock')
    return computed


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'verify'))
    parser.add_argument('directory', type=Path)
    args = parser.parse_args(argv)
    try:
        manifest, lock = (read(path) for path in (MANIFEST, LOCK))
        development_repos = {row['repo'].casefold() for name in DEVELOPMENT
                             for row in read(DIRECTORY / name)}
        positives, negative_sources, negatives = check_manifest(manifest, development_repos)
        manifest_sha256 = hash_file(MANIFEST)
        if lock.get('manifest_sha256') != manifest_sha256:
            raise ValueError('Holdout manifest does not match the frozen lock')

        def verify(root):
            return matched_lock(root, positives, negative_sources, negatives, manifest_sha256, lock)

        if args.action == 'prepare':
            prepare(args.directory, positives, negatives, negative_sources=negative_sources, validate=verify)
        else:
            verify(args.directory)
        print(json.dumps({'status': 'verified', 'source_snapshots': len(positives) + len(negative_sources),
                          'positive_labels': len(positives), 'negative_labels': len(negatives),
                          'source_files': sum(row['python_files'] for row in lock['snapshots'].values()),
                          'rankings_run': False}))
    except (OSError, TypeError, KeyError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
