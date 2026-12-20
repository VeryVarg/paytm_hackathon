"""Frozen peer numbers.

Peer percentiles, the peer badge and the T12 ticket comparison need the other shops of each peer
group. Only 3 shops stay live, so those group-level numbers are captured once from the 400-shop run
(`pipeline/capture_baseline.py`) and applied on top of the freshly computed values. A shop's own numbers
(sales, ticket, hours) keep moving; only the peer side is constant.
"""
from __future__ import annotations

import json
import math
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pandas as pd

REF_VERSION = 1
DEFAULT_PATH = Path(__file__).resolve().parent / "peer_reference.json"
PEER_COLUMNS = ("peer_key", "peer_level", "peer_size", "peer_ok", "city")
ST_COLUMNS = (
    "pct_now", "pct_prev", "peer_growth", "peer_growth_sig", "peer_ticket", "peer_ticket_sig",
    "peer_repeat_med", "peer_repeat_p25", "peer_top10_med",
)


def _plain(value: Any) -> Any:
    """A JSON-safe Python value: numpy scalars unwrapped, NaN written as null."""
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and math.isnan(value):
        return None
    return value


def _restore(value: Any) -> Any:
    return float("nan") if value is None else value


def _row(frame: pd.DataFrame, store_id: str, columns: Iterable[str]) -> dict[str, Any]:
    return {col: _plain(frame.at[store_id, col]) for col in columns}


def capture(
    peers: pd.DataFrame, st: pd.DataFrame, store_ids: Iterable[str], source: dict[str, Any]
) -> dict[str, Any]:
    """Read the peer-side values of `store_ids`. Raises KeyError for a store that is not in the frames."""
    shops = {
        sid: {"peers": _row(peers, sid, PEER_COLUMNS), "st": _row(st, sid, ST_COLUMNS)}
        for sid in store_ids
    }
    return {"version": REF_VERSION, "source": source, "shops": shops}


def save(ref: dict[str, Any], path: Path = DEFAULT_PATH) -> None:
    path.write_text(json.dumps(ref, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")


def load(path: Path = DEFAULT_PATH) -> dict[str, Any]:
    ref = json.loads(path.read_text(encoding="utf-8"))
    if ref.get("version") != REF_VERSION:
        raise ValueError(f"unsupported peer reference version {ref.get('version')!r}")
    for shop in ref["shops"].values():
        shop["st"] = {col: _restore(val) for col, val in shop["st"].items()}
    return ref


def _override(frame: pd.DataFrame, ref: dict[str, Any], section: str, columns: Iterable[str]) -> pd.DataFrame:
    out = frame.copy()
    for sid, shop in ref["shops"].items():
        if sid not in out.index:
            continue
        for col in columns:
            out.at[sid, col] = shop[section][col]
    return out


def apply(peers: pd.DataFrame, st: pd.DataFrame, ref: dict[str, Any]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return copies of `peers` and `st` with the frozen values written over the listed shops."""
    return _override(peers, ref, "peers", PEER_COLUMNS), _override(st, ref, "st", ST_COLUMNS)
