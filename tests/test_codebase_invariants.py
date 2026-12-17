"""Structural refactoring invariants: <=200 lines, <=1 class/file, single-line args, inline 1-liners."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_EXCLUDED_DIRS = {".venv", "venv", "__pycache__", ".git", ".tools", ".certs"}
_CODE_SUFFIXES = {".py", ".html", ".css", ".js", ".ps1"}
_MAX_LINES = 200


def _iter_code_files() -> list[Path]:
    return [p for p in _REPO_ROOT.rglob("*") if p.is_file() and p.suffix in _CODE_SUFFIXES and not (set(p.parts) & _EXCLUDED_DIRS)]


def _iter_prod_python_files() -> list[Path]:
    return [p for p in _iter_code_files() if p.suffix == ".py" and "tests" not in p.parts]


class TestCodebaseInvariants(unittest.TestCase):
    def test_all_code_files_within_200_lines(self) -> None:
        violations = [(len(p.read_text(encoding="utf-8").splitlines()), str(p.relative_to(_REPO_ROOT))) for p in _iter_code_files()]
        over = [(cnt, rel) for cnt, rel in violations if cnt > _MAX_LINES]
        self.assertEqual(over, [], f"Files exceeding {_MAX_LINES} lines: {over}")

    def test_production_python_files_have_at_most_one_class(self) -> None:
        multi: list[tuple[str, list[str]]] = []
        for p in _iter_prod_python_files():
            tree = ast.parse(p.read_text(encoding="utf-8"))
            classes = [n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
            if len(classes) > 1: multi.append((str(p.relative_to(_REPO_ROOT)), classes))
        self.assertEqual(multi, [], f"Production files with multiple classes: {multi}")

    def test_production_python_uses_single_line_arguments_and_inline_simple_blocks(self) -> None:
        ml_defs: list[tuple[str, int, str]] = []
        ml_calls: list[tuple[str, int]] = []
        ml_single: list[tuple[str, int]] = []
        compound_types = (ast.If, ast.For, ast.While, ast.Try, ast.With, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef, ast.Match)

        for p in _iter_prod_python_files():
            rel = str(p.relative_to(_REPO_ROOT))
            src = p.read_text(encoding="utf-8")
            lines = src.splitlines()
            tree = ast.parse(src)
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if node.body[0].lineno - 1 > node.lineno: ml_defs.append((rel, node.lineno, node.name))
                elif isinstance(node, ast.Call):
                    if node.end_lineno and node.end_lineno > node.lineno: ml_calls.append((rel, node.lineno))
                elif isinstance(node, (ast.If, ast.For, ast.While)):
                    if len(node.body) == 1 and not isinstance(node.body[0], compound_types) and node.body[0].lineno > node.lineno:
                        ml_single.append((rel, node.lineno))
                    if node.orelse and len(node.orelse) == 1 and not isinstance(node.orelse[0], compound_types):
                        if node.orelse[0].lineno >= 2 and lines[node.orelse[0].lineno - 2].strip() == "else:":
                            ml_single.append((rel, node.orelse[0].lineno - 1))

        self.assertEqual(ml_defs, [], f"Multi-line function signatures: {ml_defs}")
        self.assertEqual(ml_calls, [], f"Multi-line function calls: {ml_calls}")
        self.assertEqual(ml_single, [], f"Multi-line single-statement blocks: {ml_single}")


if __name__ == "__main__": unittest.main()
