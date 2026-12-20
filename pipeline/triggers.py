"""Trigger rules: P0 (T1, T2, T3, T5, T8, T9, T19, T20, T21) plus P1 (T4, T10-T15).

Pure functions over the SQL feature frames. No randomness, no network, no LLM.
Thresholds live in TH and are tuned on dev stores only, then frozen for holdout.
"""
from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace

import numpy as np
import pandas as pd

import peer_reference
from features import Features

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
FAMILY = {"T1": "revenue", "T2": "revenue", "T3": "revenue", "T4": "revenue", "T5": "timing",
          "T8": "customers", "T9": "customers", "T10": "customers", "T11": "customers",
          "T12": "ticket", "T13": "ticket", "T14": "ticket", "T15": "bank",
          "T19": "peers", "T20": "peers", "T21": "calendar"}
TH = dict(
    t1_pct=0.15, t1_inr=2000, t1_sigma=2.0,
    t2_run=3, t2_max=6, t2_mean=0.72, t2_z=-2.5, t2_pre=0.85,
    t3_ratio=1.5, t3_second=1.15, t3_recent=3,
    t4_ratio=0.68,
    t5_share=0.30, t5_stable=0.27,
    t8_ratio=0.75, t8_unique=50,
    t9_n=8, t9_share=0.03, t9_n_share=5,
    t10_diff=0.10, t10_uniq=40,
    t11_share=0.35, t11_gap=0.10,
    t12_gap=-0.30,
    t13_rise=0.05, t13_floor=0.08,
    t14_peer=0.08, t14_ratio=0.6,
    t15_ratio=3.0, t15_fail=5, t15_recent=10,
    t19_delta=15, t20_gap=0.12, t21_uplift=0.15, t21_days=14, min_weekly_txn=20,
)
FESTIVAL = dict(name="Christmas and New Year week", start=pd.Timestamp("2026-12-24"),
                end=pd.Timestamp("2027-01-01"), days=9)


@dataclass(frozen=True)
class Fired:
    store_id: str
    trigger_id: str
    strength: float            # 0..1 confidence in the signal
    stake_inr: float           # monthly Rs at stake, used only for ranking
    impact_inr: float | None   # shown to the owner when defensible
    tone: str                  # positive | neutral | attention
    slots: dict


def _mad_sigma(a: np.ndarray) -> float:
    a = a[~np.isnan(a)]
    if len(a) < 5:
        return float("nan")
    return float(1.4826 * np.median(np.abs(a - np.median(a))))


def hour_label(hours: list[int]) -> str:
    hs = sorted(hours)

    def h12(h: int) -> tuple[int, str]:
        h %= 24
        return (h % 12 or 12), ("am" if h < 12 else "pm")

    if hs[1] - hs[0] == 1:
        a, ap = h12(hs[0])
        b, bp = h12(hs[1] + 1)
        return f"{a}–{b} {bp}" if ap == bp else f"{a} {ap}–{b} {bp}"
    a, ap = h12(hs[0])
    b, bp = h12(hs[1])
    return f"{a} {ap} and {b} {bp}"


def assign_peers(m: pd.DataFrame, min_size: int = 30) -> pd.DataFrame:
    """Peer group = locality x size band; widen to city x size, then size band alone, if under 30."""
    k1 = m["city"] + "|" + m["locality"] + "|" + m["size_band"]
    k2 = m["city"] + "|" + m["size_band"]
    k3 = m["size_band"]
    c1, c2, c3 = k1.map(k1.value_counts()), k2.map(k2.value_counts()), k3.map(k3.value_counts())
    use1, use2 = c1 >= min_size, c2 >= min_size
    out = pd.DataFrame(index=m.index)
    out["peer_key"] = np.where(use1, k1, np.where(use2, k2, k3))
    out["peer_level"] = np.where(use1, "nearby", np.where(use2, "city", "all"))
    out["peer_size"] = np.where(use1, c1, np.where(use2, c2, c3)).astype(int)
    out["peer_ok"] = out["peer_size"] >= min_size
    out["city"] = m["city"]
    return out


def percentile(values: pd.Series, key: pd.Series) -> pd.Series:
    """Share of peers this store out-earns (0..100)."""
    r = values.groupby(key).rank(method="average")
    n = values.groupby(key).transform("count")
    return ((r - 1) / (n - 1).clip(lower=1) * 100).round().clip(0, 100).astype(int)


