import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'evaluation'))
from audit import fuse, run


class AuditTest(unittest.TestCase):
    def test_fusion_promotes_shared_result(self):
        self.assertEqual(fuse(['a','b','c'], ['d','b','a']), ['a','b','d','c'])
        self.assertEqual(fuse([], []), [])
        self.assertEqual(fuse(['x','y'], ['y','x'], 1), ['x'])

    def test_report_distinguishes_rank_and_false_review(self):
        with TemporaryDirectory() as sandbox:
            root = Path(sandbox)
            source = root/'toy'
            source.mkdir()
            (source/'player.py').write_text('def track_total(): return 1\n', encoding='utf-8')
            report = run(root,[{'id':'toy', 'issue':'track total',
                               'expected_files':['player.py']}],
                         [{'id':'match-vocabulary', 'snapshot':'toy','issue':'train track'}])
            self.assertEqual(report['scores']['fusion'],
                             {'top_1':1,'top_5':1,'negative_review':1})
