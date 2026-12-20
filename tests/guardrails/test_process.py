"""Guardrail: the commit-time safety net is actually installed on this clone."""
from __future__ import annotations

import os
import subprocess

import pytest

from tests.guardrails.repo_files import ROOT

pytestmark = pytest.mark.guardrail


def test_pre_commit_hook_exists_and_is_executable() -> None:
    hook = ROOT / ".githooks" / "pre-commit"
    assert hook.exists(), ".githooks/pre-commit is missing"
    assert os.access(hook, os.X_OK), "pre-commit hook is not executable (chmod +x)"


def test_git_uses_the_repo_hooks_folder() -> None:
    out = subprocess.run(["git", "config", "core.hooksPath"], cwd=ROOT, capture_output=True, text=True)
    assert out.stdout.strip() == ".githooks", "run: git config core.hooksPath .githooks"


def test_guardrail_doc_exists() -> None:
    assert (ROOT / "docs" / "ENGINEERING_GUARDRAILS.md").exists()
