"""SQL feature layer (DuckDB). V1 is SQL-only: no forecasting model.

Everything the triggers need is computed here with plain SQL over the raw UPI
transactions. Successful payments are sales; failed payments are kept only for
the bank-side failure insight (T15).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import duckdb
import pandas as pd

DATA_THROUGH = date(2026, 12, 20)  # last full day of data (Sunday)
AS_OF = date(2026, 12, 21)         # the demo "today"
HISTORY_START = date(2025, 11, 15)
WINDOW_DAYS = 91                    # daily grid kept for baselines, charts and the 90-day best-day test


@dataclass(frozen=True)
class Features:
    merchants: pd.DataFrame   # one row per store
    daily: pd.DataFrame       # last 70 days per store: sales, n, cust, base (same-weekday median of 6 prior weeks)
    weekly: pd.DataFrame      # k=0..8 (0 = last 7 days): sales, n, uniq
    hourly: pd.DataFrame      # last 28 days: merchant_id, hr, wk, rev
    cust: pd.DataFrame        # one row per store: lapsed/regular/repeat/top10 aggregates
    lapsed_top: pd.DataFrame  # top lapsed payers per store (for evidence)
    newcust: pd.DataFrame     # last 5 weeks: merchant_id, wk, uniq, new
    festival: pd.DataFrame    # last year's festival window vs the 28 days before it
    stockup: pd.DataFrame     # Dec 1-7 window: share of payments >= 3x the store's median ticket
    micro: pd.DataFrame       # weekly share of payments under Rs 20 (k = 0..3)
    bank: pd.DataFrame        # per store x payer bank: recent vs base failures
    class_daily: pd.DataFrame  # last 42 days: sales split regular vs walk-in
    week_mix: pd.DataFrame    # last 7 days: merchant_id, new_rev (first-time payers), returning_rev
    data_through: date = DATA_THROUGH  # last day counted; every window ends here
    as_of: date = AS_OF                # the owner's "today": the day after data_through


def _wk(t: str, col: str = "d") -> str:
    return f"cast(date_diff('day', {col}, {t}) // 7 as integer)"


def load_features(raw_dir: Path, data_through: date = DATA_THROUGH) -> Features:
    """Features from `raw_dir` (merchants.parquet, transactions.parquet), counting payments up to `data_through`."""
    T = f"DATE '{data_through.isoformat()}'"  # noqa: N806 - kept short: it is spliced into every query below
    con = duckdb.connect()
    raw = raw_dir.as_posix()
    con.execute(f"create table merchants as select * from read_parquet('{raw}/merchants.parquet')")
    con.execute(f"""create table tx_all as
        select merchant_id, ts, cast(ts as date) d, hour(ts) hr, amount_inr, payer_id,
               payer_bank, status, failure_reason
        from read_parquet('{raw}/transactions.parquet')
        where cast(ts as date) <= {T}""")  # payments after data_through are held back, never counted
    con.execute("create view tx as select * from tx_all where status = 'SUCCESS'")

    con.execute(f"""create table daily as
        with grid as (
            select m.merchant_id, cast(g.d as date) d
            from merchants m,
                 generate_series(DATE '{HISTORY_START}', {T}, INTERVAL 1 DAY) as g(d)),
        s as (select merchant_id, d, sum(amount_inr) sales, count(*) n, count(distinct payer_id) cust
              from tx group by 1, 2)
        select g.merchant_id, g.d, coalesce(s.sales, 0) sales, coalesce(s.n, 0) n, coalesce(s.cust, 0) cust
        from grid g left join s using (merchant_id, d)""")
    con.execute("""create table daily_b as
        select *, median(sales) over (partition by merchant_id, dayofweek(d) order by d
                                      rows between 6 preceding and 1 preceding) base
        from daily""")
    daily = con.execute(f"""select * from daily_b where d > {T} - {WINDOW_DAYS}
                            order by merchant_id, d""").df()

    weekly = con.execute(f"""
        select merchant_id, {_wk(T)} k, sum(amount_inr) sales, count(*) n, count(distinct payer_id) uniq
        from tx where d > {T} - 63 group by 1, 2""").df()
    hourly = con.execute(f"""
        select merchant_id, hr, {_wk(T)} wk, sum(amount_inr) rev
        from tx where d > {T} - 28 group by 1, 2, 3""").df()

    con.execute(f"""create table payer as
        select merchant_id, payer_id,
            sum(case when d between {T} - 80 and {T} - 21 then 1 else 0 end) n_prior,
            sum(case when d between {T} - 80 and {T} - 21 then amount_inr else 0 end) rev_prior,
            sum(case when d >= {T} - 20 then 1 else 0 end) n_last21,
            sum(case when d >= {T} - 27 then 1 else 0 end) n28,
            sum(case when d >= {T} - 27 then amount_inr else 0 end) rev28,
            min(d) first_d, max(d) last_d
        from tx group by 1, 2""")
    # Lapsed regular: 3+ payments in the 60 days before the last 21, none in the last 21 days,
    # and silent for at least 3x their own usual gap (so occasional visitors don't count).
    lapsed = f"n_prior >= 3 and n_last21 = 0 and date_diff('day', last_d, {T}) >= 180.0 / n_prior"
    cust = con.execute(f"""
        with rk as (select *, row_number() over (partition by merchant_id order by rev28 desc) r
                    from payer where n28 > 0)
        select p.merchant_id,
            count(*) filter (where n_prior >= 3) regulars_prior,
            count(*) filter (where {lapsed}) lapsed_n,
            coalesce(sum(rev_prior) filter (where {lapsed}), 0) lapsed_rev_prior,
            coalesce(sum(rev_prior), 0) rev_prior_all,
            count(*) filter (where n28 > 0) unique28,
            count(*) filter (where n28 >= 2) repeat28_n,
            coalesce((select sum(rev28) from rk where rk.merchant_id = p.merchant_id and r <= 10), 0)
                / nullif(sum(rev28), 0) top10_share28
        from payer p group by p.merchant_id""").df()
    lapsed_top = con.execute(f"""
        select merchant_id, payer_id, rev_prior, n_prior, date_diff('day', last_d, {T}) days_silent,
               row_number() over (partition by merchant_id order by rev_prior desc) r
        from payer where {lapsed}
        qualify r <= 10""").df()
    newcust = con.execute(f"""
        with u as (select merchant_id, {_wk(T)} wk, count(distinct payer_id) uniq
                   from tx where d > {T} - 35 group by 1, 2),
        n as (select merchant_id, {_wk(T, 'first_d')} wk, count(*) new
              from payer where first_d > {T} - 35 group by 1, 2)
        select u.merchant_id, u.wk, u.uniq, coalesce(n.new, 0) new
        from u left join n using (merchant_id, wk)""").df()
    festival = con.execute("""
        select merchant_id,
            sum(case when d between DATE '2025-12-24' and DATE '2026-01-01' and day(d) > 7 then sales end) / 8.0 fest_avg,
            sum(case when d between DATE '2025-11-26' and DATE '2025-12-23' and day(d) > 7 then sales end) / 21.0 pre_avg
        from daily group by 1""").df()
    stockup = con.execute(f"""
        with med as (select merchant_id, median(amount_inr) m from tx
                     where d >= {T} - 89 and day(d) > 7 group by 1)
        select t.merchant_id, count(*) n_pay,
               sum(case when amount_inr >= 3 * m then 1 else 0 end) n_big
        from tx t join med using (merchant_id)
        where t.d between DATE '2026-12-01' and DATE '2026-12-07' group by 1""").df()
    micro = con.execute(f"""
        select merchant_id, {_wk(T)} k, count(*) n,
               sum(case when amount_inr < 20 then 1 else 0 end) n_micro
        from tx where d > {T} - 28 group by 1, 2""").df()
    bank = con.execute(f"""
        select merchant_id, payer_bank,
            sum(case when d >= {T} - 2 then 1 else 0 end) n_recent,
            sum(case when d >= {T} - 2 and status = 'FAILED' then 1 else 0 end) f_recent,
            sum(case when d >= {T} - 2 and failure_reason = 'BANK_SERVER_DOWN' then 1 else 0 end) fbank_recent,
            sum(case when d between {T} - 30 and {T} - 3 then 1 else 0 end) n_base,
            sum(case when d between {T} - 30 and {T} - 3 and status = 'FAILED' then 1 else 0 end) f_base
        from tx_all where d >= {T} - 30 group by 1, 2""").df()
    class_daily = con.execute(f"""
        select t.merchant_id, t.d,
            coalesce(sum(amount_inr) filter (where p.n_prior >= 3), 0) reg,
            coalesce(sum(amount_inr) filter (where p.n_prior < 3), 0) walk
        from tx t join payer p using (merchant_id, payer_id)
        where t.d > {T} - 42 group by 1, 2""").df()
    # Last 7 days of payments split by whether the payer's first-ever payment to the store fell in those days
    # (the same "new" as `newcust` week 0).
    week_mix = con.execute(f"""
        select t.merchant_id,
            coalesce(sum(amount_inr) filter (where p.first_d > {T} - 7), 0) new_rev,
            coalesce(sum(amount_inr) filter (where p.first_d <= {T} - 7), 0) returning_rev
        from tx t join payer p using (merchant_id, payer_id)
        where t.d > {T} - 7 group by 1""").df()
    merchants = con.execute("select * from merchants").df()
    con.close()
    return Features(merchants, daily, weekly, hourly, cust, lapsed_top, newcust,
                    festival, stockup, micro, bank, class_daily, week_mix, data_through,
                    data_through + timedelta(days=1))
