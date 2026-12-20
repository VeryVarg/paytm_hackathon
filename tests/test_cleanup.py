"""db/cleanup.py: the gated, one-way removal of the shops that are no longer live.

It must be a dry run unless told otherwise twice (a flag and a phrase typed from the exact counts), must refuse
unless the worker provably reproduces the baseline, and must leave `payments` and the live shops untouched.
"""
from __future__ import annotations

import functools
import importlib.util
from typing import Any

import psycopg
import pytest

from tests.guardrails.repo_files import ROOT

REF = "dabtuegtunxzbuwxmuyf"
OTHER = "postgresql://postgres.otherproject:changeme-pw@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
LIVE = ["A-0040", "A-0056", "A-0301"]
GONE = ["A-0001", "A-0002"]
CHILD_TABLES = ["store_kpis", "store_hourly", "store_daily", "store_peer", "store_outlook", "insights"]


@functools.cache
def load_module() -> Any:
    spec = importlib.util.spec_from_file_location("cleanup", ROOT / "db" / "cleanup.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def identical() -> list[str]:
    return []


@pytest.fixture
def db(pg_db: str) -> str:
    """5 shops (3 live, 2 to remove), each with rows in every child table and planted_events; live payments."""
    with psycopg.connect(pg_db, autocommit=True) as conn:
        for sid in [*LIVE, *GONE]:
            conn.execute("insert into stores (store_id, name, dataset_id) values (%s, %s, 'A')", (sid, sid))
            conn.execute("insert into store_kpis (store_id) values (%s)", (sid,))
            conn.execute("insert into store_peer (store_id) values (%s)", (sid,))
            conn.execute("insert into store_outlook (store_id) values (%s)", (sid,))
            for hour in (1, 2):
                conn.execute("insert into store_hourly (store_id, hour) values (%s, %s)", (sid, hour))
            for day in ("2026-12-19", "2026-12-20"):
                conn.execute("insert into store_daily (store_id, day) values (%s, %s)", (sid, day))
            conn.execute("insert into insights (insight_id, store_id, rank) values (%s, %s, 1)", (f"{sid}-T5", sid))
            conn.execute("insert into planted_events (store_id) values (%s)", (sid,))
        for sid in LIVE:
            conn.execute("insert into payments (merchant_id, ts, amount_inr, payer_id, status) "
                         "values (%s, now(), 10, 1, 'SUCCESS')", (sid,))
    return pg_db


def count(dsn: str, table: str) -> int:
    with psycopg.connect(dsn) as conn:
        return conn.execute(f"select count(*) from {table}").fetchone()[0]  # noqa: S608 - fixed test table names


def table_exists(dsn: str, table: str) -> bool:
    with psycopg.connect(dsn) as conn:
        return conn.execute("select to_regclass(%s) is not null", (f"public.{table}",)).fetchone()[0]


def snapshot(dsn: str) -> dict[str, int]:
    names = ["stores", "payments", "planted_events", *CHILD_TABLES]
    return {name: count(dsn, name) for name in names}


def run_cleanup(dsn: str, **kwargs: Any) -> Any:
    module = load_module()
    options = {"execute": False, "confirm": None, "parity_check": identical, **kwargs}
    with psycopg.connect(dsn) as conn:
        return module.run(conn, LIVE, **options)


def test_the_plan_counts_exactly_what_would_go(db: str) -> None:
    plan = run_cleanup(db)

    assert plan.shops == 2
    assert plan.child_rows == {"store_kpis": 2, "store_hourly": 4, "store_daily": 4, "store_peer": 2,
                               "store_outlook": 2, "insights": 2}
    assert plan.drops == {"planted_events": 5}


def test_a_dry_run_changes_nothing(db: str) -> None:
    before = snapshot(db)

    run_cleanup(db)

    assert snapshot(db) == before
    assert table_exists(db, "planted_events")


def test_execute_without_a_phrase_is_refused_and_changes_nothing(db: str) -> None:
    module = load_module()
    before = snapshot(db)

    with pytest.raises(module.CleanupError, match="confirm"):
        run_cleanup(db, execute=True, confirm=None)

    assert snapshot(db) == before


def test_execute_with_the_wrong_phrase_is_refused_and_names_the_right_one(db: str) -> None:
    module = load_module()
    before = snapshot(db)

    with pytest.raises(module.CleanupError, match="delete 2 shops and drop planted_events"):
        run_cleanup(db, execute=True, confirm="delete 397 shops and drop planted_events")

    assert snapshot(db) == before


def test_the_right_phrase_removes_the_other_shops_and_drops_the_answer_key(db: str) -> None:
    module = load_module()
    phrase = module.confirm_phrase(run_cleanup(db))

    run_cleanup(db, execute=True, confirm=phrase)

    assert count(db, "stores") == 3
    assert [count(db, t) for t in CHILD_TABLES] == [3, 6, 6, 3, 3, 3]
    assert not table_exists(db, "planted_events")


def test_payments_and_the_live_shops_are_untouched_by_the_cleanup(db: str) -> None:
    module = load_module()
    phrase = module.confirm_phrase(run_cleanup(db))
    with psycopg.connect(db) as conn:
        live_before = conn.execute("select * from store_kpis where store_id = any(%s) order by 1", (LIVE,)).fetchall()

    run_cleanup(db, execute=True, confirm=phrase)

    with psycopg.connect(db) as conn:
        live_after = conn.execute("select * from store_kpis where store_id = any(%s) order by 1", (LIVE,)).fetchall()
    assert count(db, "payments") == 3
    assert live_after == live_before


def test_a_failing_parity_check_blocks_even_a_correct_phrase(db: str) -> None:
    module = load_module()
    phrase = module.confirm_phrase(run_cleanup(db))
    before = snapshot(db)

    with pytest.raises(module.CleanupError, match="parity"):
        run_cleanup(db, execute=True, confirm=phrase, parity_check=lambda: ["A-0040: kpis differs"])

    assert snapshot(db) == before


def test_a_dry_run_also_stops_when_parity_fails(db: str) -> None:
    module = load_module()

    with pytest.raises(module.CleanupError, match="parity"):
        run_cleanup(db, parity_check=lambda: ["meta.data_through differs"])


def test_a_missing_live_shop_blocks_the_cleanup(db: str) -> None:
    module = load_module()
    with psycopg.connect(db, autocommit=True) as conn:
        conn.execute("delete from payments where merchant_id = 'A-0301'")
        conn.execute("delete from stores where store_id = 'A-0301'")

    with pytest.raises(module.CleanupError, match="A-0301"):
        run_cleanup(db)


def test_payments_of_a_shop_that_is_not_live_block_the_cleanup(db: str) -> None:
    module = load_module()
    with psycopg.connect(db, autocommit=True) as conn:
        conn.execute("insert into payments (merchant_id, ts, amount_inr, payer_id, status) "
                     "values ('A-0001', now(), 5, 1, 'SUCCESS')")

    with pytest.raises(module.CleanupError, match="A-0001"):
        run_cleanup(db)


def test_an_unknown_extra_table_is_reported_and_never_dropped(db: str) -> None:
    with psycopg.connect(db, autocommit=True) as conn:
        conn.execute("create table scratch_notes (id int)")
    module = load_module()

    plan = run_cleanup(db)
    run_cleanup(db, execute=True, confirm=module.confirm_phrase(plan))

    assert plan.unlisted_tables == ("scratch_notes",)
    assert table_exists(db, "scratch_notes")


def test_when_the_answer_key_is_already_gone_only_shops_are_removed(db: str) -> None:
    module = load_module()
    with psycopg.connect(db, autocommit=True) as conn:
        conn.execute("drop table planted_events")

    plan = run_cleanup(db)

    assert plan.drops == {}
    assert module.confirm_phrase(plan) == "delete 2 shops"


def test_a_failed_post_condition_rolls_everything_back(db: str, monkeypatch: pytest.MonkeyPatch) -> None:
    module = load_module()
    phrase = module.confirm_phrase(run_cleanup(db))
    before = snapshot(db)

    def failing(*args: Any, **kwargs: Any) -> None:
        raise module.CleanupError("post-condition failed")

    monkeypatch.setattr(module, "_verify_after", failing)

    with pytest.raises(module.CleanupError, match="post-condition"):
        run_cleanup(db, execute=True, confirm=phrase)

    assert snapshot(db) == before
    assert table_exists(db, "planted_events")


def test_a_url_for_another_project_is_refused_before_anything_is_read(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    module = load_module()
    monkeypatch.setenv("DATABASE_URL", OTHER)
    monkeypatch.setenv("SUPABASE_PROJECT_REF", REF)
    monkeypatch.setattr(module.psycopg, "connect", lambda *a, **k: pytest.fail("connected before the check"))

    code = module.main([])

    assert code == 1
    assert "changeme-pw" not in capsys.readouterr().err
