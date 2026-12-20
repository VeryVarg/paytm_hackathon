"""Frozen peer numbers: captured once from the 400-shop run, then applied to the 3 live shops."""
from __future__ import annotations

import json
import math

import pandas as pd
import pytest

from pipeline import peer_reference as pr

IDS = ["A-0040", "A-0056", "A-0301"]


def make_frames() -> tuple[pd.DataFrame, pd.DataFrame]:
    peers = pd.DataFrame({
        "peer_key": ["Chennai|Adyar|medium", "Chennai|Adyar|medium", "Bengaluru|Koramangala|large"],
        "peer_level": ["nearby", "nearby", "nearby"],
        "peer_size": [50, 50, 50],
        "peer_ok": [True, True, True],
        "city": ["Chennai", "Chennai", "Bengaluru"],
    }, index=IDS)
    st = pd.DataFrame({col: [10.0, 20.0, 30.0] for col in pr.ST_COLUMNS}, index=IDS)
    st["pct_now"] = [80, 35, 60]
    st["peer_ticket"] = [120.0, 120.0, 150.0]
    st["peer_growth_sig"] = [float("nan"), 0.1, 0.2]
    st["sales28"] = [1000.0, 2000.0, 3000.0]
    return peers, st


def test_capture_keeps_only_requested_shops_and_peer_fields() -> None:
    peers, st = make_frames()

    ref = pr.capture(peers, st, ["A-0056"], source={"dataset": "A"})

    assert list(ref["shops"]) == ["A-0056"]
    assert ref["shops"]["A-0056"]["st"]["peer_ticket"] == 120.0
    assert ref["shops"]["A-0056"]["peers"]["peer_size"] == 50
    assert "sales28" not in ref["shops"]["A-0056"]["st"]


def test_saved_file_is_strict_json_and_round_trips(tmp_path) -> None:
    peers, st = make_frames()
    ref = pr.capture(peers, st, IDS, source={"dataset": "A"})
    path = tmp_path / "peer_reference.json"

    pr.save(ref, path)
    json.loads(path.read_text(), parse_constant=lambda c: pytest.fail(f"non-JSON constant {c}"))
    loaded = pr.load(path)

    assert loaded["shops"]["A-0040"]["st"]["pct_now"] == 80
    assert math.isnan(loaded["shops"]["A-0040"]["st"]["peer_growth_sig"])
    assert loaded["version"] == pr.REF_VERSION


def test_apply_restores_frozen_values_even_when_live_data_moved() -> None:
    peers, st = make_frames()
    ref = pr.capture(peers, st, IDS, source={})
    live_peers, live_st = make_frames()
    live_st["pct_now"] = [1, 2, 3]
    live_st["peer_ticket"] = [999.0, 999.0, 999.0]
    live_st["sales28"] = [5.0, 6.0, 7.0]

    new_peers, new_st = pr.apply(live_peers, live_st, ref)

    assert list(new_st["pct_now"]) == [80, 35, 60]
    assert list(new_st["peer_ticket"]) == [120.0, 120.0, 150.0]
    assert list(new_st["sales28"]) == [5.0, 6.0, 7.0], "the shop's own numbers must stay live"
    assert list(new_peers["peer_size"]) == [50, 50, 50]


def test_apply_does_not_mutate_its_inputs_and_ignores_unknown_shops() -> None:
    peers, st = make_frames()
    ref = pr.capture(peers, st, ["A-0040"], source={})
    live_peers, live_st = make_frames()
    live_st.loc["A-0056", "pct_now"] = 7

    _, new_st = pr.apply(live_peers, live_st, ref)

    assert live_st.loc["A-0040", "pct_now"] == 80
    assert new_st.loc["A-0056", "pct_now"] == 7, "a shop that is not in the file keeps its computed value"


def test_capture_rejects_unknown_store() -> None:
    peers, st = make_frames()
    with pytest.raises(KeyError):
        pr.capture(peers, st, ["A-9999"], source={})
