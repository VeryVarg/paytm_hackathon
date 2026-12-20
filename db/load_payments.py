"""One-time load of the live shops' raw payments into Supabase `payments`.

    ./.venv/bin/python db/load_payments.py --dry-run     # read, check, roll back: shows the row count
    ./.venv/bin/python db/load_payments.py               # load for real

Reads:  data/raw/A/transactions.parquet (only the 3 live shops) and `stores` in the database.
Writes: `payments` and its identity sequence, in one transaction. It refuses to run when `payments` already
has rows, so it never overwrites payments you edited by hand. To start over, empty the table yourself.
Source times are naive Indian time; they are stored as Asia/Kolkata so they read back unchanged.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import duckdb
import psycopg

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from worker import guards, scope  # noqa: E402
from worker.config import ConfigError, load_settings  # noqa: E402

LOG = logging.getLogger("load_payments")
DEFAULT_RAW = ROOT / "data" / "raw" / "A"
COLUMN_LIST = "txn_id, merchant_id, ts, amount_inr, payer_id, payer_bank, status, failure_reason"
READ_SQL = (f"select {COLUMN_LIST} from read_parquet(?) "
            "where list_contains(?, merchant_id) order by txn_id")
COPY_SQL = f"copy payments ({COLUMN_LIST}) from stdin"
TIME_ZONE = "Asia/Kolkata"


class LoadError(RuntimeError):
    """The load was refused or its result did not match what was read. Nothing is committed."""


def read_rows(raw_dir: Path, store_ids: Sequence[str]) -> list[tuple[Any, ...]]:
    """Every payment of `store_ids` from the parquet file. Every store must have at least one row."""
    path = (raw_dir / "transactions.parquet").as_posix()
    con = duckdb.connect()
    try:
        rows = con.execute(READ_SQL, [path, list(store_ids)]).fetchall()
    finally:
        con.close()
    missing = sorted(set(store_ids) - {row[1] for row in rows})
    if missing:
        raise LoadError(f"no payments found in {path} for: {', '.join(missing)}")
    return rows


def _check_ready(cur: psycopg.Cursor, store_ids: Sequence[str]) -> None:
    found = cur.execute("select store_id from stores where store_id = any(%s)", (list(store_ids),))
    present = {r[0] for r in found}
    absent = sorted(set(store_ids) - present)
    if absent:
        raise LoadError(f"stores has no row for: {', '.join(absent)}")
    existing = cur.execute("select count(*) from payments").fetchone()[0]
    if existing:
        raise LoadError(f"payments already has {existing:,} rows; it is only loaded into an empty table")


def load(conn: psycopg.Connection, rows: list[tuple[Any, ...]], store_ids: Sequence[str],
         dry_run: bool = False) -> int:
    """Copy `rows` into the empty `payments` table, set the id sequence after them, verify the count.

    With `dry_run` everything runs and is checked, then the transaction is rolled back."""
    with conn.transaction(force_rollback=dry_run), conn.cursor() as cur:
        _check_ready(cur, store_ids)
        cur.execute("select set_config('timezone', %s, true)", (TIME_ZONE,))
        with cur.copy(COPY_SQL) as copy:
            for row in rows:
                copy.write_row(row)
        loaded = cur.execute("select count(*) from payments").fetchone()[0]
        if loaded != len(rows):
            raise LoadError(f"loaded {loaded:,} rows but read {len(rows):,}")
        cur.execute("select setval(pg_get_serial_sequence('payments', 'txn_id'), "
                    "(select max(txn_id) from payments))")
    return loaded


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load the live shops' raw payments into Supabase")
    parser.add_argument("--raw", type=Path, default=DEFAULT_RAW, help="folder holding transactions.parquet")
    parser.add_argument("--dry-run", action="store_true", help="do everything, then roll back")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    try:
        settings = load_settings(os.environ, require_database=True)
        guards.require_project(settings.database_url, settings.project_ref)
    except (ConfigError, guards.WrongProjectError) as exc:
        LOG.error("refused: %s", exc)
        return 1
    store_ids = sorted(scope.LIVE_STORES)
    try:
        rows = read_rows(args.raw, store_ids)
        LOG.info("read %s payments for %s", f"{len(rows):,}", ", ".join(store_ids))
        with psycopg.connect(settings.database_url, connect_timeout=15,
                             **guards.connect_options(settings.database_url)) as conn:
            loaded = load(conn, rows, store_ids, dry_run=args.dry_run)
    except (LoadError, psycopg.Error, duckdb.Error) as exc:
        LOG.error("load failed, nothing was committed: %s", guards.redact(str(exc), settings.secrets()))
        return 1
    LOG.info("%s %s payments", "dry run, would load" if args.dry_run else "loaded", f"{loaded:,}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