def band(p: float) -> str:
    return "Top 10%" if p >= 90 else "Top 25%" if p >= 75 else "Top 50%" if p >= 50 else "Bottom 50%"


def tier_label(p: float, level: str, city: str) -> str:
    where = {"nearby": "nearby", "city": f"in {city}", "all": "among peers"}[level]
    label = f"{band(p)} {where}"
    return label if len(label) <= 24 else band(p)


def prepare(f: Features, peer_ref: dict | None = None) -> SimpleNamespace:
    m = f.merchants.set_index("merchant_id").sort_index()
    ids = m.index.to_numpy()
    d = f.daily.assign(d=pd.to_datetime(f.daily["d"]))

    def piv(frame: pd.DataFrame, col: str) -> pd.DataFrame:
        return frame.pivot(index="merchant_id", columns="d", values=col).reindex(ids)

    s_df = piv(d, "sales")
    dates = s_df.columns
    cd = f.class_daily.assign(d=pd.to_datetime(f.class_daily["d"]))
    wk = lambda col: (f.weekly.pivot(index="merchant_id", columns="k", values=col)
                      .reindex(ids).reindex(columns=range(9)).fillna(0.0))
    ctx = SimpleNamespace(
        m=m, ids=ids, dates=dates, S=s_df.to_numpy(float), B=piv(d, "base").to_numpy(float),
        N=piv(d, "n").to_numpy(float), W=wk("sales").to_numpy(float), WN=wk("n").to_numpy(float),
        WU=wk("uniq").to_numpy(float),
        REG=piv(cd, "reg").reindex(columns=dates[-42:]).fillna(0.0).to_numpy(float),
        WALK=piv(cd, "walk").reindex(columns=dates[-42:]).fillna(0.0).to_numpy(float),
        peers=assign_peers(m), f=f)
    st = pd.DataFrame(index=ids)
    st["sales28"] = ctx.S[:, -28:].sum(1)
    st["sales28_prev"] = ctx.S[:, -56:-28].sum(1)
    st["txn28"] = ctx.N[:, -28:].sum(1)
    st["ticket28"] = st["sales28"] / st["txn28"].clip(lower=1)
    st["growth28"] = st["sales28"] / st["sales28_prev"].clip(lower=1) - 1
    key = ctx.peers["peer_key"]
    st["pct_now"] = percentile(st["sales28"], key)
    st["pct_prev"] = percentile(st["sales28_prev"], key)
    sig = lambda s: float(1.4826 * np.median(np.abs(s - np.median(s))))
    st["peer_growth"] = st["growth28"].groupby(key).transform("median")
    st["peer_growth_sig"] = st["growth28"].groupby(key).transform(sig)
    st["peer_ticket"] = st["ticket28"].groupby(key).transform("median")
    st["peer_ticket_sig"] = (st["ticket28"] / st["peer_ticket"]).groupby(key).transform(sig)
    c = f.cust.set_index("merchant_id").reindex(ids)
    st["unique28"] = c["unique28"].fillna(0)
    st["repeat28"] = (c["repeat28_n"] / c["unique28"].clip(lower=1)).fillna(0)
    st["top10"] = c["top10_share28"].fillna(0)
    st["peer_repeat_med"] = st["repeat28"].groupby(key).transform("median")
    st["peer_repeat_p25"] = st["repeat28"].groupby(key).transform(lambda s: s.quantile(0.25))
    st["peer_top10_med"] = st["top10"].groupby(key).transform("median")
    if peer_ref is not None:  # live mode: too few shops to rank, so use the numbers frozen from the full run
        ctx.peers, st = peer_reference.apply(ctx.peers, st, peer_ref)
    ctx.st, ctx.cust = st, c
    return ctx


def _fire(out: list, sid, tid, strength, stake, impact, tone, **slots) -> None:
    out.append(Fired(str(sid), tid, float(np.clip(strength, 0.05, 1.0)), float(max(stake, 0.0)),
                     None if impact is None else float(impact), tone, slots))


