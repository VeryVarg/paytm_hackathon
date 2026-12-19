#!/usr/bin/env python3
"""Evaluation harness (PRD section 12).

    python eval/run_eval.py            # score everything; holdout is a clean test only if thresholds match the freeze
    python eval/run_eval.py --freeze   # record the current thresholds as frozen (do this after dev tuning)

Sections: 1 metrics exactness vs independent SQL, 2 trigger precision/recall (dev vs holdout),
3 ranker, 4 guardrails on the shipped JSON. Writes data/out/eval_report.json.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
import cards as cards_mod  # noqa: E402
import run_pipeline  # noqa: E402
import triggers  # noqa: E402

FROZEN = ROOT / "eval" / "thresholds.frozen.json"
TARGET, HOLDOUT_GAP = 0.80, 0.10
NO_TRUTH = {"T15": "bank outage, scored separately", "T19": "peer movement, no planted event"}
DATASETS = ("A", "B", "C")
DEVANAGARI = re.compile(r"[\u0900-\u097F]")
LONG_ID = re.compile(r"\d{12,}")


def th_hash() -> str:
    return hashlib.sha256(json.dumps(triggers.TH, sort_keys=True).encode()).hexdigest()[:12]


def exactness(ds: str, res: dict) -> dict:
    """Recompute the headline KPIs straight from raw parquet and compare with what the app shows."""
    con = duckdb.connect()
    raw = ROOT / "data" / "raw" / ds / "transactions.parquet"
    end = "DATE '2026-12-20'"
    rows = con.execute(f"""
        select merchant_id,
          sum(case when ts::date > {end} - 7 then amount_inr end)::bigint s7,
          sum(case when ts::date <= {end} - 7 and ts::date > {end} - 14 then amount_inr end)::bigint p7,
          count(case when ts::date > {end} - 7 then 1 end) n7,
          count(distinct case when ts::date > {end} - 7 then payer_id end) u7
        from read_parquet('{raw}') where status = 'SUCCESS' group by 1""").df().set_index("merchant_id")
    bad, checked = [], 0
    for s in res["payload"]["stores"]:
        k, t = s["kpis"], rows.loc[s["store_id"]]
        for key, truth in (("sales_7d_inr", t.s7), ("sales_prev_7d_inr", t.p7), ("txn_7d", t.n7),
                           ("unique_customers_7d", t.u7)):
            checked += 1
            if abs(k[key] - int(truth)) > 0:
                bad.append((s["store_id"], key, k[key], int(truth)))
    return dict(checked=checked, mismatches=len(bad), examples=bad[:5])


def prf(fired: list, planted: pd.DataFrame, ids: set[str], tid: str) -> dict:
    truth = set(planted[(planted.trigger_id == tid) & planted.should_fire].merchant_id) & ids
    got = {f.store_id for f in fired if f.trigger_id == tid} & ids
    tp = len(truth & got)
    return dict(planted=len(truth), fired=len(got), tp=tp,
                precision=round(tp / len(got), 2) if got else None,
                recall=round(tp / len(truth), 2) if truth else None)


def pooled(parts: list[dict]) -> dict:
    p, f, tp = (sum(x[k] for x in parts) for k in ("planted", "fired", "tp"))
    return dict(planted=p, fired=f, tp=tp, precision=round(tp / f, 2) if f else None,
                recall=round(tp / p, 2) if p else None)


def trigger_scores(runs: dict) -> dict:
    out: dict = {"dev": {}, "holdout": {}}
    tids = sorted(set(cards_mod.ACTIONABILITY) - set(NO_TRUTH))
    for split, flag in (("dev", False), ("holdout", True)):
        for tid in tids:
            parts = []
            for ds, r in runs.items():
                m = r["ctx"].m
                ids = set(m.index[m["is_holdout"] == flag])
                planted = pd.read_parquet(ROOT / "data" / "raw" / ds / "planted_events.parquet")
                parts.append(prf(r["fired"], planted, ids, tid))
            out[split][tid] = pooled(parts)
    return out


def family_scores(runs: dict) -> dict:
    """Sales-change family: a planted dip or weekly swing should produce a T1 or T2 card (either is a correct card)."""
    out = {}
    for split, flag in (("dev", False), ("holdout", True)):
        parts = []
        for ds, r in runs.items():
            m = r["ctx"].m
            ids = set(m.index[m["is_holdout"] == flag])
            planted = pd.read_parquet(ROOT / "data" / "raw" / ds / "planted_events.parquet")
            truth = set(planted[planted.should_fire & planted.event_type.isin(["dip", "swing_up", "swing_down"])]
                        .merchant_id) & ids
            got = {f.store_id for f in r["fired"] if f.trigger_id in ("T1", "T2")} & ids
            parts.append(dict(planted=len(truth), fired=len(got), tp=len(truth & got)))
        out[split] = pooled(parts)
    return out


def ranker(runs: dict) -> dict:
    """Of the detected planted events, how often does the card appear among the store's top 3?"""
    hit = tot = 0
    by_t: dict[str, list[int]] = {}
    for ds, r in runs.items():
        planted = pd.read_parquet(ROOT / "data" / "raw" / ds / "planted_events.parquet")
        planted = planted[planted.should_fire & planted.trigger_id.isin(cards_mod.SHOWN_TRIGGERS - {"T21", "T5"})]
        fired_ids = {(f.store_id, f.trigger_id) for f in r["fired"]}
        for e in planted.itertuples():
            if (e.merchant_id, e.trigger_id) not in fired_ids:
                continue  # a recall miss, already counted in section 2
            shown = {c["trigger_id"] for c in r["cards"].get(e.merchant_id, [])}
            tot += 1
            hit += e.trigger_id in shown
            by_t.setdefault(e.trigger_id, [0, 0])
            by_t[e.trigger_id][0] += e.trigger_id in shown
            by_t[e.trigger_id][1] += 1
    return dict(detected_events=tot, shown_in_top3=hit, rate=round(hit / tot, 2) if tot else None,
                by_trigger={t: f"{a}/{b}" for t, (a, b) in sorted(by_t.items())})


