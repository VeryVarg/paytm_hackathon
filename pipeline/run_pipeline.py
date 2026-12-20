#!/usr/bin/env python3
"""Run the whole V1 pipeline for one dataset and write the app's data files.

    python pipeline/run_pipeline.py [A]      (the app shows dataset A only; B and C can still be run by name for the eval)

raw parquet -> SQL features -> triggers -> ranked cards -> guardrails -> JSON for the app
Outputs: app/data/dataset-<ID>.json, app/data/dataset-<ID>.js, data/out/<ID>_report.json
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cards as cards_mod  # noqa: E402
import triggers  # noqa: E402
from features import DATA_THROUGH, load_features  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RAW, OUT, APP_DATA = ROOT / "data" / "raw", ROOT / "data" / "out", ROOT / "app" / "data"
NAMES = {"A": "Dataset A · Sales & timing", "B": "Dataset B · Customers", "C": "Dataset C · Peers & calendar"}
# (label, trigger ids that should be among the store's cards, required tone or None)
FEATURED = {
    "A": [("Rush hours", ("T5",), None), ("Festival prep", ("T21",), None), ("Low average payment", ("T12",), None)],
    "B": [("Lapsed regulars", ("T9",), None), ("New customers", ("T10",), "positive"), ("Festival prep", ("T21",), None)],
    "C": [("Lapsed regulars", ("T9",), None), ("Festival prep", ("T21",), None), ("Rush hours", ("T5",), None)],
}
MAX_STORES = 30
EXPORT_ALL = frozenset({"A"})   # the app dataset exports every store; B and C (eval only) stay small
OUTLOOK_LABEL = "Based on your last 6 weeks and last year's festival week"


def pick_featured(ds: str, cards: dict, fired: list) -> list[tuple[str, str]]:
    """Choose one demo store per story: prefer the story's card first and three cards in total."""
    strength = {(f.store_id, f.trigger_id): cards_mod.score(f) for f in fired}
    chosen: list[tuple[str, str]] = []
    for label, tids, tone in FEATURED[ds]:
        best = None
        for sid, cs in cards.items():
            if sid in {c[0] for c in chosen}:
                continue
            for rank, c in enumerate(cs):
                if c["trigger_id"] in tids and (tone is None or c["tone"] == tone):
                    key = (rank == 0, len(cs), strength[(sid, c["trigger_id"])])
                    if best is None or key > best[0]:
                        best = (key, sid)
        if best:
            chosen.append((best[1], label))
    return chosen


def pick_stores(ctx, cards: dict, featured: list[tuple[str, str]], export_all: bool = False) -> list[str]:
    """Featured stores, then one store per trigger not yet covered, then fill; plus two quiet stores.
    With export_all: featured first, then every other store (most cards first, then by id)."""
    ids = [c[0] for c in featured]
    if export_all:
        return ids + [s for s in sorted(cards, key=lambda s: (-len(cards[s]), s)) if s not in ids]
    covered = {c["trigger_id"] for sid in ids for c in cards[sid]}
    for sid in sorted(cards):
        if len(ids) >= MAX_STORES - 2:
            break
        new = {c["trigger_id"] for c in cards[sid]} - covered
        if sid not in ids and new:
            ids.append(sid)
            covered |= new
    for sid in sorted(cards, key=lambda s: -len(cards[s])):
        if len(ids) >= MAX_STORES - 2:
            break
        if sid not in ids and cards[sid]:
            ids.append(sid)
    quiet = [s for s in sorted(cards) if not cards[s] and s not in ids][:2]
    return ids + quiet


