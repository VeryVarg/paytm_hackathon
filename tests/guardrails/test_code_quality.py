"""Guardrail: the new modules keep the house rules (typed, small, no print, no silent errors, safe SQL)."""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

from tests.guardrails.repo_files import new_code_files, read, rel

pytestmark = pytest.mark.guardrail

MAX_FUNCTION_LINES = 50
MAX_FILE_LINES = 800
FILES = new_code_files()
IDS = [rel(p) for p in FILES]
MODULES = pytest.mark.parametrize("path", FILES, ids=IDS) if FILES else pytest.mark.skip(reason="no new modules yet")


def parse(path: Path) -> ast.Module:
    return ast.parse(read(path), filename=str(path))


def functions(tree: ast.AST) -> list[ast.FunctionDef | ast.AsyncFunctionDef]:
    return [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]


@MODULES
def test_file_is_not_too_long(path: Path) -> None:
    assert len(read(path).splitlines()) <= MAX_FILE_LINES


@MODULES
def test_functions_are_short(path: Path) -> None:
    long = [(f.name, f.end_lineno - f.lineno + 1) for f in functions(parse(path))
            if f.end_lineno - f.lineno + 1 > MAX_FUNCTION_LINES]
    assert not long, f"functions over {MAX_FUNCTION_LINES} lines: {long}"


@MODULES
def test_signatures_are_annotated(path: Path) -> None:
    missing = []
    for fn in functions(parse(path)):
        args = [*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs]
        args = [a for a in args if a.arg not in ("self", "cls")]
        if fn.returns is None or any(a.annotation is None for a in args):
            missing.append(fn.name)
    assert not missing, f"missing type annotations: {missing}"


@MODULES
def test_no_print_calls(path: Path) -> None:
    calls = [n.lineno for n in ast.walk(parse(path))
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "print"]
    assert not calls, f"use logging, not print, at lines {calls}"


@MODULES
def test_no_silent_error_handling(path: Path) -> None:
    bad = []
    for node in ast.walk(parse(path)):
        if not isinstance(node, ast.ExceptHandler):
            continue
        if node.type is None:
            bad.append((node.lineno, "bare except"))
        elif all(isinstance(s, ast.Pass) for s in node.body):
            bad.append((node.lineno, "except block only passes"))
    assert not bad, f"swallowed errors: {bad}"


@MODULES
def test_no_dynamic_code_or_shell(path: Path) -> None:
    bad = []
    for node in ast.walk(parse(path)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("eval", "exec"):
            bad.append((node.lineno, node.func.id))
        if isinstance(node, ast.keyword) and node.arg == "shell" and getattr(node.value, "value", False) is True:
            bad.append((node.value.lineno, "shell=True"))
    assert not bad, f"dynamic code or shell use: {bad}"


@MODULES
def test_sql_is_never_built_by_string_formatting(path: Path) -> None:
    """`execute()` must get a constant string or a psycopg.sql object, never an f-string, `+` or `%`."""
    bad = []
    for node in ast.walk(parse(path)):
        is_execute = (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                      and node.func.attr in ("execute", "executemany") and node.args)
        if not is_execute:
            continue
        first = node.args[0]
        if isinstance(first, ast.JoinedStr) or (isinstance(first, ast.BinOp) and isinstance(first.op, (ast.Add, ast.Mod))):
            bad.append(node.lineno)
    assert not bad, f"SQL built from strings at lines {bad}; use parameters or psycopg.sql"