def t1_t2_t3_t4(ctx, out: list) -> None:
    S, B, W, WN = ctx.S, ctx.B, ctx.W, ctx.WN
    dates = ctx.dates
    for i, sid in enumerate(ctx.ids):
        if WN[i, 0] < TH["min_weekly_txn"]:
            continue
        r = S[i] / np.where(B[i] > 0, B[i], np.nan)
        # T2 sustained dip
        hist = r[-70:-7]
        sig = _mad_sigma(hist)
        sig = max(sig if sig == sig else 0.1, 0.10)
        best = None  # most significant trailing window of 3-6 days (7+ days is a weekly change, T1)
        for length in range(TH["t2_run"], TH["t2_max"] + 1):
            mean_ratio = float(np.nanmean(r[-length:]))
            zz = (mean_ratio - 1) / (sig / np.sqrt(length))
            if best is None or zz < best[0]:
                best = (zz, length, mean_ratio)
        z, run, mr = best
        dip = False
        pre = float(np.nanmean(r[-(run + 7):-run]))
        if mr <= TH["t2_mean"] and z <= TH["t2_z"] and pre >= TH["t2_pre"] and r[-1] < 1.0:
            dip = True
            lost = float(np.nansum(np.maximum(B[i, -run:] - S[i, -run:], 0)))
            reg, walk = ctx.REG[i], ctx.WALK[i]
            lr = max(0.0, reg[:-run].mean() * run - reg[-run:].sum())
            lw = max(0.0, walk[:-run].mean() * run - walk[-run:].sum())
            share_reg = lr / (lr + lw) if lr + lw > 0 else 0.5
            cause = "regulars" if share_reg >= 0.6 else "walkins" if share_reg <= 0.4 else "both"
            _fire(out, sid, "T2", -z / 6, lost * 2, lost, "attention", days=run, lost=lost,
                  usual=float(np.nanmean(B[i, -run:])), actual=float(S[i, -run:].mean()),
                  below=(1 - mr) * 100, cause=cause, reg_share=share_reg * 100,
                  start_day=WEEKDAYS[dates[-run].weekday()], end_day=WEEKDAYS[dates[-1].weekday()])
        # T1 weekly swing
        base_med = float(np.median(W[i, 1:5]))
        if base_med > 0 and not dip:
            swing = W[i, 0] / base_med - 1
            rel = W[i, 1:9] / max(float(np.median(W[i, 1:9])), 1.0)
            sg = max(_mad_sigma(rel) if len(rel) > 4 else 0.05, 0.05)
            delta = W[i, 0] - base_med
            if abs(swing) >= TH["t1_pct"] and abs(delta) >= TH["t1_inr"] and abs(swing) >= TH["t1_sigma"] * sg:
                dd = S[i, -7:] - B[i, -7:]
                j = int(np.nanargmax(np.abs(dd)))
                _fire(out, sid, "T1", abs(swing) / (4 * sg), abs(delta) * 2, abs(delta),
                      "positive" if delta > 0 else "attention", up=bool(delta > 0), pct=abs(swing) * 100,
                      delta=abs(delta), week_days=7, this_week=float(W[i, 0]), usual=base_med,
                      driver_day=WEEKDAYS[dates[-7 + j].weekday()], driver_delta=abs(float(dd[j])))
        # T3 best day in 90 days
        last90 = S[i, -90:]
        month_start = np.array([d_.day <= 7 for d_ in dates[-90:]])
        j = int(np.argmax(np.where(month_start, -1.0, last90)))  # month-start stock-up days don't count
        if j >= 90 - TH["t3_recent"] and not dip:
            second = float(np.sort(np.where(month_start, -1.0, last90))[-2])
            ratio = last90[j] / B[i, -90 + j] if B[i, -90 + j] > 0 else 0
            if ratio >= TH["t3_ratio"] and last90[j] >= TH["t3_second"] * second:
                d_ = dates[-90 + j]
                _fire(out, sid, "T3", (ratio - 1) / 1.5, (last90[j] - B[i, -90 + j]) * 4, None, "positive",
                      day=WEEKDAYS[d_.weekday()], amount=float(last90[j]), usual=float(B[i, -90 + j]),
                      ratio=float(ratio), days=90)
        # T4 weak weekday (last 8 weeks)
        last56, wd = S[i, -56:], np.array([d_.weekday() for d_ in dates[-56:]])
        ok = np.array([d_.day > 7 for d_ in dates[-56:]])  # ignore month-start days
        means = np.array([last56[(wd == k) & ok].mean() for k in range(7)])
        k = int(np.argmin(means))
        others = float(np.delete(means, k).mean())
        if others > 0 and means[k] / others <= TH["t4_ratio"]:
            gap = (others - means[k])
            _fire(out, sid, "T4", (1 - means[k] / others) / 0.5, gap * 4.3, gap * 4.3, "attention",
                  weekday=WEEKDAYS[k], below=(1 - means[k] / others) * 100, usual=others, actual=float(means[k]),
                  monthly=gap * 4.3, weeks=8)


