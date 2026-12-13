"""Apply preregistered gates to aligned baseline/candidate retrieval reports."""
import argparse
from fractions import Fraction
import json
from pathlib import Path

# Frozen before defining or scoring the final hold-out. See docs/acceptance.md.
MIN_TOP5_RETENTION = Fraction(4, 5)
MAX_FALSE_REVIEW_RATE = Fraction(1, 4)
MIN_BASELINE_HITS = 10
MIN_NEGATIVES = 12


def require_bool(value):
    if type(value) is not bool:
        raise ValueError("Case outcomes must be booleans")
    return value


def read_positives(rows):
    result = {}
    for row in rows:
        key = row['id']
        if not isinstance(key, str) or not key or key in result:
            raise ValueError(f"Missing or duplicate positive ID: {key!r}")
        hit, review = require_bool(row['top5']), require_bool(row['review'])
        if hit and not review:
            raise ValueError(f"Hit without a review: {key}")
        result[key] = hit, review
    return result


def report_rate(numerator, denominator):
    return {'numerator': numerator, 'denominator': denominator,
            'rate': round(numerator / denominator, 6) if denominator else None}


def assess(baseline, candidate):
    """Compare the very same cases; trust case outcomes, not aggregate claims."""
    bp, cp = (read_positives(obj['positives']) for obj in (baseline, candidate))
    bn, cn = (obj['negatives'] for obj in (baseline, candidate))
    if not isinstance(bn, dict) or not isinstance(cn, dict):
        raise ValueError("Negative results must map case IDs to review booleans")
    if bp.keys() != cp.keys() or bn.keys() != cn.keys() or bp.keys() & bn.keys():
        raise ValueError("Reports must have aligned, disjoint positive and negative IDs")
    if any(not key for key in bn):
        raise ValueError("Missing negative ID")
    for value in (*bn.values(), *cn.values()):
        require_bool(value)
    baseline_hits = sum(hit for hit, _ in bp.values())
    candidate_hits = sum(hit for hit, _ in cp.values())
    retained = sum(bp[k][0] and cp[k][0] for k in bp)
    false_reviews = sum(cn.values())
    negative_count = len(cn)
    enough = baseline_hits >= MIN_BASELINE_HITS and negative_count >= MIN_NEGATIVES
    retention_ok = bool(baseline_hits) and Fraction(retained, baseline_hits) >= MIN_TOP5_RETENTION
    false_ok = bool(negative_count) and Fraction(false_reviews, negative_count) <= MAX_FALSE_REVIEW_RATE
    status = "insufficient_sample" if not enough else ("pass" if retention_ok and false_ok else "fail")
    return {
        'status': status,
        'thresholds': {'min_retention': '4/5', 'max_false_review_rate': '1/4',
                       'min_baseline_hits': MIN_BASELINE_HITS, 'min_negatives': MIN_NEGATIVES},
        'top5': {'baseline': baseline_hits, 'candidate': candidate_hits,
                 'retained': retained, 'lost': baseline_hits - retained,
                 'gained': candidate_hits - retained},
        'retention': report_rate(retained, baseline_hits),
        'coverage': {'baseline': report_rate(sum(rv for _, rv in bp.values()), len(bp)),
                     'candidate': report_rate(sum(rv for _, rv in cp.values()), len(cp))},
        'negative_review_rate': report_rate(false_reviews, negative_count),
        'negative_control_transitions': {
            'removed': sorted(k for k in bn if bn[k] and not cn[k]),
            'unchanged_review': sorted(k for k in bn if bn[k] and cn[k]),
            'unchanged_abstention': sorted(k for k in bn if not bn[k] and not cn[k]),
            'introduced': sorted(k for k in bn if not bn[k] and cn[k]),
        },
    }


def unique_keys(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path, help='JSON mapping run names to case outcomes')
    parser.add_argument('--baseline', default='hybrid')
    parser.add_argument('--candidate', required=True)
    options = parser.parse_args(argv)
    if options.baseline == options.candidate:
        parser.error('baseline and candidate run names must differ')
    try:
        data = json.loads(options.report.read_text(encoding='utf-8'), object_pairs_hook=unique_keys)
        result = assess(data[options.baseline], data[options.candidate])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    return {'pass': 0, 'fail': 1, 'insufficient_sample': 2}[result['status']]


if __name__ == '__main__':
    raise SystemExit(main())
