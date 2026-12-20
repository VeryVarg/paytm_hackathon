"""Guardrail: destructive SQL lives only in files that are allowed to hold it, and cleanup asks first."""
from __future__ import annotations

import re

import pytest

from tests.guardrails.repo_files import ROOT, read, rel, repo_files

pytestmark = pytest.mark.guardrail

DROPPING = re.compile(r"\b(drop\s+(table|schema|database)|truncate)\b", re.I)
DELETING = re.compile(r"\bdelete\s+from\b", re.I)
MAY_DROP = frozenset({"db/cleanup.py", "db/load_supabase.py"})
MAY_DELETE = frozenset({"worker/publish.py", "db/cleanup.py", "db/load_supabase.py", "db/load_payments.py"})
PROJECT_PYTHON_DIRS = ("worker/", "pipeline/", "db/", "eval/", "generator/")


def project_python() -> list:
    return [p for p in repo_files() if p.suffix == ".py" and rel(p).startswith(PROJECT_PYTHON_DIRS)]


def test_drop_and_truncate_only_in_allowed_files() -> None:
    bad = [rel(p) for p in project_python() if rel(p) not in MAY_DROP and DROPPING.search(read(p))]
    assert not bad, f"DROP/TRUNCATE outside the allowed files: {bad}"


def test_delete_only_in_allowed_files() -> None:
    bad = [rel(p) for p in project_python() if rel(p) not in MAY_DELETE and DELETING.search(read(p))]
    assert not bad, f"DELETE FROM outside the allowed files: {bad}"


def test_cleanup_script_is_dry_run_by_default() -> None:
    script = ROOT / "db" / "cleanup.py"
    if not script.exists():
        pytest.skip("cleanup script not written yet")
    text = read(script)
    assert "--execute" in text, "cleanup must require an explicit --execute flag"
    assert "confirm_phrase" in text, "cleanup must require a typed confirmation phrase"