def t5(ctx, out: list) -> None:
    h = ctx.f.hourly
    tot = (h.groupby(["merchant_id", "hr"])["rev"].sum().unstack(fill_value=0)
           .reindex(index=ctx.ids, columns=range(24)).fillna(0))
    wkly = h.pivot_table(index=["merchant_id", "hr"], columns="wk", values="rev", fill_value=0)
    ctx.hourly_share = (tot.div(tot.sum(1).clip(lower=1), axis=0) * 100).to_numpy()
    ctx.rush = {}
    for i, sid in enumerate(ctx.ids):
        row = tot.loc[sid].to_numpy()
        if row.sum() <= 0:
            continue
        top = np.argsort(row)[-2:]
        share = row[top].sum() / row.sum()
        stable = []
        for w in range(4):
            col = wkly.loc[sid][w] if w in wkly.columns else None
            if col is None:
                continue
            col = col.reindex(range(24), fill_value=0).to_numpy()
            stable.append(col[top].sum() / max(col.sum(), 1))
        ctx.rush[sid] = sorted(int(x) for x in top)
        if share >= TH["t5_share"] and stable and min(stable) >= TH["t5_stable"]:
            _fire(out, sid, "T5", (share - 0.25) / 0.15, share * ctx.st.at[sid, "sales28"] * 0.15, None,
                  "neutral", hours=hour_label(list(top)), share=share * 100, weeks=4, hour_a=int(min(top)),
                  hour_b=int(max(top)))


def t8_t9_t10_t11(ctx, out: list) -> None:
    st, c = ctx.st, ctx.cust
    p = ctx.peers
    nc = ctx.f.newcust
    wide = {k: nc.pivot(index="merchant_id", columns="wk", values=col).reindex(ctx.ids).reindex(
        columns=range(5)).fillna(0.0) for k, col in (("uniq", "uniq"), ("new", "new"))}
    top_spend = ctx.f.lapsed_top.groupby("merchant_id")["rev_prior"].sum()
    lapsed_rows = {sid: g.sort_values("r") for sid, g in ctx.f.lapsed_top.groupby("merchant_id")}
    week_mix = ctx.f.week_mix.set_index("merchant_id")
    for i, sid in enumerate(ctx.ids):
        if ctx.WN[i, 0] < TH["min_weekly_txn"]:
            continue
        row, s = c.loc[sid], st.loc[sid]
        # T8 low repeat rate
        if (p.at[sid, "peer_ok"] and s["unique28"] >= TH["t8_unique"] and s["repeat28"] < s["peer_repeat_p25"]
                and s["repeat28"] <= s["peer_repeat_med"] * TH["t8_ratio"]):
            gap = s["peer_repeat_med"] - s["repeat28"]
            _fire(out, sid, "T8", gap / 0.2, gap * s["sales28"] * 0.5, None, "attention",
                  rate=s["repeat28"] * 100, peer=s["peer_repeat_med"] * 100, customers=int(s["unique28"]), days=28)
        # T9 lapsed regulars
        n, rev_l, rev_all = int(row["lapsed_n"]), float(row["lapsed_rev_prior"]), float(row["rev_prior_all"])
        share = rev_l / rev_all if rev_all > 0 else 0
        if n >= TH["t9_n"] or (share >= TH["t9_share"] and n >= TH["t9_n_share"]):
            monthly = rev_l / 60 * 30
            top_n = min(10, n)
            lapsed_payers = [dict(payer_id=int(r.payer_id), monthly=float(r.rev_prior) / 60 * 30,
                                  days_silent=int(r.days_silent))
                             for r in lapsed_rows[sid].head(top_n).itertuples()] if sid in lapsed_rows else []
            _fire(out, sid, "T9", 0.5 + share * 2, monthly, monthly, "attention", n=n, share=share * 100,
                  monthly=monthly, top_n=top_n, top_monthly=float(top_spend.get(sid, 0)) / 60 * 30,
                  window_prev=60, window_gap=21, min_visits=3, lapsed_payers=lapsed_payers)
        # T10 new-customer swing
        u, nw = wide["uniq"].loc[sid].to_numpy(), wide["new"].loc[sid].to_numpy()
        if u[0] >= TH["t10_uniq"] and np.all(u[1:] > 0):
            sh = nw / np.maximum(u, 1)
            base = float(np.median(sh[1:]))
            diff = sh[0] - base
            if abs(diff) >= TH["t10_diff"]:
                _fire(out, sid, "T10", abs(diff) / 0.25, abs(diff) * ctx.W[i, 0] * 2, None,
                      "positive" if diff > 0 else "attention", up=bool(diff > 0), new_now=int(nw[0]),
                      share_now=sh[0] * 100, share_usual=base * 100, customers=int(u[0]),
                      new_inr=float(week_mix["new_rev"].get(sid, 0.0)),
                      returning_inr=float(week_mix["returning_rev"].get(sid, 0.0)))
        # T11 concentration
        if (p.at[sid, "peer_ok"] and s["top10"] >= TH["t11_share"]
                and s["top10"] >= s["peer_top10_med"] + TH["t11_gap"]):
            gap = s["top10"] - s["peer_top10_med"]
            _fire(out, sid, "T11", gap / 0.2, gap * s["sales28"] * 0.5, None, "attention",
                  share=s["top10"] * 100, peer=s["peer_top10_med"] * 100, top_n=10, days=28)


