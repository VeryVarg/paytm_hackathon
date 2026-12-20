"""The offline fallback shipped in app/data is the 3 live shops, exactly as the verified baseline has them."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pipeline import export_fallback
from tests.guardrails.repo_files import ROOT


def test_export_writes_the_json_and_the_script_copy(tmp_path: Path, baseline: dict[str, Any]) -> None:
    export_fallback.export(baseline, tmp_path)

    assert json.loads((tmp_path / "dataset-A.json").read_text()) == baseline
    script = (tmp_path / "dataset-A.js").read_text()
    assert script.startswith('window.KIRANA_DATASETS = window.KIRANA_DATASETS || {};\n')
    assert json.loads(script.split('window.KIRANA_DATASETS["A"] = ', 1)[1].rstrip().rstrip(";")) == baseline


def test_export_is_plain_ascii_and_compact(tmp_path: Path, baseline: dict[str, Any]) -> None:
    export_fallback.export(baseline, tmp_path)

    text = (tmp_path / "dataset-A.json").read_text()
    assert text.isascii()
    assert "\n" not in text.strip()


def test_export_leaves_no_temporary_files(tmp_path: Path, baseline: dict[str, Any]) -> None:
    export_fallback.export(baseline, tmp_path)

    assert sorted(p.name for p in tmp_path.iterdir()) == ["dataset-A.js", "dataset-A.json"]


def test_the_shipped_fallback_is_the_three_live_shops(baseline: dict[str, Any]) -> None:
    shipped = json.loads((ROOT / "app" / "data" / "dataset-A.json").read_text())

    assert shipped == baseline
    assert shipped["meta"]["store_count"] == len(shipped["stores"]) == 3


def test_the_shipped_script_copy_matches_the_json() -> None:
    data = ROOT / "app" / "data"
    script = (data / "dataset-A.js").read_text()

    embedded = json.loads(script.split('window.KIRANA_DATASETS["A"] = ', 1)[1].rstrip().rstrip(";"))

    assert embedded == json.loads((data / "dataset-A.json").read_text())
