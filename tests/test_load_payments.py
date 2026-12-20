"""db/load_payments.py: the one-time load of the live shops' raw payments into Supabase `payments`.

It must never overwrite rows someone already edited, never load another project, and be all-or-nothing.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import duckdb
import psycopg
import pytest

from tests.guardrails.repo_files import ROOT

REF = "dabtuegtunxzbuwxmuyf"
OTHER = "postgresql://postgres.otherproject:changeme-pw@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
LIVE = ["A-0040", "A-0056", "A-0301"]


def load_module() -> Any:
    spec = importlib.util.spec_from_file_location("load_payments", ROOT / "db" / "load_payments.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_parquet(folder: Path, rows: str) -> Path:
    """`rows` is a SQL VALUES list: (txn_id, merchant_id, 'YYYY-MM-DD HH:MM:SS', amount, payer, bank, status, why)."""
    con = duckdb.connect()
    con.execute(f"""create table t as select * from (values {rows})
        v(txn_id, merchant_id, ts, amount_inr, payer_id, payer_bank, status, failure_reason)""")
    con.execute("""create table transactions as select cast(txn_id as bigint) txn_id, merchant_id,
        cast(ts as timestamp) ts, cast(amount_inr as integer) amount_inr, cast(payer_id as bigint) payer_id,
        payer_bank, status, failure_reason from t""")
    folder.mkdir(parents=True, exist_ok=True)
    con.execute(f"copy transactions to '{(folder / 'transactions.parquet').as_posix()}' (format parquet)")
    con.close()
    return folder


ROWS = """(10, 'A-0040', '2026-12-20 23:50:00', 120, 1, 'HDFC', 'SUCCESS', null),
          (11, 'A-0056', '2026-12-20 09:05:00', 80, 2, 'SBI', 'FAILED', 'BANK_SERVER_DOWN'),
          (12, 'A-0301', '2026-12-19 18:30:00', 400, 3, 'ICICI', 'SUCCESS', null),
          (13, 'A-0999', '2026-12-19 18:30:00', 999, 4, 'ICICI', 'SUCCESS', null)"""


@pytest.fixture
def raw(tmp_path: Path) -> Path:
    return write_parquet(tmp_path / "raw", ROWS)


def add_stores(dsn: str, ids: list[str]) -> None:
    with psycopg.connect(dsn, autocommit=True) as conn:
        for sid in ids:
            conn.execute("insert into stores (store_id, name, dataset_id) values (%s, %s, 'A')", (sid, sid))


def scalar(dsn: str, query: str) -> Any:
    with psycopg.connect(dsn) as conn:
        return conn.execute(query).fetchone()[0]


def test_loads_only_the_live_shops_rows(pg_db: str, raw: Path) -> None:
    add_stores(pg_db, LIVE)
    module = load_module()

    with psycopg.connect(pg_db) as conn:
        loaded = module.load(conn, module.read_rows(raw, LIVE), LIVE)

    assert loaded == 3
    assert scalar(pg_db, "select count(*) from payments where merchant_id = 'A-0999'") == 0


def test_timestamps_are_stored_as_indian_time(pg_db: str, raw: Path) -> None:
    add_stores(pg_db, LIVE)
    module = load_module()

    with psycopg.connect(pg_db) as conn:
        module.load(conn, module.read_rows(raw, LIVE), LIVE)

    late = scalar(pg_db, "select (ts at time zone 'Asia/Kolkata')::text from payments where txn_id = 10")
    assert late == "2026-12-20 23:50:00"


def test_hand_added_rows_get_ids_after_the_loaded_ones(pg_db: str, raw: Path) -> None:
    add_stores(pg_db, LIVE)
    module = load_module()
    with psycopg.connect(pg_db) as conn:
        module.load(conn, module.read_rows(raw, LIVE), LIVE)

    with psycopg.connect(pg_db, autocommit=True) as conn:
        new_id = conn.execute("""insert into payments (merchant_id, ts, amount_inr, payer_id, status)
            values ('A-0040', now(), 50, 9, 'SUCCESS') returning txn_id""").fetchone()[0]

    assert new_id == 13  # the largest loaded txn_id among the live shops is 12


def test_refuses_to_load_into_a_table_that_already_has_rows(pg_db: str, raw: Path) -> None:
    add_stores(pg_db, LIVE)
    module = load_module()
    with psycopg.connect(pg_db) as conn:
        module.load(conn, module.read_rows(raw, LIVE), LIVE)

    with psycopg.connect(pg_db) as conn, pytest.raises(module.LoadError, match="already has"):
        module.load(conn, module.read_rows(raw, LIVE), LIVE)

    assert scalar(pg_db, "select count(*) from payments") == 3


def test_refuses_when_a_live_shop_is_missing_from_stores(pg_db: str, raw: Path) -> None:
    add_stores(pg_db, ["A-0040", "A-0056"])
    module = load_module()

    with psycopg.connect(pg_db) as conn, pytest.raises(module.LoadError, match="A-0301"):
        module.load(conn, module.read_rows(raw, LIVE), LIVE)

    assert scalar(pg_db, "select count(*) from payments") == 0


def test_a_failure_part_way_loads_nothing(pg_db: str, tmp_path: Path) -> None:
    add_stores(pg_db, LIVE)
    duplicated = write_parquet(tmp_path / "dup", """(9, 'A-0301', '2026-12-20 10:00:00', 60, 5, 'HDFC', 'SUCCESS', null),
        (10, 'A-0040', '2026-12-20 10:00:00', 120, 1, 'HDFC', 'SUCCESS', null),
        (10, 'A-0056', '2026-12-20 10:00:00', 80, 2, 'SBI', 'SUCCESS', null)""")
    module = load_module()

    with psycopg.connect(pg_db) as conn, pytest.raises(psycopg.Error):
        module.load(conn, module.read_rows(duplicated, LIVE), LIVE)

    assert scalar(pg_db, "select count(*) from payments") == 0


def test_a_missing_shop_in_the_parquet_is_an_error(raw: Path) -> None:
    module = load_module()

    with pytest.raises(module.LoadError, match="A-0777"):
        module.read_rows(raw, [*LIVE, "A-0777"])


def test_a_url_for_another_project_is_refused_before_any_data_is_read(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    module = load_module()
    monkeypatch.setenv("DATABASE_URL", OTHER)
    monkeypatch.setenv("SUPABASE_PROJECT_REF", REF)
    monkeypatch.setattr(module, "read_rows", lambda *a: pytest.fail("data was read before the project check"))

    code = module.main([])

    assert code == 1
    assert "changeme-pw" not in capsys.readouterr().err


def test_a_dry_run_loads_nothing(pg_db: str, raw: Path) -> None:
    add_stores(pg_db, LIVE)
    module = load_module()

    with psycopg.connect(pg_db) as conn:
        loaded = module.load(conn, module.read_rows(raw, LIVE), LIVE, dry_run=True)

    assert loaded == 3
    assert scalar(pg_db, "select count(*) from payments") == 0
