"""Guardrail: third-party code in app/vendor is exactly what was reviewed (pinned by hash)."""
from __future__ import annotations

import hashlib
import re

import pytest

from tests.guardrails.repo_files import ROOT

pytestmark = pytest.mark.guardrail

VENDOR = ROOT / "app" / "vendor"
RECORD = re.compile(r"^\|\s*(?P<file>[\w./-]+)\s*\|.*?\|\s*(?P<sha>[0-9a-f]{64})\s*\|", re.MULTILINE)


def recorded_hashes() -> dict[str, str]:
    record = VENDOR / "VENDOR.md"
    assert record.exists(), "app/vendor/VENDOR.md must say where each vendored file came from"
    return {m["file"]: m["sha"] for m in RECORD.finditer(record.read_text())}


def test_every_vendored_script_is_recorded_with_its_hash() -> None:
    recorded = recorded_hashes()
    scripts = sorted(p.name for p in VENDOR.glob("*.js"))
    assert scripts, "expected at least the supabase client in app/vendor"
    assert set(scripts) <= set(recorded), f"vendored but not recorded in VENDOR.md: {set(scripts) - set(recorded)}"


def test_vendored_files_match_their_recorded_hash() -> None:
    for name, expected in recorded_hashes().items():
        actual = hashlib.sha256((VENDOR / name).read_bytes()).hexdigest()
        assert actual == expected, f"app/vendor/{name} changed since it was reviewed"
