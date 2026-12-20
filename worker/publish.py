"""Publisher: make the 7 result tables equal a dataset payload, writing only rows that changed.

Input is the `dataset-A.json` shape (see DATA_CONTRACT.md). Every shop is written in its own
transaction, parents first. An upsert carries `WHERE (old) IS DISTINCT FROM (new)`, so a row whose
values did not change is not rewritten. That matters: any UPDATE, even with identical values, writes a
new row version and a replication record, which would wake every open dashboard for nothing.

Columns that are not listed in TABLES are never written (a shop's city, locality, holdout flag and
its featured badge belong to other processes).

    ./.venv/bin/python -m worker.publish --payload tests/fixtures/baseline_dataset_A_3shops.json --dry-run
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from worker import guards
from worker.config import load_settings

LOG = logging.getLogger("publish")
ROOT = Path(__file__).resolve().parent.parent


class PublishError(RuntimeError):
    """A shop could not be written. Shops published before it stay committed."""


@dataclass(frozen=True)
class TableSpec:
    name: str
    key: tuple[str, ...]
    columns: tuple[str, ...]
    prune_by: str | None = None   # delete this shop's rows whose value is not in the payload
    prune_type: str = "text"
    prune_empty: bool = False     # an empty list may delete every row (only true for cards, which can all go)
    drop_when_absent: bool = False   # one-row-per-shop table: a missing block deletes the stale row


KPI_COLUMNS = ("sales_7d_inr", "sales_prev_7d_inr", "change_pct", "txn_7d", "avg_ticket_inr",
               "unique_customers_7d", "repeat_rate_pct")
KPI_NUMERIC = frozenset(
    {"sales_7d_inr", "sales_prev_7d_inr", "change_pct", "avg_ticket_inr", "repeat_rate_pct"}
)

TABLES: tuple[TableSpec, ...] = (
    TableSpec("stores", ("store_id",),
              ("store_id", "name", "area", "size_band", "dataset_id", "as_of", "data_through")),
    TableSpec("store_kpis", ("store_id",), ("store_id", *KPI_COLUMNS), drop_when_absent=True),
    TableSpec("store_hourly", ("store_id", "hour"), ("store_id", "hour", "share_pct", "is_rush"),
              prune_by="hour", prune_type="int"),
    TableSpec("store_daily", ("store_id", "day"), ("store_id", "day", "sales_inr", "baseline_inr"),
              prune_by="day", prune_type="date"),
    TableSpec("store_peer", ("store_id",),
              ("store_id", "percentile", "group_size", "tier_label", "movement"), drop_when_absent=True),
    TableSpec("store_outlook", ("store_id",), ("store_id", "low_inr", "mid_inr", "high_inr", "label"),
              drop_when_absent=True),
    TableSpec("insights", ("insight_id",),
              ("insight_id", "store_id", "rank", "trigger_id", "family", "tone", "impact_inr_month",
               "impact_label", "action_title", "why_action_works", "saw_title", "saw_evidence", "samjhiye",
               "key_numbers"),
              prune_by="insight_id", prune_type="text", prune_empty=True),
)


@dataclass(frozen=True)
class TableCounts:
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    deleted: int = 0

    def plus(self, other: TableCounts) -> TableCounts:
        return TableCounts(self.inserted + other.inserted, self.updated + other.updated,
                           self.unchanged + other.unchanged, self.deleted + other.deleted)


@dataclass(frozen=True)
class PublishReport:
    tables: dict[str, TableCounts]
    stores: tuple[str, ...]
    dry_run: bool

    def totals(self) -> dict[str, int]:
        merged = TableCounts()
        for counts in self.tables.values():
            merged = merged.plus(counts)
        return {"inserted": merged.inserted, "updated": merged.updated, "deleted": merged.deleted,
                "unchanged": merged.unchanged}


def _num(value: Any) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def _day(value: str | None) -> date | None:
    return None if value is None else date.fromisoformat(value)


def _store_rows(store: dict[str, Any], meta: dict[str, Any]) -> dict[str, list[tuple]]:
    sid = store["store_id"]
    kpis = store.get("kpis") or {}
    kpi_row = (sid, *(_num(kpis.get(c)) if c in KPI_NUMERIC else kpis.get(c) for c in KPI_COLUMNS))
    return {
        "stores": [(sid, store["name"], store.get("area"), store.get("size_band"), meta["dataset_id"],
                    _day(meta.get("as_of")), _day(meta.get("data_through")))],
        "store_kpis": [kpi_row] if kpis else [],
    }


def _chart_rows(store: dict[str, Any]) -> dict[str, list[tuple]]:
    sid, charts = store["store_id"], store.get("charts") or {}
    rush = set(charts.get("rush_hours") or [])
    hourly = [(sid, hour, _num(share), hour in rush)
              for hour, share in enumerate(charts.get("hourly_share_pct") or [])]
    daily = [(sid, _day(d["date"]), _num(d.get("sales_inr")), _num(d.get("baseline_inr")))
             for d in charts.get("daily_28d") or []]
    return {"store_hourly": hourly, "store_daily": daily}


def _block_rows(store: dict[str, Any]) -> dict[str, list[tuple]]:
    sid, peer, outlook = store["store_id"], store.get("peer"), store.get("outlook")
    peer_rows = [(sid, peer.get("percentile"), peer.get("group_size"), peer.get("tier_label"),
                  peer.get("movement"))] if peer else []
    outlook_rows = [(sid, _num(outlook.get("low_inr")), _num(outlook.get("mid_inr")),
                     _num(outlook.get("high_inr")), outlook.get("label"))] if outlook else []
    cards = [(c["insight_id"], sid, rank, c.get("trigger_id"), c.get("family"), c.get("tone"),
              _num(c.get("impact_inr_month")), c.get("impact_label"), c.get("action_title"),
              c.get("why_action_works"), c.get("saw_title"), c.get("saw_evidence"), c.get("samjhiye"),
              Jsonb(c.get("key_numbers") or {}))
             for rank, c in enumerate(store.get("insights") or [], start=1)]
    return {"store_peer": peer_rows, "store_outlook": outlook_rows, "insights": cards}


def flatten_store(store: dict[str, Any], meta: dict[str, Any]) -> dict[str, list[tuple]]:
    """One shop as rows for each table, columns in TABLES order. A missing block yields no rows."""
    return {**_store_rows(store, meta), **_chart_rows(store), **_block_rows(store)}


def _upsert_sql(spec: TableSpec) -> sql.Composed:
    table = sql.Identifier(spec.name)
    columns = sql.SQL(", ").join(sql.Identifier(c) for c in spec.columns)
    marks = sql.SQL(", ").join(sql.Placeholder() for _ in spec.columns)
    keys = sql.SQL(", ").join(sql.Identifier(c) for c in spec.key)
    changing = [c for c in spec.columns if c not in spec.key]
    sets = sql.SQL(", ").join(sql.SQL("{c} = EXCLUDED.{c}").format(c=sql.Identifier(c)) for c in changing)
    old = sql.SQL(", ").join(sql.SQL("{t}.{c}").format(t=table, c=sql.Identifier(c)) for c in changing)
    new = sql.SQL(", ").join(sql.SQL("EXCLUDED.{c}").format(c=sql.Identifier(c)) for c in changing)
    return sql.SQL(
        "INSERT INTO {t} ({cols}) VALUES ({marks}) ON CONFLICT ({keys}) DO UPDATE SET {sets} "
        "WHERE ({old}) IS DISTINCT FROM ({new}) RETURNING (xmax = 0)"
    ).format(t=table, cols=columns, marks=marks, keys=keys, sets=sets, old=old, new=new)


def _upsert(cur: psycopg.Cursor, spec: TableSpec, rows: list[tuple]) -> TableCounts:
    if not rows:
        return TableCounts()
    cur.executemany(_upsert_sql(spec), rows, returning=True)
    inserted = updated = 0
    while True:
        result = cur.fetchone()          # None: the row matched and nothing differed, so nothing was written
        if result is not None:
            inserted, updated = inserted + bool(result[0]), updated + (not result[0])
        if not cur.nextset():
            break
    return TableCounts(inserted=inserted, updated=updated, unchanged=len(rows) - inserted - updated)


def _prune(cur: psycopg.Cursor, spec: TableSpec, store_id: str, rows: list[tuple]) -> int:
    """Make this shop's rows equal the payload. An empty list never wipes a table unless it is allowed to."""
    if spec.prune_by is None:
        if spec.drop_when_absent and not rows:
            query = sql.SQL("DELETE FROM {t} WHERE store_id = %s").format(t=sql.Identifier(spec.name))
            return cur.execute(query, (store_id,)).rowcount
        return 0
    if not rows and not spec.prune_empty:
        return 0
    position = spec.columns.index(spec.prune_by)
    keep = [row[position] for row in rows]
    query = sql.SQL("DELETE FROM {t} WHERE store_id = %s AND {c} <> ALL(%s::{kind}[])").format(
        t=sql.Identifier(spec.name), c=sql.Identifier(spec.prune_by), kind=sql.SQL(spec.prune_type))
    return cur.execute(query, (store_id, keep)).rowcount


