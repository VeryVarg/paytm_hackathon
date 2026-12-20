"""The pinned `data_through` date: one stray payment dated tomorrow must not shift every window."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from worker import state

DEFAULT_DAY = date(2026, 12, 20)


def test_missing_file_gives_the_default_day(tmp_path: Path) -> None:
    assert state.load(tmp_path / "state.json").data_through == DEFAULT_DAY


def test_saved_day_is_read_back(tmp_path: Path) -> None:
    path = tmp_path / "state.json"

    state.save(state.State(date(2026, 12, 22)), path)

    assert state.load(path).data_through == date(2026, 12, 22)


def test_corrupt_file_is_an_error_not_a_silent_reset(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    path.write_text("{not json", encoding="utf-8")

    with pytest.raises(state.StateError):
        state.load(path)


def test_file_without_a_valid_day_is_an_error(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    path.write_text(json.dumps({"data_through": "tomorrow"}), encoding="utf-8")

    with pytest.raises(state.StateError):
        state.load(path)


def test_save_leaves_no_temporary_file_behind(tmp_path: Path) -> None:
    state.save(state.State(DEFAULT_DAY), tmp_path / "state.json")

    assert [p.name for p in tmp_path.iterdir()] == ["state.json"]


def test_day_advances_when_two_of_three_shops_have_paid_on_the_next_day() -> None:
    assert state.advance_if_due(state.State(DEFAULT_DAY), shops_active_next_day=2).data_through == date(2026, 12, 21)


def test_day_stays_when_only_one_shop_has_paid_on_the_next_day() -> None:
    assert state.advance_if_due(state.State(DEFAULT_DAY), shops_active_next_day=1).data_through == DEFAULT_DAY


def test_forced_advance_moves_one_day_whatever_the_counts() -> None:
    assert state.advance_if_due(state.State(DEFAULT_DAY), 0, force=True).data_through == date(2026, 12, 21)


def test_state_is_immutable() -> None:
    original = state.State(DEFAULT_DAY)

    state.advance_if_due(original, 3)

    assert original.data_through == DEFAULT_DAY
