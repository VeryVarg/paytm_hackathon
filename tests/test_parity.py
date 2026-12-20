"""Parity: the live worker's output for the 3 shops must equal what the 400-shop run produced (Stage 0 baseline).

Two parts: the comparison helper itself, and the real check that 3 shops plus the frozen peer numbers reproduce
every number and every card, which is what makes it safe to delete the other 397 shops later.
"""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import duckdb
import pytest
import run_pipeline

from pipeline import peer_reference
from tests.guardrails.repo_files import ROOT
from worker import parity, scope

RAW_A = ROOT / "data" / "raw" / "A"


def test_identical_payloads_have_no_differences(baseline: dict[str, Any]) -> None:
    assert parity.differences(copy.deepcopy(baseline), baseline) == []


def test_generated_at_is_ignored(baseline: dict[str, Any]) -> None:
    other = copy.deepcopy(baseline)
    other["meta"]["generated_at"] = "2030-01-01T00:00:00Z"

    assert parity.differences(other, baseline) == []


def test_a_changed_number_is_named_with_its_shop_and_section(baseline: dict[str, Any]) -> None:
    other = copy.deepcopy(baseline)
    other["stores"][0]["kpis"]["sales_7d_inr"] += 1

    found = parity.differences(other, baseline)

    assert found == [f"{baseline['stores'][0]['store_id']}: kpis differs"]


def test_a_changed_card_text_is_a_difference(baseline: dict[str, Any]) -> None:
    other = copy.deepcopy(baseline)
    other["stores"][1]["insights"][0]["action_title"] = "Something else"

    assert len(parity.differences(other, baseline)) == 1


def test_a_missing_and_an_extra_shop_are_both_reported(baseline: dict[str, Any]) -> None:
    other = copy.deepcopy(baseline)
    gone = other["stores"].pop()
    other["stores"].append({**copy.deepcopy(baseline["stores"][0]), "store_id": "A-9999"})

    found = parity.differences(other, baseline)

    assert f"{gone['store_id']}: missing from the payload" in found
    assert "A-9999: not in the baseline" in found


def test_a_different_meta_is_reported(baseline: dict[str, Any]) -> None:
    other = copy.deepcopy(baseline)
    other["meta"]["data_through"] = "2026-12-19"

    assert parity.differences(other, baseline) == ["meta.data_through differs"]


@pytest.mark.skipif(not (RAW_A / "transactions.parquet").exists(), reason="data/raw/A is not on this machine")
def test_three_shops_with_frozen_peers_reproduce_the_400_shop_baseline(
    tmp_path: Path, baseline: dict[str, Any]
) -> None:
    ids = ", ".join(f"'{sid}'" for sid in sorted(scope.LIVE_STORES))
    con = duckdb.connect()
    for name in ("merchants", "transactions"):
        source, target = (RAW_A / f"{name}.parquet").as_posix(), (tmp_path / f"{name}.parquet").as_posix()
        con.execute(f"copy (select * from read_parquet('{source}') where merchant_id in ({ids})) "
                    f"to '{target}' (format parquet)")
    con.close()

    result = run_pipeline.run("A", write=False, raw_dir=tmp_path, peer_ref=peer_reference.load())

    assert parity.differences(result["payload"], baseline) == []
