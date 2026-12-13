"""Validate the required shape of Aether result schema version 1."""
import re

SCHEMA_VERSION = 1


def require(condition, label):
    if not condition:
        raise ValueError(f'invalid result field: {label}')


def is_digest(value):
    return isinstance(value, str) and re.fullmatch('[a-f0-9]{64}', value) is not None


def is_text_list(value):
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def validate_result(result):
    """Reject missing or unsupported versions before validating the payload."""
    if not isinstance(result, dict) or 'schema_version' not in result:
        raise ValueError('missing result schema_version')
    version = result['schema_version']
    if type(version) is not int or version != SCHEMA_VERSION:
        raise ValueError(f'unsupported result schema_version: {version!r}')
    require(is_digest(result.get('snapshot_sha256')), 'snapshot_sha256')
    require(result.get('mode') in ('lexical', 'hybrid'), 'mode')
    evidence = result.get('evidence')
    require(isinstance(evidence, list) and len(evidence) <= 5, 'evidence')
    require(result.get('status') == ('review' if evidence else 'insufficient_evidence'),
            'status')
    require(is_text_list(result.get('review_steps')), 'review_steps')
    # This is a plan-only CLI: execution would require another, explicit contract.
    require(result.get('tests_executed') is False, 'tests_executed')
    for row in evidence:
        require(isinstance(row, dict), 'evidence entry')
        require(isinstance(row.get('path'), str) and row['path'] != '', 'evidence.path')
        start, end = row.get('start_line'), row.get('end_line')
        require(type(start) is int and type(end) is int and 1 <= start <= end,
                'evidence line bounds')
        require('symbol' in row and (row['symbol'] is None or isinstance(row['symbol'], str)),
                'evidence.symbol')
        for field in ('file_sha256', 'span_sha256'):
            require(is_digest(row.get(field)), 'evidence.' + field)
        for field in ('matched_terms', 'citation_terms'):
            require(is_text_list(row.get(field)), 'evidence.' + field)
    if 'selection' in result:
        selection = result['selection']
        require(isinstance(selection, dict), 'selection')
        require(isinstance(selection.get('policy'), str) and bool(selection['policy']),
                'selection.policy')
        count = selection.get('filtered_candidates')
        require(type(count) is int and count >= 0, 'selection.filtered_candidates')
        require('reason' in selection and
                (selection['reason'] is None if evidence
                 else isinstance(selection['reason'], str) and bool(selection['reason'])),
                'selection.reason')
