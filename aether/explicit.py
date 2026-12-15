"""Recognize explicit command-line options without executing source."""
import ast
import re

FLAG = re.compile(r"(?<![\w-])--[A-Za-z][\w-]*(?![\w-])")


def requested_flags(issue):
    return set(FLAG.findall(issue))


def option_anchors(tree, flags):
    """Match exact literal arguments to argparse or pytest option registration."""
    anchors = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr in {"add_argument", "addoption"}):
            for arg in node.args:
                if (isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                        and arg.value in flags):
                    anchors.append((arg.lineno, arg.end_lineno))
    return anchors
