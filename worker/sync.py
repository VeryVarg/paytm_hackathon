"""Keep a local copy of the live shops' payments, so the pipeline never touches the network.

`fingerprint` is one cheap query that changes when any payment of a live shop is inserted, edited or deleted.
`pull` then copies the shops and their payments into two parquet files shaped like data/raw/A, which the
existing pipeline reads unchanged. Times become naive Indian wall-clock time, like the original data.
"""
from __future__ import annotations

import os
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import duckdb
import pandas as pd
import psycopg

TIME_ZONE = "Asia/Kolkata"
TRANSACTIONS = "transactions.parquet"
MERCHANTS = "merchants.parquet"

FINGERPRINT_SQL = """
    select merchant_id, count(*), max(txn_id), coalesce(sum(hashtextextended(p::text, 0)), 0)
    from payments p where merchant_id = any(%s) group by merchant_id order by merchant_id"""
PAYMENTS_SQL = """
    select txn_id, merchant_id, ts at time zone %s as ts, amount_inr, payer_id, payer_bank, status,
           failure_reason
    from payments where merchant_id = any(%s) order by txn_id"""
CHANGED_PAYMENTS_SQL = """
    select txn_id, merchant_id, ts at time zone %s as ts, amount_inr, payer_id, payer_bank, status,
           failure_reason
    from payments where txn_id = any(%s) and merchant_id = any(%s) order by txn_id"""
STORES_SQL = """
    select store_id as merchant_id, name, locality, city, city || '|' || locality as peer_group, size_band,
           onboarded_on::text as onboarded_on, is_holdout
    from stores where store_id = any(%s) order by store_id"""
PAYMENT_COLUMNS = ["txn_id", "merchant_id", "ts", "amount_inr", "payer_id", "payer_bank", "status",
                   "failure_reason"]
MERCHANT_COLUMNS = ["merchant_id", "name", "locality", "city", "peer_group", "size_band", "onboarded_on",
                    "is_holdout"]
TRANSACTIONS_COPY = """
    select cast(txn_id as bigint) txn_id, merchant_id, cast(ts as timestamp) ts,
           cast(amount_inr as integer) amount_inr, cast(payer_id as bigint) payer_id,
           payer_bank, status, failure_reason
    from payments_df"""
MERCHANTS_COPY = "select * from merchants_df"

Fingerprint = tuple[tuple[str, int, int, int], ...]


class SyncError(RuntimeError):
    """The copy could not be made. The previous copy, if any, is left as it was."""


@dataclass(frozen=True)
class SyncReport:
    rows: int
    held_rows: int  # payments dated after data_through: stored, but not counted yet
    seconds: float


def fingerprint(conn: psycopg.Connection, store_ids: Sequence[str]) -> Fingerprint:
    """One row per shop: payment count, highest id and a hash of every row's contents."""
    rows = conn.execute(FINGERPRINT_SQL, (list(store_ids),)).fetchall()
    return tuple((sid, int(count), int(last), int(digest)) for sid, count, last, digest in rows)


def _write_parquet(frame: pd.DataFrame, view: str, query: str, target: Path) -> Path:
    tmp = target.with_name(f".{target.name}.tmp")
    con = duckdb.connect()
    try:
        con.register(view, frame)
        con.sql(query).write_parquet(tmp.as_posix())
    finally:
        con.close()
    return tmp


def pull(
    conn: psycopg.Connection, cache_dir: Path, store_ids: Sequence[str], data_through: date
) -> SyncReport:
    """Replace the local copy with the live shops as they are in the database right now."""
    started = time.monotonic()
    ids = list(store_ids)
    stores = pd.DataFrame(conn.execute(STORES_SQL, (ids,)).fetchall(), columns=MERCHANT_COLUMNS)
    missing = sorted(set(ids) - set(stores["merchant_id"]))
    if missing:
        raise SyncError(f"stores has no row for: {', '.join(missing)}")
    payments = pd.DataFrame(conn.execute(PAYMENTS_SQL, (TIME_ZONE, ids)).fetchall(), columns=PAYMENT_COLUMNS)
    cache_dir.mkdir(parents=True, exist_ok=True)
    pending = [
        (_write_parquet(payments, "payments_df", TRANSACTIONS_COPY, cache_dir / TRANSACTIONS), TRANSACTIONS),
        (_write_parquet(stores, "merchants_df", MERCHANTS_COPY, cache_dir / MERCHANTS), MERCHANTS),
    ]
    for tmp, name in pending:  # both files are complete before either replaces the old copy
        os.replace(tmp, cache_dir / name)
    held = held_rows(cache_dir, data_through)
    return SyncReport(len(payments), held, round(time.monotonic() - started, 2))


def apply_changes(
    conn: psycopg.Connection, cache_dir: Path, txn_ids: Iterable[int], store_ids: Sequence[str],
    data_through: date,
) -> SyncReport:
    """Refresh only the payments named in `txn_ids` in the local copy: same result as `pull`, far less data.

    A row that was edited is replaced, a new one is added, and one that was deleted (or moved to a shop that
    is not live) is dropped. The copy must already exist: start with `pull`.
    """
    started = time.monotonic()
    target = cache_dir / TRANSACTIONS
    if not target.exists():
        raise SyncError("there is no local copy to update yet; pull the shops first")
    wanted = sorted(set(txn_ids))
    if wanted:
        rows = conn.execute(CHANGED_PAYMENTS_SQL, (TIME_ZONE, wanted, list(store_ids))).fetchall()
        changed = pd.DataFrame(rows, columns=PAYMENT_COLUMNS)
        kept = pd.read_parquet(target)
        kept = kept[~kept["txn_id"].isin(wanted)]
        merged = kept if changed.empty else pd.concat([kept, changed], ignore_index=True)
        tmp = _write_parquet(merged.sort_values("txn_id"), "payments_df", TRANSACTIONS_COPY, target)
        os.replace(tmp, target)
    held = held_rows(cache_dir, data_through)
    return SyncReport(_row_count(target), held, round(time.monotonic() - started, 2))


def _row_count(path: Path) -> int:
    con = duckdb.connect()
    try:
        row = con.execute("select count(*) from read_parquet(?)", [path.as_posix()]).fetchone()
        return int(row[0])  # type: ignore[index]  # an aggregate always returns one row
    finally:
        con.close()


def held_rows(cache_dir: Path, data_through: date) -> int:
    """Payments in the local copy dated after `data_through`: kept, but not counted until the day moves."""
    path = (cache_dir / TRANSACTIONS).as_posix()
    cutoff = data_through + timedelta(days=1)
    con = duckdb.connect()
    try:
        row = con.execute(
            "select count(*) from read_parquet(?) where ts >= cast(? as timestamp)", [path, cutoff],
        ).fetchone()
        return int(row[0])  # type: ignore[index]  # an aggregate always returns one row
    finally:
        con.close()


def shops_active_on(cache_dir: Path, day: date) -> int:
    """How many shops have at least one payment on `day` in the local copy."""
    path = (cache_dir / TRANSACTIONS).as_posix()
    con = duckdb.connect()
    try:
        row = con.execute(
            "select count(distinct merchant_id) from read_parquet(?) where cast(ts as date) = ?", [path, day],
        ).fetchone()
        return int(row[0])  # type: ignore[index]  # an aggregate always returns one row
    finally:
        con.close()
