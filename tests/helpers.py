"""Shared test data: a small synthetic copy of the live shops' raw payments, written as parquet."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import duckdb
from features import DATA_THROUGH

SHOPS = ["A-0040", "A-0056", "A-0301"]
FIRST_DAY = date(2025, 11, 15)


def write_raw(folder: Path, extra_day: date | None = None) -> Path:
    """3 shops, 36 payments a day each from FIRST_DAY to DATA_THROUGH, plus optional rows on `extra_day`."""
    con = duckdb.connect()
    con.execute("""create table merchants as select * from (values
        ('A-0040','Chopra','Adyar','Chennai','Chennai|Adyar','medium','2025-01-01',false),
        ('A-0056','Rao','Adyar','Chennai','Chennai|Adyar','medium','2025-01-01',false),
        ('A-0301','Iyer','Koramangala','Bengaluru','Bengaluru|Koramangala','large','2025-01-01',false))
        t(merchant_id,name,locality,city,peer_group,size_band,onboarded_on,is_holdout)""")
    days = (DATA_THROUGH - FIRST_DAY).days + 1
    con.execute(f"""create table transactions as
        select row_number() over () txn_id, m.merchant_id,
               cast(DATE '{FIRST_DAY}' + cast(d as integer) as timestamp) + to_hours(8 + n % 12) ts,
               cast(80 + (n * 7 + d) % 90 as integer) amount_inr, cast(1000 + (n * 13 + d) % 40 as bigint) payer_id,
               'HDFC' payer_bank, 'SUCCESS' status, cast(null as varchar) failure_reason
        from (select merchant_id from merchants) m, range({days}) days(d), range(36) k(n)""")
    if extra_day is not None:
        con.execute(f"""insert into transactions
            select 900000000 + n, 'A-0040', cast(DATE '{extra_day}' as timestamp) + to_hours(9),
                   5000, 7, 'HDFC', 'SUCCESS', null from range(5) k(n)""")
    folder.mkdir(parents=True, exist_ok=True)
    con.execute(f"copy merchants to '{(folder / 'merchants.parquet').as_posix()}' (format parquet)")
    con.execute(f"copy transactions to '{(folder / 'transactions.parquet').as_posix()}' (format parquet)")
    con.close()
    return folder


def seed_database(dsn: str, raw: Path) -> None:
    """Insert the 3 live shops into `stores` and load their payments from `raw` into `payments`."""
    import importlib.util

    import psycopg

    from tests.guardrails.repo_files import ROOT

    spec = importlib.util.spec_from_file_location("load_payments", ROOT / "db" / "load_payments.py")
    loader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loader)
    shops = (("A-0040", "Chennai", "Adyar", "medium"), ("A-0056", "Chennai", "Adyar", "medium"),
             ("A-0301", "Bengaluru", "Koramangala", "large"))
    with psycopg.connect(dsn, autocommit=True) as conn:
        for sid, city, locality, band in shops:
            conn.execute("""insert into stores (store_id, name, dataset_id, city, locality, size_band, onboarded_on,
                            is_holdout) values (%s, %s, 'A', %s, %s, %s, '2025-01-01', false)""",
                         (sid, f"Shop {sid}", city, locality, band))
    with psycopg.connect(dsn) as conn:
        loader.load(conn, loader.read_rows(raw, SHOPS), SHOPS)
