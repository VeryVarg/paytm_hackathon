"""Gated clean-up: remove the shops that are no longer live and drop the evaluation answer key.

    ./.venv/bin/python db/cleanup.py                                  # DRY RUN: exact counts, nothing changes
    ./.venv/bin/python db/cleanup.py --execute --confirm "<phrase>"   # really do it (phrase: see dry run)

What it removes: every row of every shop except the live ones (the child tables follow by `on delete
cascade`) and the tables on DROP_ALLOWLIST. It never touches `payments` or the structure of the kept tables,
and a table it does not know is only reported. It refuses to run unless the worker's output for the live shops
is identical to the saved baseline, so the one-way door only opens when the 3-shop worker is proven to
reproduce the 400-shop run.

The dry run executes the real statements inside a transaction and rolls it back, so its counts are measured.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from worker import guards, scope  # noqa: E402
from worker.config import ConfigError, load_settings  # noqa: E402

LOG = logging.getLogger("cleanup")
CHILD_TABLES = ("store_kpis", "store_hourly", "store_daily", "store_peer", "store_outlook", "insights")
KEPT_TABLES = frozenset({"stores", "payments", *CHILD_TABLES})
DROP_ALLOWLIST = ("planted_events",)
NOT_LIVE = "where store_id <> all(%s)"
ParityCheck = Callable[[], list[str]]


class CleanupError(RuntimeError):
    """The clean-up was refused or failed a check. Nothing is committed."""


@dataclass(frozen=True)
class Plan:
    shops: int                        # shops that will be removed
    child_rows: dict[str, int]        # rows that go with them, per kept table
    drops: dict[str, int]             # tables to drop -> rows they hold
    unlisted_tables: tuple[str, ...]  # tables nobody approved: reported, never touched


def confirm_phrase(plan: Plan) -> str:
    """The phrase to type to execute. It holds the exact counts, so it cannot be pasted blindly."""
    phrase = f"delete {plan.shops} shops"
    if plan.drops:
        phrase += " and drop " + ", ".join(sorted(plan.drops))
    return phrase


def _count(cur: psycopg.Cursor, table: str, where: str = "", params: tuple = ()) -> int:
    query = sql.SQL("select count(*) from {} {}").format(sql.Identifier(table), sql.SQL(where))
    return int(cur.execute(query, params).fetchone()[0])


def _check_preconditions(cur: psycopg.Cursor, live: Sequence[str]) -> None:
    found = cur.execute("select store_id from stores where store_id = any(%s)", (list(live),))
    present = {r[0] for r in found}
    absent = sorted(set(live) - present)
    if absent:
        raise CleanupError(f"live shops missing from stores: {', '.join(absent)}")
    paying = {r[0] for r in cur.execute("select distinct merchant_id from payments")}
    outside = sorted(paying - set(live))
    if outside:
        raise CleanupError(f"payments exist for shops that are not live: {', '.join(outside)}")
    silent = sorted(set(live) - paying)
    if silent:
        raise CleanupError(f"no payments for live shops: {', '.join(silent)}")


def _public_tables(cur: psycopg.Cursor) -> set[str]:
    rows = cur.execute("select table_name from information_schema.tables "
                       "where table_schema = 'public' and table_type = 'BASE TABLE'")
    return {r[0] for r in rows}


def _inspect(cur: psycopg.Cursor, live: Sequence[str]) -> Plan:
    params = (list(live),)
    tables = _public_tables(cur)
    return Plan(
        shops=_count(cur, "stores", NOT_LIVE, params),
        child_rows={t: _count(cur, t, NOT_LIVE, params) for t in CHILD_TABLES},
        drops={t: _count(cur, t) for t in DROP_ALLOWLIST if t in tables},
        unlisted_tables=tuple(sorted(tables - KEPT_TABLES - set(DROP_ALLOWLIST))),
    )


def _verify_after(cur: psycopg.Cursor, live: Sequence[str], plan: Plan, payments_before: int) -> None:
    """Post-conditions. Raising here rolls the whole clean-up back."""
    left = {r[0] for r in cur.execute("select store_id from stores")}
    if left != set(live):
        raise CleanupError(f"stores should hold exactly the live shops, found {sorted(left)}")
    for table in CHILD_TABLES:
        stray = _count(cur, table, NOT_LIVE, (list(live),))
        if stray:
            raise CleanupError(f"{table} still has {stray} rows of removed shops")
    if _count(cur, "payments") != payments_before:
        raise CleanupError("payments changed during the clean-up")
    still_there = sorted(_public_tables(cur) & set(plan.drops))
    if still_there:
        raise CleanupError(f"tables were not dropped: {', '.join(still_there)}")


def _apply(cur: psycopg.Cursor, live: Sequence[str], plan: Plan) -> None:
    for table in plan.drops:   # first, so deleting the shops does not also cascade into them
        cur.execute(sql.SQL("drop table {}").format(sql.Identifier(table)))
    cur.execute("delete from stores where store_id <> all(%s)", (list(live),))


def _require_phrase(plan: Plan, confirm: str | None) -> None:
    wanted = confirm_phrase(plan)
    if not confirm:
        raise CleanupError(f"--execute needs --confirm. To confirm, pass exactly: {wanted}")
    if confirm.strip() != wanted:
        raise CleanupError(f"the phrase does not match the counts. Expected exactly: {wanted}")


def run(conn: psycopg.Connection, live: Sequence[str], *, execute: bool, confirm: str | None,
        parity_check: ParityCheck) -> Plan:
    """Dry run by default. With `execute` and the exact phrase, commit the removal; otherwise roll back."""
    found = parity_check()
    if found:
        raise CleanupError("parity with the baseline failed, so nothing was changed: " + "; ".join(found))
    with conn.transaction(force_rollback=not execute), conn.cursor() as cur:
        _check_preconditions(cur, live)
        plan = _inspect(cur, live)
        if execute:
            _require_phrase(plan, confirm)
        payments_before = _count(cur, "payments")
        _apply(cur, live, plan)
        _verify_after(cur, live, plan, payments_before)
    return plan


def _report(plan: Plan, executed: bool) -> None:
    verb = "removed" if executed else "would remove (dry run, nothing changed)"
    LOG.info("%s %d shops and their rows:", verb, plan.shops)
    for table, rows in plan.child_rows.items():
        LOG.info("  %-14s %7d rows", table, rows)
    for table, rows in plan.drops.items():
        LOG.info("%s table %s (%d rows)", "dropped" if executed else "would drop", table, rows)
    for table in plan.unlisted_tables:
        LOG.info("kept, not on the drop list: %s", table)
    if not executed:
        LOG.info('to execute: db/cleanup.py --execute --confirm "%s"', confirm_phrase(plan))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Remove the non-live shops (dry run by default)")
    parser.add_argument("--execute", action="store_true", help="really delete; also needs --confirm")
    parser.add_argument("--confirm", help="the exact phrase printed by the dry run")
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
    from worker import run as worker_run  # imported late: it pulls in the whole pipeline
    live = sorted(scope.LIVE_STORES)
    try:
        with psycopg.connect(settings.database_url, connect_timeout=15,
                             **guards.connect_options(settings.database_url)) as conn:
            plan = run(conn, live, execute=args.execute, confirm=args.confirm,
                       parity_check=lambda: worker_run.check_parity(settings))
    except (CleanupError, psycopg.Error) as exc:
        LOG.error("%s", guards.redact(str(exc), settings.secrets()))
        return 1
    _report(plan, executed=args.execute)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
