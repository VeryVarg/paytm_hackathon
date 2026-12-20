#!/usr/bin/env python3
"""Stage 0: freeze what the 400-shop run says about the 3 featured shops.

    ./.venv/bin/python pipeline/capture_baseline.py

Writes (both committed):
  tests/fixtures/baseline_dataset_A_3shops.json   the 3 shops' exact dataset entries, the parity target
  pipeline/peer_reference.json                    their frozen peer-side numbers

Run it BEFORE any shop is deleted from Supabase. Afterwards the peer numbers cannot be recomputed.
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import peer_reference  # noqa: E402
import run_pipeline  # noqa: E402

LOG = logging.getLogger("capture_baseline")
ROOT = Path(__file__).resolve().parent.parent
BASELINE_PATH = ROOT / "tests" / "fixtures" / "baseline_dataset_A_3shops.json"
DATASET = "A"


def featured_ids(payload: dict[str, Any]) -> list[str]:
    return [item["store_id"] for item in payload["meta"]["featured"]]


def baseline_payload(payload: dict[str, Any], ids: list[str]) -> dict[str, Any]:
    """The dataset payload cut down to `ids`, keeping the meta block (featured labels, dates)."""
    wanted = set(ids)
    stores = [s for s in payload["stores"] if s["store_id"] in wanted]
    meta = {**payload["meta"], "store_count": len(stores)}
    return {**payload, "meta": meta, "stores": stores}


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    result = run_pipeline.run(DATASET, write=False)
    payload, ctx = result["payload"], result["ctx"]
    ids = featured_ids(payload)
    LOG.info("featured shops: %s", ids)

    baseline = baseline_payload(payload, ids)
    BASELINE_PATH.parent.mkdir(parents=True, exist_ok=True)
    BASELINE_PATH.write_text(json.dumps(baseline, indent=1, sort_keys=True), encoding="utf-8")

    source = {
        "dataset": DATASET,
        "stores_in_run": int(len(ctx.ids)),
        "data_through": payload["meta"]["data_through"],
    }
    peer_reference.save(peer_reference.capture(ctx.peers, ctx.st, ids, source))
    LOG.info("wrote %s and %s", BASELINE_PATH.relative_to(ROOT),
             peer_reference.DEFAULT_PATH.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
