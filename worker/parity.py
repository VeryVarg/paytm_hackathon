"""Compare two dataset payloads (meta + stores) and name every difference.

Used to prove that the live worker, running on 3 shops with frozen peer numbers, reproduces what the 400-shop
run produced for the same shops. `meta.generated_at` is a clock reading, so it never counts.
"""
from __future__ import annotations

import json
from typing import Any

IGNORED_META = frozenset({"generated_at"})
SECTIONS = ("name", "area", "size_band", "kpis", "charts", "peer", "outlook", "insights")


def _same(left: Any, right: Any) -> bool:
    """Equal as JSON, so 3 and 3.0 are told apart exactly as they would be on the wire."""
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def _meta_differences(payload: dict[str, Any], baseline: dict[str, Any]) -> list[str]:
    got, want = payload.get("meta", {}), baseline.get("meta", {})
    keys = sorted((set(got) | set(want)) - IGNORED_META)
    return [f"meta.{key} differs" for key in keys if not _same(got.get(key), want.get(key))]


def _store_differences(got: dict[str, Any], want: dict[str, Any]) -> list[str]:
    sid = want["store_id"]
    return [f"{sid}: {name} differs" for name in SECTIONS if not _same(got.get(name), want.get(name))]


def differences(payload: dict[str, Any], baseline: dict[str, Any]) -> list[str]:
    """Human-readable differences between `payload` and `baseline`. Empty means they match."""
    found = _meta_differences(payload, baseline)
    got = {s["store_id"]: s for s in payload.get("stores", [])}
    want = {s["store_id"]: s for s in baseline.get("stores", [])}
    for sid in sorted(want):
        if sid not in got:
            found.append(f"{sid}: missing from the payload")
        else:
            found.extend(_store_differences(got[sid], want[sid]))
    found.extend(f"{sid}: not in the baseline" for sid in sorted(set(got) - set(want)))
    return found
