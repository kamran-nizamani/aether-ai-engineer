from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from aether.__main__ import plan, snapshot, terms
from aether.provenance import verify


class OptionAnchorTest(unittest.TestCase):
    def test_exact_registered_flag_is_cited_without_running_source(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "cli.py").write_text(
                "raise RuntimeError('not executed')\n"
                "def register(parser):\n"
                "    parser.add_argument(\n"
                "        '--fixtures',\n"
                "    )\n",
                encoding="utf-8",
            )
            issue = "Honor `--fixtures`"
            result = plan(root, issue, anchored=True)
            self.assertEqual(
                result["selection"]["policy"],
                "one_rare_plus_coterm_or_registered_option_v2",
            )
            row, = result["evidence"]
            self.assertEqual((row["start_line"], row["end_line"]), (4, 4))
            self.assertEqual(row["citation_terms"], ["fixtures"])
            self.assertEqual(verify(snapshot(root), issue, result, terms)["citations"], 1)
            self.assertFalse(plan(root, issue, "lexical", anchored=True)["evidence"])
            self.assertFalse(plan(root, issue, selective=True)["evidence"])

    def test_comments_prefixes_and_unrelated_calls_do_not_qualify(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "cli.py").write_text(
                "# --fixtures\n"
                "printer.warn('--fixtures')\n"
                "parser.addoption('--fixtures-extra')\n",
                encoding="utf-8",
            )
            self.assertFalse(plan(root, "Honor `--fixtures`", anchored=True)["evidence"])
