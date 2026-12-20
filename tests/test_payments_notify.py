"""db/live.sql: every change to `payments` sends one notification naming the rows, so the worker need not poll."""
from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest

CHANNEL = "payments_changed"
ROOT = Path(__file__).resolve().parents[1]
INSERT = ("insert into payments (merchant_id, ts, amount_inr, payer_id, status) "
          "values (%s, '2026-12-20 10:00+05:30', %s, 7, 'SUCCESS')")


@pytest.fixture
def listening(pg_db: str) -> Iterator[psycopg.Connection]:
    with psycopg.connect(pg_db, autocommit=True) as conn:
        conn.execute(f"listen {CHANNEL}")
        yield conn


def run(dsn: str, *statements: tuple[str, tuple[Any, ...]]) -> None:
    with psycopg.connect(dsn) as conn:
        for query, params in statements:
            conn.execute(query, params)


def received(conn: psycopg.Connection, wait: float = 3.0) -> list[Any]:
    return [json.loads(n.payload) for n in conn.notifies(timeout=wait, stop_after=1)]


def test_an_insert_names_the_new_row(pg_db: str, listening: psycopg.Connection) -> None:
    run(pg_db, (INSERT, ("A-0040", 50)))

    (payload,) = received(listening)
    assert len(payload) == 1
    assert payload[0][1] == "A-0040"


def test_an_edit_names_the_edited_row(pg_db: str, listening: psycopg.Connection) -> None:
    run(pg_db, (INSERT, ("A-0040", 50)))
    received(listening)

    run(pg_db, ("update payments set amount_inr = 5000 where merchant_id = %s", ("A-0040",)))

    (payload,) = received(listening)
    assert [row[1] for row in payload] == ["A-0040"]


def test_a_delete_names_the_removed_row(pg_db: str, listening: psycopg.Connection) -> None:
    run(pg_db, (INSERT, ("A-0056", 50)))
    received(listening)

    run(pg_db, ("delete from payments where merchant_id = %s", ("A-0056",)))

    (payload,) = received(listening)
    assert [row[1] for row in payload] == ["A-0056"]


def test_a_move_to_another_shop_names_both_shops(pg_db: str, listening: psycopg.Connection) -> None:
    run(pg_db, (INSERT, ("A-0040", 50)))
    received(listening)

    run(pg_db, ("update payments set merchant_id = %s where merchant_id = %s", ("A-0056", "A-0040")))

    (payload,) = received(listening)
    assert sorted(row[1] for row in payload) == ["A-0040", "A-0056"]


def test_one_statement_that_touches_two_rows_sends_one_notification(
    pg_db: str, listening: psycopg.Connection
) -> None:
    run(pg_db, (INSERT, ("A-0040", 50)), (INSERT, ("A-0301", 60)))
    received(listening)

    run(pg_db, ("update payments set amount_inr = amount_inr + 1", ()))

    (payload,) = received(listening)
    assert sorted(row[1] for row in payload) == ["A-0040", "A-0301"]
    assert received(listening, wait=0.5) == []


def test_a_bulk_change_says_all_instead_of_listing_every_row(pg_db: str, listening: psycopg.Connection) -> None:
    run(pg_db, ("insert into payments (merchant_id, ts, amount_inr, payer_id, status) "
                "select 'A-0040', '2026-12-20 10:00+05:30', 5, g, 'SUCCESS' from generate_series(1, 500) g", ()))

    assert received(listening) == ["all"]


def test_a_rolled_back_change_sends_nothing(pg_db: str, listening: psycopg.Connection) -> None:
    with psycopg.connect(pg_db) as conn:
        conn.execute(INSERT, ("A-0040", 50))
        conn.rollback()

    assert received(listening, wait=0.5) == []


def test_the_notify_function_cannot_be_called_by_the_api_roles(pg_db: str) -> None:
    with psycopg.connect(pg_db) as conn:
        for role in ("anon", "authenticated"):
            allowed = conn.execute(
                "select has_function_privilege(%s, 'public.payments_notify()', 'execute')", (role,),
            ).fetchone()[0]
            assert allowed is False, role


def test_live_sql_can_be_applied_again(pg_db: str) -> None:
    with psycopg.connect(pg_db, autocommit=True) as conn:
        conn.execute((ROOT / "db" / "live.sql").read_text())
