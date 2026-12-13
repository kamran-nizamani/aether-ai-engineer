"""Compare file ranking on a separate set; audit false review signals."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
from evaluate import plan
from fixtures import validate_fixtures


def fuse(lexical, hybrid, count=5):
    """Equal-weight reciprocal ranks; stable ties favor lexical order."""
    ranks = {path: i for i, path in enumerate(lexical, 1)}
    scores = {}
    for mode in (lexical, hybrid):
        for i, path in enumerate(mode, 1):
            scores[path] = scores.get(path, 0) + Fraction(1, 10 + i)
    return sorted(scores, key=lambda path: (-scores[path], ranks.get(path, 99), path))[:count]


def ordered(root, text):
    out = {mode: [e['path'] for e in plan(root, text, mode)['evidence']]
           for mode in ('lexical', 'hybrid')}
    out['fusion'] = fuse(out['lexical'], out['hybrid'])
    return out


def run(root, cases, negatives):
    validate_fixtures(root, cases, negatives)
    modes = ('lexical', 'hybrid', 'fusion')
    report = {mode: {'top_1': 0, 'top_5': 0, 'negative_review': 0}
              for mode in modes}
    rows = {}
    for c in cases:
        paths = ordered(root/c['id'], c['issue'])
        expected = set(c['expected_files'])
        rows[c['id']] = paths
        for mode, items in paths.items():
            report[mode]['top_1'] += bool(items and items[0] in expected)
            report[mode]['top_5'] += bool(expected.intersection(items))
    negative_rows = {}
    for n in negatives:
        paths = ordered(root/n['snapshot'], n['issue'])
        negative_rows[n['id']] = paths
        for mode, items in paths.items():
            report[mode]['negative_review'] += bool(items)
    return {'cases': len(cases), 'negative_cases': len(negatives), 'scores': report,
            'rankings': rows, 'negative_rankings': negative_rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshots', type=Path)
    args = parser.parse_args()
    data = Path(__file__).parent
    rows = json.loads((data/'secondary_issues.json').read_text())
    negatives = json.loads((data/'out_of_scope.json').read_text())
    print(json.dumps(run(args.snapshots, rows, negatives), indent=2))


if __name__ == '__main__':
    main()
