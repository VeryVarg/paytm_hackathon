"""The pipeline takes `data_through` and frozen peer numbers as inputs instead of module constants.

The pipeline stays the single copy of the business logic; the live worker only changes its inputs.
Small synthetic parquet files keep these tests independent of the gitignored data/raw folder.
"""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
import triggers
from features import DATA_THROUGH, load_features

from pipeline import peer_reference
from tests.helpers import SHOPS, write_raw


def test_default_data_through_is_unchanged(tmp_path: Path) -> None:
    feats = load_features(write_raw(tmp_path / "raw"))

    assert feats.data_through == DATA_THROUGH
    assert feats.as_of == DATA_THROUGH + timedelta(days=1)
    assert feats.daily["d"].max().date() == DATA_THROUGH


def test_earlier_data_through_moves_every_window(tmp_path: Path) -> None:
    earlier = DATA_THROUGH - timedelta(days=3)

    feats = load_features(write_raw(tmp_path / "raw"), data_through=earlier)

    assert feats.data_through == earlier
    assert feats.as_of == earlier + timedelta(days=1)
    assert feats.daily["d"].max().date() == earlier


def test_payments_after_data_through_are_excluded(tmp_path: Path) -> None:
    held = DATA_THROUGH + timedelta(days=1)
    plain = load_features(write_raw(tmp_path / "a"))
    with_held = load_features(write_raw(tmp_path / "b", extra_day=held))

    same = plain.daily.sort_values(["merchant_id", "d"]).reset_index(drop=True)
    other = with_held.daily.sort_values(["merchant_id", "d"]).reset_index(drop=True)
    assert same["sales"].tolist() == other["sales"].tolist()


def test_three_shops_have_no_peer_group_without_the_frozen_reference(tmp_path: Path) -> None:
    feats = load_features(write_raw(tmp_path / "raw"))

    ctx, _ = triggers.evaluate(feats)

    assert not ctx.peers["peer_ok"].any()


def test_frozen_reference_restores_peer_side_numbers(tmp_path: Path) -> None:
    feats = load_features(write_raw(tmp_path / "raw"))
    ref = peer_reference.load()

    ctx, _ = triggers.evaluate(feats, peer_ref=ref)

    for shop in SHOPS:
        frozen = ref["shops"][shop]
        assert ctx.peers.at[shop, "peer_size"] == frozen["peers"]["peer_size"]
        assert bool(ctx.peers.at[shop, "peer_ok"]) is frozen["peers"]["peer_ok"]
        assert ctx.st.at[shop, "peer_ticket"] == pytest.approx(frozen["st"]["peer_ticket"])
        assert ctx.st.at[shop, "pct_now"] == frozen["st"]["pct_now"]


def test_frozen_reference_leaves_the_shops_own_numbers_alone(tmp_path: Path) -> None:
    feats = load_features(write_raw(tmp_path / "raw"))

    plain, _ = triggers.evaluate(feats)
    frozen, _ = triggers.evaluate(feats, peer_ref=peer_reference.load())

    assert frozen.st["sales28"].tolist() == plain.st["sales28"].tolist()
    assert frozen.st["ticket28"].tolist() == plain.st["ticket28"].tolist()
