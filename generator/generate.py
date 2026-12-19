#!/usr/bin/env python3
"""Synthetic UPI world generator for the Kirana Insights prototype.

Built BACKWARDS from outcomes (PRD section 9): each dataset plants the events
that the insights it showcases must be able to detect, and records them in a
ground-truth table (planted_events) that the pipeline never sees.

Usage:  python generator/generate.py [A|B|C|all]
Output: data/raw/<ID>/{merchants,transactions,planted_events}.parquet
        data/raw/<ID>/planted_events.csv

Realism rules (agreed): stable payer IDs (a payer never changes handle, no shared
handles), no refunds, no retries, no test transactions. Failures exist only as a
status with a reason. Everything is synthetic; bank names are fictional.
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"

START = np.datetime64("2025-11-15")
END = np.datetime64("2026-12-20")  # last full day of data (a Sunday); as-of is 2026-12-21
N_DAYS = int((END - START) / np.timedelta64(1, "D")) + 1
DATES = START + np.arange(N_DAYS).astype("timedelta64[D]")
EPOCH_DAYS = DATES.astype("datetime64[D]").astype(np.int64)
WEEKDAY = (EPOCH_DAYS + 3) % 7  # Monday = 0
DOM = (DATES - DATES.astype("datetime64[M]").astype("datetime64[D]")).astype(np.int64) + 1
FEST = (DATES >= np.datetime64("2025-12-24")) & (DATES <= np.datetime64("2026-01-01"))
LAST = N_DAYS - 1

BANKS = ["Bharat Union Bank", "Sagar Bank", "Meridian Bank", "Ashoka Bank",
         "Kaveri Bank", "Himalaya Bank", "Indus Valley Bank", "Narmada Co-op Bank"]
BANK_P = np.array([.27, .20, .15, .11, .10, .07, .06, .04])
FAIL_REASONS = ["USER_ERROR", "TIMEOUT", "LIMIT_EXCEEDED", "BANK_SERVER_DOWN"]
BASE_FAIL = 0.015
OUTAGE_BANK = 4  # Kaveri Bank (fictional)
OUTAGE_START = int((np.datetime64("2026-12-18") - START) / np.timedelta64(1, "D"))

LOCALITIES = [
    ("Andheri West", "Mumbai"), ("Borivali", "Mumbai"), ("Karol Bagh", "Delhi"),
    ("Dwarka", "Delhi"), ("Koramangala", "Bengaluru"), ("Indiranagar", "Bengaluru"),
    ("T Nagar", "Chennai"), ("Adyar", "Chennai"), ("Salt Lake", "Kolkata"),
    ("Gariahat", "Kolkata"), ("Banjara Hills", "Hyderabad"), ("Kukatpally", "Hyderabad"),
    ("Kothrud", "Pune"), ("Vastrapur", "Ahmedabad"), ("Malviya Nagar", "Jaipur"),
]
SURNAMES = ["Sharma", "Verma", "Gupta", "Patel", "Iyer", "Nair", "Reddy", "Das", "Khan",
            "Singh", "Joshi", "Mehta", "Banerjee", "Kulkarni", "Shah", "Yadav", "Chopra",
            "Menon", "Pillai", "Bose", "Kapoor", "Rao", "Jain", "Thakur"]
KINDS = ["General Store", "Kirana", "Provision Store", "Mart", "Stores", "Super Shop"]

# size band -> (regulars, occasional txns/day, median ticket Rs)
SIZE = {"small": (36, 10, 70), "medium": (64, 18, 90), "large": (100, 32, 110)}

EVENT_TRIGGER = {
    "dip": ("T2", True), "old_dip": ("T2", False), "best_day": ("T3", True),
    "swing_up": ("T1", True), "swing_down": ("T1", True), "weak_weekday": ("T4", True),
    "rush": ("T5", True), "low_repeat": ("T8", True), "lapse": ("T9", True),
    "pause_decoy": ("T9", False), "new_surge": ("T10", True), "new_drop": ("T10", True),
    "concentration": ("T11", True), "low_ticket": ("T12", True), "micro_rise": ("T13", True),
    "no_stockup": ("T14", True), "growth_up": ("T20", True), "growth_down": ("T20", True),
}

DEFAULT_P = {k: 0.03 for k in EVENT_TRIGGER}
CONFIG = {
    "A": dict(n=400, loc=slice(0, 8), seed=1101, outage=False, fest_sensitive=0.9, p={
        "dip": .12, "old_dip": .05, "rush": .25, "weak_weekday": .08, "best_day": .06,
        "swing_up": .07, "swing_down": .04, "low_ticket": .08, "micro_rise": .05,
        "no_stockup": .08}),
    "B": dict(n=400, loc=slice(7, 15), seed=2202, outage=False, fest_sensitive=0.9, p={
        "lapse": .15, "pause_decoy": .06, "low_repeat": .12, "new_surge": .06,
        "new_drop": .04, "concentration": .06, "dip": .03, "rush": .2}),
    "C": dict(n=1500, loc=slice(0, 15), seed=3303, outage=True, fest_sensitive=0.7, p={
        "growth_up": .10, "growth_down": .06, "dip": .03, "rush": .2, "swing_up": .03}),
}


def hashed_ids(store_idx: int, local: np.ndarray) -> np.ndarray:
    """Stable pseudonymous payer id (int64): same payer always gets the same id."""
    x = (np.uint64(store_idx) << np.uint64(24)) + local.astype(np.uint64) + np.uint64(1)
    x = x * np.uint64(0x9E3779B97F4A7C15)
    x ^= x >> np.uint64(29)
    return (x >> np.uint64(1)).astype(np.int64)


def hourly_profile(rng, rush: bool) -> np.ndarray:
    h = np.arange(24, dtype=float)
    w = np.where((h >= 7) & (h <= 22), 0.25, 0.0)
    g = lambda mu, sd: np.exp(-0.5 * ((h - mu) / sd) ** 2)
    evening_w, evening_sd = (3.8, 1.0) if rush else (0.9, 2.0)
    w = w + 0.8 * g(9, 1.6) + 0.35 * g(13, 2.0) + evening_w * g(18.5, evening_sd)
    w = w * np.where((h >= 7) & (h <= 22), 1.0, 0.0)
    w = w * rng.lognormal(0, 0.1, 24)
    return w / w.sum()


def simulate_store(ds: str, cfg: dict, idx: int, holdout: bool, size: str, locality: int):
    """Return (arrays dict, store attrs, events list) for one store."""
    rng = np.random.default_rng([cfg["seed"], idx, 1 if holdout else 0])
    P = {**DEFAULT_P, **cfg["p"]}
    R0, occ0, med0 = SIZE[size]
    R = max(8, int(R0 * rng.lognormal(0, 0.25)))
    occ = occ0 * rng.lognormal(0, 0.25)
    med = med0 * rng.lognormal(0, 0.15)
    events: list[dict] = []

    def plant(kind, start=None, end=None, **params):
        events.append(dict(event_type=kind, trigger_id=EVENT_TRIGGER[kind][0],
                           should_fire=EVENT_TRIGGER[kind][1],
                           start_date=str(DATES[start]) if start is not None else None,
                           end_date=str(DATES[end]) if end is not None else None,
                           params=json.dumps(params)))

    has = {k: rng.random() < P[k] for k in EVENT_TRIGGER}
    if has["dip"]:
        has["swing_down"] = False
        has["old_dip"] = False
    # ---- calendar factors -------------------------------------------------
    wd_f = np.array([.95, .95, .97, .98, 1.05, 1.1, 1.0]) * rng.lognormal(0, 0.04, 7)
    ms_u = rng.uniform(0.05, 0.18)
    sens = rng.random() < cfg["fest_sensitive"]
    fest_u = float(np.clip(rng.normal(0.24, 0.08), 0.16, 0.6)) if sens else float(
        np.clip(rng.normal(0.04, 0.04), -0.05, 0.12))
    slope = rng.normal(0.0003, 0.0004)
    cal = (wd_f[WEEKDAY] * (1 + ms_u * (DOM <= 7)) * (1 + fest_u * FEST)
           * np.exp(slope * (np.arange(N_DAYS) - N_DAYS / 2))
           * rng.lognormal(0, 0.07, N_DAYS))
    m_reg = np.ones(N_DAYS)
    m_occ = np.ones(N_DAYS)
    m_all = np.ones(N_DAYS)

    # ---- sales-shape events ----------------------------------------------
    if has["dip"]:
        L = int(rng.integers(4, 7))
        mult = rng.uniform(0.4, 0.55)
        kind = rng.choice(["regulars", "walkins", "both"])
        sl = slice(LAST - L + 1, LAST + 1)
        if kind == "regulars":
            m_reg[sl] *= mult * 0.7
            m_occ[sl] *= 0.9
        elif kind == "walkins":
            m_occ[sl] *= mult * 0.3
        else:
            m_all[sl] *= mult
        plant("dip", LAST - L + 1, LAST, days=L, multiplier=round(float(mult), 3), cause=str(kind))
    if has["old_dip"]:
        L = int(rng.integers(4, 7))
        endd = LAST - int(rng.integers(35, 70))
        m_all[endd - L + 1:endd + 1] *= rng.uniform(0.45, 0.6)
        plant("old_dip", endd - L + 1, endd, days=L)
    if has["best_day"]:
        d = LAST - int(rng.integers(0, 3))
        m_all[d] *= rng.uniform(1.7, 2.0)
        plant("best_day", d, d)
    if has["swing_up"]:
        m = rng.uniform(1.22, 1.35)
        m_all[LAST - 6:] *= m
        plant("swing_up", LAST - 6, LAST, multiplier=round(float(m), 3))
    if has["swing_down"]:
        m = rng.uniform(0.72, 0.8)
        m_all[LAST - 6:] *= m
        plant("swing_down", LAST - 6, LAST, multiplier=round(float(m), 3))
    if has["weak_weekday"]:
        w = int(rng.integers(0, 7))
        mask = (WEEKDAY == w) & (np.arange(N_DAYS) >= LAST - 55)
        m_all[mask] *= 0.62
        plant("weak_weekday", LAST - 55, LAST, weekday=w)
    if has["growth_up"]:
        m = rng.uniform(1.20, 1.32)
        m_all[LAST - 27:] *= m
        plant("growth_up", LAST - 27, LAST, multiplier=round(float(m), 3))
    if has["growth_down"]:
        m = rng.uniform(0.76, 0.84)
        m_all[LAST - 27:] *= m
        plant("growth_down", LAST - 27, LAST, multiplier=round(float(m), 3))

    # ---- customer events --------------------------------------------------
    if has["low_repeat"]:
        R = max(6, int(R * 0.3))
        plant("low_repeat", 0, LAST, regulars=R)
    lam = 0.7 + rng.gamma(2.5, 0.8, R)  # visits per week
    active_to = np.full(R, LAST)
    lapsed_n = 0
    if has["lapse"]:
        cand = np.where(lam >= 1.2)[0]
        k = int(min(len(cand), max(10, int(R * rng.uniform(0.15, 0.4)))))
        k = min(k, int(R * 0.55))
        pick = rng.choice(cand, k, replace=False)
        stop = LAST - int(rng.integers(26, 41))
        active_to[pick] = stop
        lapsed_n = k
        plant("lapse", stop + 1, LAST, cohort=int(k), stop_days_before_end=int(LAST - stop))
    if has["pause_decoy"]:
        cand = np.where((lam >= 1.2) & (active_to == LAST))[0]
        k = int(min(len(cand), rng.integers(8, 16)))
        if k:
            pick = rng.choice(cand, k, replace=False)
            stop = LAST - int(rng.integers(10, 16))
            active_to[pick] = np.minimum(active_to[pick], stop)
            plant("pause_decoy", stop + 1, LAST, cohort=int(k))
    surge_extra = 0.0
    if has["new_surge"]:
        surge_extra = 0.6
        plant("new_surge", LAST - 6, LAST, extra_share=surge_extra)
    new_mult = np.ones(N_DAYS)  # share of walk-in payments that come from brand-new payers
    if has["new_drop"]:
        new_mult[LAST - 6:] = 0.1
        plant("new_drop", LAST - 6, LAST)

    # ---- ticket events ----------------------------------------------------
    if has["low_ticket"]:
        med *= 0.5
        plant("low_ticket", 0, LAST, median_inr=round(med, 1))
    micro_start = LAST - 20
    if has["micro_rise"]:
        plant("micro_rise", micro_start, LAST)
    if has["no_stockup"]:
        plant("no_stockup", 0, LAST)

    # ---- regulars ---------------------------------------------------------
    day_idx = np.arange(N_DAYS)
    active = (day_idx[None, :] <= active_to[:, None])
    lam_day = (lam / 7.0)[:, None] * (cal * m_reg * m_all)[None, :] * active
    cnt = rng.poisson(lam_day)
    rr, dd = np.nonzero(cnt)
    k = cnt[rr, dd]
    reg_p = np.repeat(rr, k)
    reg_d = np.repeat(dd, k)
    pay_scale = rng.lognormal(0, 0.35, R)
    reg_t = med * pay_scale[reg_p] * rng.lognormal(0, 0.45, len(reg_p))

    # ---- occasional (walk-in) traffic ------------------------------------
    pool = int(max(50, occ * 28 * 3))  # large pool: walk-ins rarely repeat
    occ_cnt = rng.poisson(occ * cal * m_occ * m_all)
    occ_d = np.repeat(day_idx, occ_cnt)
    occ_local = R + 16 + rng.integers(0, pool, len(occ_d))
    occ_t = med * rng.lognormal(0, 0.7, len(occ_d))
    extra_d = np.empty(0, dtype=np.int64)
    if surge_extra:
        ex = rng.poisson(occ * cal[LAST - 6:] * surge_extra)
        extra_d = np.repeat(np.arange(LAST - 6, N_DAYS), ex)
    ex_local = R + 16 + pool + np.arange(len(extra_d))
    # steady inflow of brand-new walk-in payers (15% of walk-in payments)
    is_new = rng.random(len(occ_d)) < 0.15 * new_mult[occ_d]
    n_new = int(is_new.sum())
    occ_local[is_new] = R + 16 + pool + len(extra_d) + np.arange(n_new)
    ex_t = med * rng.lognormal(0, 0.7, len(extra_d))

    # ---- heavy hitters (concentration) -----------------------------------
    hh_d = np.empty(0, dtype=np.int64)
    hh_local = np.empty(0, dtype=np.int64)
    hh_t = np.empty(0)
    if has["concentration"]:
        H = 8
        other_rev = reg_t.sum() + occ_t.sum()
        weekly_other = other_rev / (N_DAYS / 7.0)
        per_visit = 0.6 * weekly_other / (H * 2.5)
        hc = rng.poisson((2.5 / 7.0) * cal[None, :] * m_all[None, :] * np.ones((H, 1)))
        hr, hd = np.nonzero(hc)
        kk = hc[hr, hd]
        hh_local = R + np.repeat(hr, kk)
        hh_d = np.repeat(hd, kk)
        hh_t = per_visit * rng.lognormal(0, 0.15, len(hh_d))
        plant("concentration", 0, LAST, heavy_hitters=H, target_share=0.375)

    day = np.concatenate([reg_d, occ_d, extra_d, hh_d])
    local = np.concatenate([reg_p, occ_local, ex_local, hh_local])
    amt = np.concatenate([reg_t, occ_t, ex_t, hh_t])
    n = len(day)

    # stock-up payments at month start (absent for no_stockup stores)
    if not has["no_stockup"]:
        ms = (DOM[day] <= 7) & (rng.random(n) < 0.12)
        amt = np.where(ms, amt * rng.uniform(2.5, 5, n), amt)
    # micro-payment ramp
    if has["micro_rise"]:
        ramp = np.clip((day - micro_start) / 20.0, 0, 1)
        sel = (day >= micro_start) & (rng.random(n) < 0.03 + 0.27 * ramp)
        amt = np.where(sel, rng.uniform(5, 19, n), amt)
    amt = np.clip(np.round(amt), 5, 5000).astype(np.int32)

    # hours
    rush = bool(has["rush"])
    prof = hourly_profile(rng, rush)
    hour = rng.choice(24, n, p=prof)
    sec = hour * 3600 + rng.integers(0, 3600, n)
    if rush:
        top2 = float(np.sort(prof)[-2:].sum())
        plant("rush", 0, LAST, top2_share=round(top2, 3), hours=[int(h) for h in np.argsort(prof)[-2:]])

    # payers' banks (fixed per payer => stable identity)
    total_ids = R + 16 + pool + len(extra_d) + n_new
    bank_of = rng.choice(len(BANKS), total_ids, p=BANK_P)
    bank = bank_of[local]

    # failures (status only; no retries)
    p_fail = np.full(n, BASE_FAIL)
    if cfg["outage"]:
        out = (bank == OUTAGE_BANK) & (day >= OUTAGE_START)
        p_fail = np.where(out, 0.40, p_fail)
    failed = rng.random(n) < p_fail
    reason = rng.integers(0, 3, n)
    if cfg["outage"]:
        reason = np.where(failed & (bank == OUTAGE_BANK) & (day >= OUTAGE_START)
                          & (rng.random(n) < 0.9), 3, reason)

    # festival ground truth (one row per store)
    events.append(dict(event_type="festival_uplift", trigger_id="T21",
                       should_fire=bool(fest_u >= 0.15), start_date="2025-12-24",
                       end_date="2026-01-01", params=json.dumps({"uplift": round(fest_u, 3)})))

    arrays = dict(day=day, sec=sec, amt=amt, payer=hashed_ids(idx, local), bank=bank,
                  failed=failed, reason=reason)
    attrs = dict(size_band=size, locality=locality)
    return arrays, attrs, events


def build(ds: str):
    cfg = CONFIG[ds]
    t0 = time.time()
    out = RAW / ds
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(cfg["seed"])
    locs = LOCALITIES[cfg["loc"]]
    n = cfg["n"]
    sizes = rng.choice(["small", "medium", "large"], n, p=[.55, .35, .10])
    loc_of = np.arange(n) % len(locs)
    holdout = rng.random(n) < 0.30
    merchants, events_all = [], []
    writer = None
    schema = None
    txn_base = 0
    batch = []

    def flush():
        nonlocal writer, schema, batch
        if not batch:
            return
        df = pd.concat(batch, ignore_index=True)
        table = pa.Table.from_pandas(df, preserve_index=False)
        if writer is None:
            schema = table.schema
            writer = pq.ParquetWriter(out / "transactions.parquet", schema, compression="zstd")
        writer.write_table(table.cast(schema))
        batch = []

    for i in range(n):
        sid = f"{ds}-{i + 1:04d}"
        arrs, attrs, evs = simulate_store(ds, cfg, i + 1, bool(holdout[i]), str(sizes[i]), int(loc_of[i]))
        m = len(arrs["day"])
        ts = (START + arrs["day"].astype("timedelta64[D]")).astype("datetime64[s]") \
            + arrs["sec"].astype("timedelta64[s]")
        status = np.where(arrs["failed"], "FAILED", "SUCCESS")
        reason = np.where(arrs["failed"], np.array(FAIL_REASONS, dtype=object)[arrs["reason"]], None)
        df = pd.DataFrame({
            "txn_id": np.arange(txn_base, txn_base + m, dtype=np.int64),
            "merchant_id": sid,
            "ts": ts,
            "amount_inr": arrs["amt"],
            "payer_id": arrs["payer"],
            "payer_bank": np.array(BANKS, dtype=object)[arrs["bank"]],
            "status": status,
            "failure_reason": reason,
        })
        df["merchant_id"] = df["merchant_id"].astype("category")
        df["payer_bank"] = df["payer_bank"].astype("category")
        df["status"] = df["status"].astype("category")
        batch.append(df)
        txn_base += m
        loc_name, city = locs[attrs["locality"]]
        merchants.append(dict(
            merchant_id=sid,
            name=f"{SURNAMES[int(rng.integers(len(SURNAMES)))]} {KINDS[int(rng.integers(len(KINDS)))]}",
            locality=loc_name, city=city, peer_group=f"{city}|{loc_name}",
            size_band=attrs["size_band"],
            onboarded_on=str(np.datetime64("2021-01-01") + np.timedelta64(int(rng.integers(0, 1400)), "D")),
            is_holdout=bool(holdout[i])))
        for e in evs:
            events_all.append({"merchant_id": sid, "is_holdout": bool(holdout[i]), **e})
        if len(batch) >= 40:
            flush()
    flush()
    if writer:
        writer.close()
    if cfg["outage"]:
        events_all.append(dict(merchant_id="*", is_holdout=False, event_type="bank_outage",
                               trigger_id="T15", should_fire=True,
                               start_date=str(DATES[OUTAGE_START]), end_date=str(DATES[LAST]),
                               params=json.dumps({"bank": BANKS[OUTAGE_BANK]})))
    pd.DataFrame(merchants).to_parquet(out / "merchants.parquet", index=False)
    ev = pd.DataFrame(events_all)
    ev.to_parquet(out / "planted_events.parquet", index=False)
    ev.to_csv(out / "planted_events.csv", index=False)
    print(f"[{ds}] stores={n} txns={txn_base:,} events={len(ev):,} time={time.time() - t0:.0f}s -> {out}")


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    for d in (["A", "B", "C"] if which == "all" else [which.upper()]):
        build(d)
