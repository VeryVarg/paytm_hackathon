"""worker/sync.py: notice that payments changed, and copy them to local parquet for the pipeline."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import duckdb
import psycopg
import pytest

from worker import sync

LIVE = ["A-0040", "A-0056", "A-0301"]
DAY = date(2026, 12, 20)


@pytest.fixture
def db(pg_db: str) -> str:
    with psycopg.connect(pg_db, autocommit=True) as conn:
        for sid, city, loc, band in (("A-0040", "Chennai", "Adyar", "medium"), ("A-0056", "Chennai", "Adyar", "medium"),
                                     ("A-0301", "Bengaluru", "Koramangala", "large")):
            conn.execute("""insert into stores (store_id, name, dataset_id, city, locality, size_band, onboarded_on,
                            is_holdout) values (%s, %s, 'A', %s, %s, %s, '2025-01-01', false)""",
                         (sid, f"Shop {sid}", city, loc, band))
        conn.execute("""insert into payments (txn_id, merchant_id, ts, amount_inr, payer_id, payer_bank, status,
                        failure_reason) values
            (1, 'A-0040', '2026-12-20 23:50:00+05:30', 120, 1, 'HDFC', 'SUCCESS', null),
            (2, 'A-0056', '2026-12-20 09:05:00+05:30', 80, 2, 'SBI', 'FAILED', 'BANK_SERVER_DOWN'),
            (3, 'A-0301', '2026-12-21 00:10:00+05:30', 400, 3, 'ICICI', 'SUCCESS', null),
            (4, 'A-0301', '2026-12-21 08:00:00+05:30', 50, 4, 'ICICI', 'SUCCESS', null)""")
        conn.execute("select setval(pg_get_serial_sequence('payments', 'txn_id'), 4)")
    return pg_db


def read(cache: Path, table: str) -> list[tuple]:
    return duckdb.connect().execute(f"select * from read_parquet('{(cache / table).as_posix()}')").fetchall()


def test_fingerprint_is_stable_when_nothing_changes(db: str) -> None:
    with psycopg.connect(db) as conn:
        assert sync.fingerprint(conn, LIVE) == sync.fingerprint(conn, LIVE)


@pytest.mark.parametrize("change", [
    "insert into payments (merchant_id, ts, amount_inr, payer_id, status) values ('A-0040', now(), 5, 9, 'SUCCESS')",
    "update payments set amount_inr = 121 where txn_id = 1",
    "delete from payments where txn_id = 2",
])
def test_fingerprint_changes_for_an_insert_an_edit_and_a_delete(db: str, change: str) -> None:
    with psycopg.connect(db) as conn:
        before = sync.fingerprint(conn, LIVE)
    with psycopg.connect(db, autocommit=True) as conn:
        conn.execute(change)

    with psycopg.connect(db) as conn:
        assert sync.fingerprint(conn, LIVE) != before


def test_fingerprint_ignores_other_shops(db: str) -> None:
    with psycopg.connect(db) as conn:
        before = sync.fingerprint(conn, LIVE)
    with psycopg.connect(db, autocommit=True) as conn:
        conn.execute("insert into payments (merchant_id, ts, amount_inr, payer_id, status) "
                     "values ('A-0999', now(), 5, 9, 'SUCCESS')")

    with psycopg.connect(db) as conn:
        assert sync.fingerprint(conn, LIVE) == before


def test_pull_writes_payments_with_indian_wall_clock_times(db: str, tmp_path: Path) -> None:
    with psycopg.connect(db) as conn:
        report = sync.pull(conn, tmp_path, LIVE, DAY)

    rows = {r[0]: r for r in read(tmp_path, "transactions.parquet")}
    assert report.rows == 4
    assert str(rows[1][2]) == "2026-12-20 23:50:00"
    assert rows[2][7] == "BANK_SERVER_DOWN"


def test_pull_counts_payments_after_data_through_as_held(db: str, tmp_path: Path) -> None:
    with psycopg.connect(db) as conn:
        report = sync.pull(conn, tmp_path, LIVE, DAY)

    assert report.held_rows == 2


def test_pull_writes_merchants_with_a_peer_group(db: str, tmp_path: Path) -> None:
    with psycopg.connect(db) as conn:
        sync.pull(conn, tmp_path, LIVE, DAY)

    merchants = {r[0]: r for r in read(tmp_path, "merchants.parquet")}
    assert merchants["A-0301"][1] == "Shop A-0301"
    assert merchants["A-0301"][4] == "Bengaluru|Koramangala"
    assert merchants["A-0301"][5] == "large"


def test_pull_refuses_when_a_shop_is_missing_from_stores(db: str, tmp_path: Path) -> None:
    with psycopg.connect(db) as conn, pytest.raises(sync.SyncError, match="A-0777"):
        sync.pull(conn, tmp_path, [*LIVE, "A-0777"], DAY)

    assert list(tmp_path.iterdir()) == []


def test_pull_replaces_the_previous_copy(db: str, tmp_path: Path) -> None:
    with psycopg.connect(db) as conn:
        sync.pull(conn, tmp_path, LIVE, DAY)
    with psycopg.connect(db, autocommit=True) as conn:
        conn.execute("delete from payments where txn_id in (3, 4)")

    with psycopg.connect(db) as conn:
        report = sync.pull(conn, tmp_path, LIVE, DAY)

    assert report.rows == 2
    assert len(read(tmp_path, "transactions.parquet")) == 2


def test_pull_leaves_no_temporary_files(db: str, tmp_path: Path) -> None:
    with psycopg.connect(db) as conn:
        sync.pull(conn, tmp_path, LIVE, DAY)

    assert sorted(p.name for p in tmp_path.iterdir()) == ["merchants.parquet", "transactions.parquet"]


def test_shops_active_on_counts_distinct_shops(db: str, tmp_path: Path) -> None:
    with psycopg.connect(db) as conn:
        sync.pull(conn, tmp_path, LIVE, DAY)

    assert sync.shops_active_on(tmp_path, date(2026, 12, 21)) == 1
    assert sync.shops_active_on(tmp_path, DAY) == 2
    assert sync.shops_active_on(tmp_path, date(2026, 12, 22)) == 0


# --- apply_changes: refresh only the rows that changed -------------------------------------------------------

def local_rows(cache: Path) -> list[tuple]:
    return sorted(read(cache, sync.TRANSACTIONS))


def full_copy(db: str, tmp_path: Path, name: str) -> list[tuple]:
    with psycopg.connect(db) as conn:
        sync.pull(conn, tmp_path / name, LIVE, DAY)
    return local_rows(tmp_path / name)


def pulled(db: str, tmp_path: Path) -> Path:
    cache = tmp_path / "cache"
    with psycopg.connect(db) as conn:
        sync.pull(conn, cache, LIVE, DAY)
    return cache


def apply(db: str, cache: Path, ids: set[int]) -> sync.SyncReport:
    with psycopg.connect(db) as conn:
        return sync.apply_changes(conn, cache, ids, LIVE, DAY)


def test_an_edited_row_is_refreshed_and_the_copy_equals_a_full_pull(db: str, tmp_path: Path) -> None:
    cache = pulled(db, tmp_path)
    with psycopg.connect(db, autocommit=True) as conn:
        conn.execute("update payments set amount_inr = 9999 where txn_id = 1")

    apply(db, cache, {1})

    assert local_rows(cache) == full_copy(db, tmp_path, "fresh")


def test_a_new_row_appears(db: str, tmp_path: Path) -> None:
    cache = pulled(db, tmp_path)
    with psycopg.connect(db, autocommit=True) as conn:
        new_id = conn.execute("""insert into payments (merchant_id, ts, amount_inr, payer_id, status)
            values ('A-0056', '2026-12-20 12:00+05:30', 77, 5, 'SUCCESS') returning txn_id""").fetchone()[0]

    report = apply(db, cache, {new_id})

    assert report.rows == 5
    assert local_rows(cache) == full_copy(db, tmp_path, "fresh")


def test_a_deleted_row_disappears(db: str, tmp_path: Path) -> None:
    cache = pulled(db, tmp_path)
    with psycopg.connect(db, autocommit=True) as conn:
        conn.execute("delete from payments where txn_id = 2")

    apply(db, cache, {2})

    assert 2 not in {row[0] for row in local_rows(cache)}
    assert local_rows(cache) == full_copy(db, tmp_path, "fresh")


def test_a_row_moved_to_a_shop_that_is_not_live_disappears(db: str, tmp_path: Path) -> None:
    cache = pulled(db, tmp_path)
    with psycopg.connect(db, autocommit=True) as conn:
        conn.execute("update payments set merchant_id = 'A-9999' where txn_id = 1")

    apply(db, cache, {1})

    assert 1 not in {row[0] for row in local_rows(cache)}


def test_rows_that_did_not_change_are_left_as_they_were(db: str, tmp_path: Path) -> None:
    cache = pulled(db, tmp_path)
    before = {row[0]: row for row in local_rows(cache)}
    with psycopg.connect(db, autocommit=True) as conn:
        conn.execute("update payments set amount_inr = 9999 where txn_id = 1")

    apply(db, cache, {1})

    after = {row[0]: row for row in local_rows(cache)}
    assert {k: v for k, v in after.items() if k != 1} == {k: v for k, v in before.items() if k != 1}


def test_apply_changes_reports_held_rows_like_a_full_pull(db: str, tmp_path: Path) -> None:
    cache = pulled(db, tmp_path)
    with psycopg.connect(db, autocommit=True) as conn:
        conn.execute("update payments set amount_inr = 9999 where txn_id = 3")

    report = apply(db, cache, {3})

    assert report.held_rows == 2   # txn 3 and 4 are dated after the pinned day


def test_apply_changes_needs_a_local_copy_to_start_from(db: str, tmp_path: Path) -> None:
    with pytest.raises(sync.SyncError, match="no local copy"):
        apply(db, tmp_path / "empty", {1})


def test_an_empty_change_set_leaves_the_copy_alone(db: str, tmp_path: Path) -> None:
    cache = pulled(db, tmp_path)
    before = local_rows(cache)

    apply(db, cache, set())

    assert local_rows(cache) == before
