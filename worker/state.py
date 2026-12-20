"""The pinned `data_through` date, kept in data/cache/state.json on the Mac.

Every window the pipeline looks at ends on `data_through`. Pinning it means one payment dated tomorrow cannot
shift all the windows: it is stored, held back and counted until the day is really due to advance.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, replace
from datetime import date, timedelta
from pathlib import Path

DEFAULT_DATA_THROUGH = date(2026, 12, 20)
DEFAULT_PATH = Path(__file__).resolve().parent.parent / "data" / "cache" / "state.json"
SHOPS_NEEDED_TO_ADVANCE = 2  # of the 3 live shops


class StateError(ValueError):
    """The state file exists but cannot be trusted. It is never silently replaced by the default."""


@dataclass(frozen=True)
class State:
    data_through: date


def load(path: Path = DEFAULT_PATH) -> State:
    if not path.exists():
        return State(DEFAULT_DATA_THROUGH)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return State(date.fromisoformat(raw["data_through"]))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise StateError(f"{path.name} is unreadable ({type(exc).__name__}); fix or delete it") from exc


def save(new_state: State, path: Path = DEFAULT_PATH) -> None:
    """Write atomically, so a crash never leaves a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"data_through": new_state.data_through.isoformat()}) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def advance_if_due(current: State, shops_active_next_day: int, force: bool = False) -> State:
    """The next day once enough shops have paid on it (or when forced). Returns a new State."""
    if force or shops_active_next_day >= SHOPS_NEEDED_TO_ADVANCE:
        return replace(current, data_through=current.data_through + timedelta(days=1))
    return current
