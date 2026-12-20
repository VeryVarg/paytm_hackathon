"""worker/listen.py: wait for the database to say that a payment changed."""
from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator

import psycopg
import psycopg.conninfo
import pytest

from worker import listen


def connect_factory(dsn: str):
    return lambda: psycopg.connect(dsn, autocommit=True)


@pytest.fixture
def listener(pg_db: str) -> Iterator[listen.Listener]:
    found = listen.Listener(connect_factory(pg_db))
    yield found
    found.close()


def insert(dsn: str, shop: str, amount: int = 50) -> int:
    with psycopg.connect(dsn, autocommit=True) as conn:
        return conn.execute(
            """insert into payments (merchant_id, ts, amount_inr, payer_id, status)
               values (%s, '2026-12-20 10:00+05:30', %s, 7, 'SUCCESS') returning txn_id""", (shop, amount),
        ).fetchone()[0]


def test_a_list_of_rows_becomes_shops_and_ids() -> None:
    change = listen.parse(json.dumps([[5, "A-0040"], [6, "A-0056"]]))

    assert change == listen.Change(shops=frozenset({"A-0040", "A-0056"}), txn_ids=frozenset({5, 6}))


@pytest.mark.parametrize("payload", ['"all"', "not json", "{}", "[[1]]", ""])
def test_anything_else_means_every_shop_and_every_row_may_have_changed(payload: str) -> None:
    assert listen.parse(payload) == listen.Change(shops=None, txn_ids=None)


def test_merging_unions_the_shops_and_ids() -> None:
    merged = listen.merge([
        listen.Change(frozenset({"A-0040"}), frozenset({1})),
        listen.Change(frozenset({"A-0056"}), frozenset({2})),
    ])

    assert merged == listen.Change(frozenset({"A-0040", "A-0056"}), frozenset({1, 2}))


def test_an_unknown_part_wins_when_merging() -> None:
    merged = listen.merge([
        listen.Change(frozenset({"A-0040"}), frozenset({1})),
        listen.Change(shops=None, txn_ids=None),
    ])

    assert merged == listen.Change(shops=None, txn_ids=None)


def test_wait_returns_the_change_as_soon_as_it_is_committed(pg_db: str, listener: listen.Listener) -> None:
    listener.wait(0.1)
    txn = insert(pg_db, "A-0040")

    change = listener.wait(5)

    assert change == listen.Change(frozenset({"A-0040"}), frozenset({txn}))


def test_wait_returns_nothing_when_the_time_is_up(listener: listen.Listener) -> None:
    started = time.monotonic()

    assert listener.wait(0.3) is None
    assert time.monotonic() - started < 2


def test_a_burst_of_edits_comes_back_as_one_change(pg_db: str, listener: listen.Listener) -> None:
    listener.wait(0.1)
    first = insert(pg_db, "A-0040")
    second = insert(pg_db, "A-0301")

    change = listener.wait(5)

    assert change == listen.Change(frozenset({"A-0040", "A-0301"}), frozenset({first, second}))


def test_a_change_made_while_the_worker_was_busy_is_not_lost(pg_db: str, listener: listen.Listener) -> None:
    listener.wait(0.1)
    txn = insert(pg_db, "A-0056")
    time.sleep(0.3)   # the worker is "busy": nobody is reading

    assert listener.wait(5) == listen.Change(frozenset({"A-0056"}), frozenset({txn}))


def test_a_dropped_connection_raises_listener_lost_and_the_next_wait_reconnects(
    pg_db: str, pg_server: dict, listener: listen.Listener
) -> None:
    listener.wait(0.1)
    name = psycopg.conninfo.conninfo_to_dict(pg_db)["dbname"]
    with psycopg.connect(pg_server["admin"], autocommit=True) as admin:
        admin.execute("select pg_terminate_backend(pid) from pg_stat_activity where datname = %s", (name,))

    with pytest.raises(listen.ListenerLost):
        listener.wait(2)

    assert listener.wait(0.1) is None   # reconnects; a change made while it was down is not replayed
    txn = insert(pg_db, "A-0040")
    assert listener.wait(5) == listen.Change(frozenset({"A-0040"}), frozenset({txn}))


def test_wait_can_run_from_a_thread_and_be_woken_by_another(pg_db: str, listener: listen.Listener) -> None:
    listener.wait(0.1)
    results: list[listen.Change | None] = []
    thread = threading.Thread(target=lambda: results.append(listener.wait(5)))
    thread.start()
    time.sleep(0.2)
    txn = insert(pg_db, "A-0301")
    thread.join(6)

    assert results == [listen.Change(frozenset({"A-0301"}), frozenset({txn}))]
