"""Score an offline checkout of the pinned Python snapshots."""
import argparse
import json
from pathlib import Path
import sys
import tokenize

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aether.__main__ import plan


def measure(data, root):
    details = {'lexical': [], 'hybrid': []}
    for case in data:
        snapshot = root / case['id']
        if not snapshot.is_dir():
            raise FileNotFoundError(f'Missing snapshot {case["id"]}')
        expected = set(case['expected_files'])
        for mode, rows in details.items():
            try:
                results = plan(snapshot, case['issue'], mode)
            except ValueError as exc:
                rows.append({'id': case['id'], 'error': str(exc)})
                continue
            evidence = results['evidence']
            paths = [item['path'] for item in evidence]
            def valid(item):
                with tokenize.open(snapshot / item['path']) as source:
                    lines = len(source.read().splitlines())
                return 1 <= item['start_line'] <= item['end_line'] <= lines
            rows.append({
                'id': case['id'],
                'top_1': bool(paths and paths[0] in expected),
                'top_5': bool(expected.intersection(paths)),
                'evidence': len(evidence),
                'valid_ranges': sum(valid(item) for item in evidence),
                'returned': paths,
                'snapshot_sha256': results['snapshot_sha256'],
            })
    return {mode: {
        'cases': len(rows),
        'errors': sum('error' in row for row in rows),
        'top_1': sum(row.get('top_1', False) for row in rows),
        'top_5': sum(row.get('top_5', False) for row in rows),
        'valid_ranges': sum(row.get('valid_ranges', 0) for row in rows),
        'evidence': sum(row.get('evidence', 0) for row in rows),
        'details': rows,
    } for mode, rows in details.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshots', type=Path)
    args = parser.parse_args()
    data = json.loads(Path(__file__).with_name('real_issues.json').read_text())
    print(json.dumps(measure(data, args.snapshots), indent=2))


if __name__ == '__main__':
    main()
