"""Check how the opt-in evidence filter trades coverage for abstention."""
import argparse
import json
from pathlib import Path
from evaluate import plan
from fixtures import validate_fixtures


def cases(name):
    return json.loads(Path(__file__).with_name(name).read_text())


def compare(root, rows, negatives, *, include_anchored=False):
    validate_fixtures(root, rows, negatives)
    scores = {}
    for mode in ('lexical', 'hybrid'):
        policies = ('', 'selective', 'anchored') if include_anchored else ('', 'selective')
        for policy in policies:
            key = f'{mode}+{policy}' if policy else mode
            def candidates(snapshot, issue):
                return [x['path'] for x in plan(root / snapshot, issue, mode,
                                               selective=policy == 'selective',
                                               anchored=policy == 'anchored')['evidence']]
            positives = []
            for c in rows:
                hits = candidates(c['id'], c['issue'])
                positives.append({'id': c['id'], 'review': bool(hits),
                                  'top5': bool(set(hits) & set(c['expected_files']))})
            neg = {n['id']: bool(candidates(n['snapshot'], n['issue'])) for n in negatives}
            scores[key] = {
                'review_coverage': sum(r['review'] for r in positives),
                'top_5': sum(r['top5'] for r in positives),
                'false_reviews': sum(neg.values()),
                'positive_cases': len(positives), 'negative_cases': len(neg),
                'positives': positives, 'negatives': neg,
            }
    return scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshots', type=Path)
    parser.add_argument('--set', choices=('first', 'second'), default='second')
    parser.add_argument('--include-anchored', action='store_true')
    args = parser.parse_args()
    if args.set == 'first':
        rows, neg = cases('real_issues.json'), []
    else:
        rows, neg = cases('secondary_issues.json'), cases('out_of_scope.json')
    print(json.dumps(compare(args.snapshots, rows, neg, include_anchored=args.include_anchored), indent=2))


if __name__ == '__main__':
    main()