def _publish_store(
    conn: psycopg.Connection, store: dict[str, Any], meta: dict[str, Any]
) -> dict[str, TableCounts]:
    rows = flatten_store(store, meta)
    counts: dict[str, TableCounts] = {}
    with conn.cursor() as cur:
        for spec in TABLES:
            written = _upsert(cur, spec, rows[spec.name])
            removed = _prune(cur, spec, store["store_id"], rows[spec.name])
            counts[spec.name] = TableCounts(written.inserted, written.updated, written.unchanged, removed)
    return counts


def _merge(into: dict[str, TableCounts], new: dict[str, TableCounts]) -> dict[str, TableCounts]:
    return {name: into.get(name, TableCounts()).plus(new.get(name, TableCounts())) for name in {*into, *new}}


def publish(payload: dict[str, Any], conn: psycopg.Connection, dry_run: bool = False) -> PublishReport:
    """Write the payload. Each shop is its own transaction; a failing shop is rolled back and raised."""
    meta, totals, done = payload["meta"], {}, []
    for store in payload["stores"]:
        sid = store["store_id"]
        try:
            with conn.transaction(force_rollback=dry_run):
                totals = _merge(totals, _publish_store(conn, store, meta))
        except (psycopg.Error, KeyError, ValueError) as exc:
            raise PublishError(f"store {sid}: {type(exc).__name__}: {exc}") from exc
        done.append(sid)
    ordered = {spec.name: totals.get(spec.name, TableCounts()) for spec in TABLES}
    return PublishReport(tables=ordered, stores=tuple(done), dry_run=dry_run)