def t12_t13_t14_t15(ctx, out: list) -> None:
    st, p, f = ctx.st, ctx.peers, ctx.f
    micro = f.micro.pivot(index="merchant_id", columns="k", values="n_micro").reindex(ctx.ids).reindex(
        columns=range(4)).fillna(0)
    mn = f.micro.pivot(index="merchant_id", columns="k", values="n").reindex(ctx.ids).reindex(
        columns=range(4)).fillna(0)
    su = f.stockup.set_index("merchant_id").reindex(ctx.ids)
    su_share = (su["n_big"] / su["n_pay"].clip(lower=1)).fillna(0)
    peer_su = su_share.groupby(p["peer_key"]).transform("median")
    bank = f.bank.assign(rate_recent=lambda d: d["f_recent"] / d["n_recent"].clip(lower=1),
                         rate_base=lambda d: d["f_base"] / d["n_base"].clip(lower=1))
    bank_hits = bank[(bank["n_recent"] >= TH["t15_recent"]) & (bank["fbank_recent"] >= TH["t15_fail"])
                     & (bank["rate_recent"] >= TH["t15_ratio"] * bank["rate_base"].clip(lower=0.01))]
    bank_best = bank_hits.sort_values("fbank_recent", ascending=False).drop_duplicates("merchant_id")
    bank_best = bank_best.set_index("merchant_id")
    for i, sid in enumerate(ctx.ids):
        if ctx.WN[i, 0] < TH["min_weekly_txn"]:
            continue
        s = st.loc[sid]
        if p.at[sid, "peer_ok"]:
            gap = s["ticket28"] / s["peer_ticket"] - 1
            if gap <= min(TH["t12_gap"], -2.5 * s["peer_ticket_sig"]):
                _fire(out, sid, "T12", -gap / 0.4, -gap * s["sales28"] * 0.3, None, "attention",
                      ticket=float(s["ticket28"]), peer=float(s["peer_ticket"]), below=-gap * 100, days=28)
            if peer_su[sid] >= TH["t14_peer"] and su_share[sid] < TH["t14_ratio"] * peer_su[sid]:
                _fire(out, sid, "T14", (peer_su[sid] - su_share[sid]) / 0.2,
                      (peer_su[sid] - su_share[sid]) * s["sales28"], None, "attention",
                      share=su_share[sid] * 100, peer=peer_su[sid] * 100, first_day=1, last_day=7, mult=3)
        mshare = (micro.loc[sid] / mn.loc[sid].clip(lower=1)).to_numpy()
        if mshare[0] - mshare[3] >= TH["t13_rise"] and mshare[0] >= TH["t13_floor"]:
            _fire(out, sid, "T13", (mshare[0] - mshare[3]) / 0.2, 0.02 * s["sales28"], None, "attention",
                  share_now=mshare[0] * 100, share_before=mshare[3] * 100, limit=20, weeks=3)
        if sid in bank_best.index:
            b = bank_best.loc[sid]
            _fire(out, sid, "T15", 0.8, float(b["fbank_recent"]) * s["ticket28"] * 2, None, "neutral",
                  bank=str(b["payer_bank"]), failed=int(b["fbank_recent"]),
                  fail_pct=float(b["rate_recent"]) * 100, days=3)


