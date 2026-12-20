"""Runs the Node tests for app/live.js and the existing UI fuzz inside pytest, so one command covers both."""
from __future__ import annotations

import shutil
import subprocess

import pytest

from tests.guardrails.repo_files import ROOT

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


def run_node(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["node", *args], cwd=ROOT, capture_output=True, text=True, timeout=120)


def test_live_js_unit_tests_pass() -> None:
    result = run_node("--test", "tests/js/live.test.mjs")
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-1000:]


def test_ui_fuzz_still_passes() -> None:
    result = run_node("eval/ui-fuzz.mjs")
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-1000:]