def _load_env() -> None:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Publish a dataset payload to the Supabase result tables")
    parser.add_argument("--payload", type=Path, required=True, help="dataset JSON (dataset-A.json shape)")
    parser.add_argument("--dry-run", action="store_true", help="show what would change, write nothing")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    _load_env()
    settings = load_settings(os.environ, require_database=True)
    try:
        guards.require_project(settings.database_url, settings.project_ref)
        payload = json.loads(args.payload.read_text(encoding="utf-8"))
        with psycopg.connect(settings.database_url, connect_timeout=10,
                             **guards.connect_options(settings.database_url)) as conn:
            report = publish(payload, conn, dry_run=args.dry_run)
    except (guards.WrongProjectError, PublishError, psycopg.Error, OSError,
            ValueError, KeyError, TypeError, AttributeError) as exc:   # bad payload shape or JSON
        LOG.error("publish failed: %s", guards.redact(str(exc), settings.secrets()))
        return 1
    for name, counts in report.tables.items():
        LOG.info("%-14s inserted %3d  updated %3d  unchanged %3d  deleted %3d", name, *vars(counts).values())
    LOG.info("%s shops %s: %s", "would publish" if report.dry_run else "published", list(report.stores),
             report.totals())
    return 0


if __name__ == "__main__":
    sys.exit(main())