def t19_t20_t21(ctx, out: list) -> None:
    st, p = ctx.st, ctx.peers
    fest = ctx.f.festival.set_index("merchant_id").reindex(ctx.ids)
    days_to = (FESTIVAL["start"] - pd.Timestamp(ctx.f.as_of)).days
    for i, sid in enumerate(ctx.ids):
        if ctx.WN[i, 0] < TH["min_weekly_txn"]:
            continue
        s = st.loc[sid]
        if p.at[sid, "peer_ok"]:
            delta = int(s["pct_now"] - s["pct_prev"])
            b_now, b_prev = band(s["pct_now"]), band(s["pct_prev"])
            if b_now != b_prev and abs(delta) >= TH["t19_delta"]:
                _fire(out, sid, "T19", abs(delta) / 40, abs(delta) / 100 * s["sales28"] * 0.1, None,
                      "positive" if delta > 0 else "attention", up=bool(delta > 0), now=b_now, prev=b_prev,
                      pct_now=int(s["pct_now"]), pct_prev=int(s["pct_prev"]), peers=int(p.at[sid, "peer_size"]),
                      where=p.at[sid, "peer_level"], city=p.at[sid, "city"], days=28)
            gap = s["growth28"] - s["peer_growth"]
            if abs(gap) >= max(TH["t20_gap"], 2.5 * s["peer_growth_sig"]):
                _fire(out, sid, "T20", abs(gap) / 0.3, abs(gap) * s["sales28"] * 0.5, None,
                      "positive" if gap > 0 else "attention", up=bool(gap > 0), growth=s["growth28"] * 100,
                      peer=s["peer_growth"] * 100, gap=abs(gap) * 100, weeks=4)
        fa, pa = fest.at[sid, "fest_avg"], fest.at[sid, "pre_avg"]
        if 0 <= days_to <= TH["t21_days"] and pa and pa > 0 and fa == fa:
            up = fa / pa - 1
            if up >= TH["t21_uplift"]:
                extra = (s["sales28"] / 28) * up * FESTIVAL["days"]
                _fire(out, sid, "T21", up / 0.4, extra, extra, "positive", festival=FESTIVAL["name"],
                      starts_in=days_to, uplift=up * 100, extra=extra, window_days=FESTIVAL["days"],
                      start_label="24 Dec", end_label="1 Jan")


def outlook(ctx) -> pd.DataFrame:
    """Expected next 7 days from the SQL baseline: median of the last 6 same weekdays, festival-adjusted."""
    S, dates = ctx.S, ctx.dates
    fest = ctx.f.festival.set_index("merchant_id").reindex(ctx.ids)
    up = (fest["fest_avg"] / fest["pre_avg"] - 1).clip(0, 0.6).fillna(0).to_numpy()
    n = S.shape[1]
    mid = np.zeros(len(ctx.ids))
    for o in range(1, 8):
        idx = [n - 1 + o - 7 * j for j in range(1, 7)]
        base = np.median(S[:, idx], axis=1)
        day = dates[-1] + pd.Timedelta(days=o)
        mid += base * (1 + up * ((day >= pd.Timestamp("2026-12-24")) & (day <= pd.Timestamp("2027-01-01"))))
    sig = np.array([max(_mad_sigma(w[:9] / max(np.median(w[:9]), 1.0)), 0.06) for w in ctx.W])
    return pd.DataFrame({"low": mid * (1 - 1.5 * sig), "mid": mid, "high": mid * (1 + 1.5 * sig)}, index=ctx.ids)


def evaluate(f: Features, peer_ref: dict | None = None) -> tuple[SimpleNamespace, list[Fired]]:
    """Run every trigger. `peer_ref` (pipeline/peer_reference.json) replaces the peer-side numbers for the
    shops it lists; None keeps the numbers computed from the shops in `f` (eval and datasets B, C)."""
    ctx = prepare(f, peer_ref)
    out: list[Fired] = []
    t1_t2_t3_t4(ctx, out)
    t5(ctx, out)
    t8_t9_t10_t11(ctx, out)
    t12_t13_t14_t15(ctx, out)
    t19_t20_t21(ctx, out)
    ctx.outlook = outlook(ctx)
    return ctx, out