def store_json(ctx, sid: str, cs: list[dict]) -> dict:
    i = int(np.where(ctx.ids == sid)[0][0])
    st, m = ctx.st.loc[sid], ctx.m.loc[sid]
    w0, w1 = float(ctx.W[i, 0]), float(ctx.W[i, 1])
    pl = ctx.peers.loc[sid]
    delta = int(st["pct_now"] - st["pct_prev"])
    has_rush = any(c["trigger_id"] == "T5" for c in cs)
    daily = []
    for j in range(-28, 0):
        b = ctx.B[i, j]
        daily.append(dict(date=ctx.dates[j].strftime("%Y-%m-%d"), sales_inr=int(round(ctx.S[i, j])),
                          baseline_inr=None if b != b else int(round(b))))
    return dict(
        store_id=sid, name=str(m["name"]), area=f"{m['locality']}, {m['city']}", size_band=str(m["size_band"]),
        kpis=dict(sales_7d_inr=int(w0), sales_prev_7d_inr=int(w1),
                  change_pct=round((w0 / w1 - 1) * 100, 1) if w1 > 0 else 0.0, txn_7d=int(ctx.WN[i, 0]),
                  avg_ticket_inr=int(round(w0 / max(ctx.WN[i, 0], 1))), unique_customers_7d=int(ctx.WU[i, 0]),
                  repeat_rate_pct=round(float(st["repeat28"]) * 100, 1)),
        charts=dict(hourly_share_pct=[round(float(x), 1) for x in ctx.hourly_share[i]],
                    rush_hours=ctx.rush.get(sid, []) if has_rush else [], daily_28d=daily),
        peer=dict(percentile=int(st["pct_now"]), group_size=int(pl["peer_size"]),
                  tier_label=triggers.tier_label(st["pct_now"], pl["peer_level"], pl["city"]),
                  movement="up" if delta >= 5 else "down" if delta <= -5 else "same"),
        outlook=dict(low_inr=int(ctx.outlook.at[sid, "low"]), mid_inr=int(ctx.outlook.at[sid, "mid"]),
                     high_inr=int(ctx.outlook.at[sid, "high"]), label=OUTLOOK_LABEL),
        insights=cs)


def run(ds: str, write: bool = True, rewrite=None, *, raw_dir: Path | None = None,
        data_through=DATA_THROUGH, peer_ref: dict | None = None) -> dict:
    """`rewrite` is the optional LLM text hook (see cards.build_cards); None keeps the template text.
    `raw_dir`, `data_through` and `peer_ref` let the live worker run on its own copy of the payments."""
    t0 = time.time()
    feats = load_features(raw_dir or RAW / ds, data_through)
    ctx, fired = triggers.evaluate(feats, peer_ref)
    cards, log = cards_mod.build_cards(fired, rewrite=rewrite)
    for sid in ctx.ids:
        cards.setdefault(str(sid), [])
    featured = pick_featured(ds, cards, fired)
    ids = pick_stores(ctx, cards, featured, export_all=ds in EXPORT_ALL)
    payload = dict(
        schema_version=1,
        meta=dict(dataset_id=ds, dataset_name=NAMES[ds], as_of=feats.as_of.isoformat(),
                  data_through=feats.data_through.isoformat(), currency="INR", synthetic=True,
                  generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                  store_count=int(len(ctx.ids)),
                  featured=[dict(store_id=s, label=lab) for s, lab in featured]),
        stores=[store_json(ctx, sid, cards[sid]) for sid in ids])
    report = dict(dataset=ds, seconds=round(time.time() - t0, 1), stores=int(len(ctx.ids)),
                  fired=dict(sorted(Counter(f.trigger_id for f in fired).items())),
                  shown=dict(sorted(log["shown"].items())), guardrail_drops=log["dropped"][:50],
                  guardrail_drop_count=len(log["dropped"]), exported_stores=len(ids),
                  stores_with_no_cards=sum(1 for c in cards.values() if not c),
                  featured=[dict(store_id=s, label=lab) for s, lab in featured])
    if write:
        APP_DATA.mkdir(parents=True, exist_ok=True)
        OUT.mkdir(parents=True, exist_ok=True)
        text = json.dumps(payload, ensure_ascii=True, separators=(",", ":"))
        (APP_DATA / f"dataset-{ds}.json").write_text(text)
        (APP_DATA / f"dataset-{ds}.js").write_text(
            f'window.KIRANA_DATASETS = window.KIRANA_DATASETS || {{}};\nwindow.KIRANA_DATASETS["{ds}"] = {text};\n')
        (OUT / f"{ds}_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str))
    return dict(ctx=ctx, fired=fired, cards=cards, log=log, payload=payload, report=report)


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    for d in (["A"] if which == "all" else [which.upper()]):
        r = run(d)["report"]
        print(f"[{d}] {r['seconds']}s stores={r['stores']} exported={r['exported_stores']} "
              f"guardrail_drops={r['guardrail_drop_count']} shown={r['shown']}")
        print("     featured:", r["featured"])