def guardrails(runs: dict) -> dict:
    fails: list[str] = []
    n_cards = 0
    for ds, r in runs.items():
        for s in r["payload"]["stores"]:
            if s["peer"]["group_size"] < 30:
                fails.append(f"{s['store_id']} peer group {s['peer']['group_size']} < 30")
            if len(s["insights"]) > cards_mod.MAX_CARDS:
                fails.append(f"{s['store_id']} has {len(s['insights'])} cards")
            fams = [c["family"] for c in s["insights"]]
            if len(set(fams)) != len(fams):
                fails.append(f"{s['store_id']} repeats a family")
            for c in s["insights"]:
                n_cards += 1
                text = json.dumps({k: v for k, v in c.items() if isinstance(v, str)}, ensure_ascii=False)
                if LONG_ID.search(text):
                    fails.append(f"{c['insight_id']} contains a long id-like number")
                for k in cards_mod.ENGLISH_FIELDS:
                    v = c.get(k) or ""
                    if cards_mod.HINGLISH.search(v) or DEVANAGARI.search(v):
                        fails.append(f"{c['insight_id']} {k} has Hinglish or Devanagari")
                if DEVANAGARI.search(c.get("samjhiye") or ""):
                    fails.append(f"{c['insight_id']} samjhiye has Devanagari")
        fails += [f"[{ds}] dropped by guardrail: {d}" for d in r["log"]["dropped"][:5]]
    return dict(cards_checked=n_cards, failures=len(fails), examples=fails[:10])


def main() -> int:
    if "--freeze" in sys.argv:
        FROZEN.write_text(json.dumps(dict(hash=th_hash(), thresholds=triggers.TH), indent=2, default=str))
        print("Thresholds frozen:", th_hash())
        return 0
    frozen = json.loads(FROZEN.read_text())["hash"] if FROZEN.exists() else None
    runs = {ds: run_pipeline.run(ds, write=False) for ds in DATASETS}
    report: dict = dict(thresholds_hash=th_hash(), frozen_hash=frozen)

    report["exactness"] = {ds: exactness(ds, r) for ds, r in runs.items()}
    scores = trigger_scores(runs)
    report["triggers"] = scores
    report["family_sales_change"] = family_scores(runs)
    report["ranker"] = ranker(runs)
    report["guardrails"] = guardrails(runs)

    print(f"thresholds {th_hash()}  frozen {frozen or 'NOT FROZEN'}")
    print("\n1. Metrics exactness (app KPIs vs independent SQL)")
    for ds, e in report["exactness"].items():
        print(f"   {ds}: {e['checked']} values, {e['mismatches']} mismatches {e['examples']}")
    print("\n2. Trigger precision / recall   (target >= 0.80 on dev; holdout within 0.10 of dev)")
    print("   trig  dev P/R        holdout P/R     verdict")
    for tid, dv in scores["dev"].items():
        hv = scores["holdout"][tid]
        ok_dev = all(v is not None and v >= TARGET for v in (dv["precision"], dv["recall"]))
        gap = max(abs((dv[k] or 0) - (hv[k] or 0)) for k in ("precision", "recall"))
        verdict = "PASS" if ok_dev and gap <= HOLDOUT_GAP else ("dev ok, holdout gap" if ok_dev else "below target")
        pr_dev, pr_hold = f"{dv['precision']}/{dv['recall']}", f"{hv['precision']}/{hv['recall']}"
        print(f"   {tid:<5} {pr_dev:<14} {pr_hold:<15} {verdict}   (planted {dv['planted']}+{hv['planted']})")
        dv["verdict"] = verdict
    fam = report["family_sales_change"]
    print(f"   T1|T2 sales-change family (dip or weekly swing -> either card): dev {fam['dev']['precision']}/"
          f"{fam['dev']['recall']}  holdout {fam['holdout']['precision']}/{fam['holdout']['recall']}")
    for tid, why in NO_TRUTH.items():
        print(f"   {tid:<5} not scored: {why}")
    rk = report["ranker"]
    print(f"\n3. Ranker: {rk['shown_in_top3']}/{rk['detected_events']} detected planted events reach the top 3 "
          f"({rk['rate']})  {rk['by_trigger']}")
    g = report["guardrails"]
    print(f"\n4. Guardrails: {g['cards_checked']} exported cards, {g['failures']} failures {g['examples']}")
    (ROOT / "data" / "out").mkdir(exist_ok=True)
    (ROOT / "data" / "out" / "eval_report.json").write_text(json.dumps(report, indent=2, default=str))
    if frozen != th_hash():
        print("\nNOTE: thresholds differ from the freeze, so the holdout column is NOT a clean test.")
    return 1 if g["failures"] or any(e["mismatches"] for e in report["exactness"].values()) else 0


if __name__ == "__main__":
    sys.exit(main())
