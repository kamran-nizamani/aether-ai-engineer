"""Small deterministic smoke evaluation; not an external benchmark."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aether.__main__ import plan

CASES = (
    ('shipping_total', 'shipping total rounds weight price'),
    ('invoice_discount', 'invoice discount mishandles zero'),
    ('calendar_week', 'calendar week includes Sunday'),
    ('playlist_sort', 'playlist sort reverses equal entries'),
    ('raster_width', 'raster width rounds pixels'),
    ('temperature_label', 'temperature label shows Celsius'),
    ('csv_header', 'csv header strips whitespace'),
    ('budget_cap', 'budget cap excludes boundary amount'),
    ('inventory_count', 'inventory count repeats stock'),
    ('title_case', 'title case truncates prefixes'),
)
UNKNOWN = ('galaxy nebula telescope', 'glacier sediment erosion')


def evaluate():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        for i, (symbol, _) in enumerate(CASES):
            (root / f'component_{i}.py').write_text(
                f'def {symbol}(value):\n    return int(value)\n', encoding='utf-8')
        # Cross-references intentionally create lexical distractions.
        (root / 'notes.py').write_text('\n'.join(f'# {q}' for _, q in CASES), encoding='utf-8')
        report = {}
        for mode in ('lexical', 'hybrid'):
            results = [plan(root, issue, mode)['evidence'] for _, issue in CASES]
            report[mode] = {
                'cases': len(CASES),
                'top_1': sum(bool(rows) and rows[0]['path'] == f'component_{i}.py'
                             for i, rows in enumerate(results)),
                'top_5': sum(any(row['path'] == f'component_{i}.py' for row in rows)
                             for i, rows in enumerate(results)),
                'unknown_abstained': sum(plan(root, issue, mode)['status'] == 'insufficient_evidence'
                                         for issue in UNKNOWN),
                'unknown_cases': len(UNKNOWN),
            }
        return report


if __name__ == '__main__':
    print(json.dumps(evaluate(), indent=2))
