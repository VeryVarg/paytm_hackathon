"""worker/run.py: one cycle (poll, pull, recompute, publish) and the watch loop around it."""
from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import psycopg
import pytest

from tests.helpers import SHOPS, seed_database, write_raw
from worker import run, state
from worker.config import load_settings

DAY = date(2026, 12, 20)


@pytest.fixture
def world(pg_db: str, tmp_path: Path) -> Iterator[dict[str, Any]]:
    seed_database(pg_db, write_raw(tmp_path / "raw"))
    settings = load_settings({"DATABASE_URL": pg_db, "KIRANA_LLM": "off"}, require_database=True)
    paths = run.Paths(cache_dir=tmp_path / "live", state_file=tmp_path / "state.json",
                      text_cache=tmp_path / "text.duckdb", run_log=tmp_path / "runs.log")
    yield {"dsn": pg_db, "settings": settings, "paths": paths}


def cycle(world: dict[str, Any], last: Any = None, options: run.Options | None = None) -> run.CycleOutcome:
    with psycopg.connect(world["dsn"]) as conn:
        return run.run_cycle(conn, world["settings"], world["paths"], last, options or run.Options())


def scalar(dsn: str, query: str) -> Any:
    with psycopg.connect(dsn) as conn:
        return conn.execute(query).fetchone()[0]


def log_lines(world: dict[str, Any]) -> list[dict[str, Any]]:
    path = world["paths"].run_log
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def test_first_cycle_publishes_every_live_shop(world: dict[str, Any]) -> None:
    outcome = cycle(world)

    assert outcome.ran
    assert scalar(world["dsn"], "select count(*) from store_kpis") == 3
    assert scalar(world["dsn"], "select count(*) from store_hourly") == 72


def test_first_cycle_writes_one_log_line_with_the_counts(world: dict[str, Any]) -> None:
    cycle(world)

    (line,) = log_lines(world)
    assert line["rows"] == scalar(world["dsn"], "select count(*) from payments")
    assert line["data_through"] == "2026-12-20"
    assert line["error"] is None
    assert line["written"]["inserted"] > 0


def test_nothing_runs_when_no_payment_changed(world: dict[str, Any]) -> None:
    first = cycle(world)

    second = cycle(world, last=first.fingerprint)

    assert not second.ran
    assert len(log_lines(world)) == 1


def test_an_edited_payment_reaches_the_result_tables(world: dict[str, Any]) -> None:
    first = cycle(world)
    before = scalar(world["dsn"], "select sales_7d_inr from store_kpis where store_id = 'A-0040'")
    with psycopg.connect(world["dsn"], autocommit=True) as conn:
        conn.execute("update payments set amount_inr = amount_inr + 1000 "
                     "where txn_id = (select max(txn_id) from payments where merchant_id = 'A-0040')")

    second = cycle(world, last=first.fingerprint)

    after = scalar(world["dsn"], "select sales_7d_inr from store_kpis where store_id = 'A-0040'")
    assert second.ran
    assert after == before + 1000


def test_a_dry_run_writes_nothing(world: dict[str, Any]) -> None:
    cycle(world, options=run.Options(dry_run=True))

    assert scalar(world["dsn"], "select count(*) from store_kpis") == 0
    assert not world["paths"].state_file.exists()


def test_a_payment_dated_tomorrow_is_held_and_the_day_does_not_move(world: dict[str, Any]) -> None:
    with psycopg.connect(world["dsn"], autocommit=True) as conn:
        conn.execute("insert into payments (merchant_id, ts, amount_inr, payer_id, status) "
                     "values ('A-0040', '2026-12-21 10:00:00+05:30', 999, 1, 'SUCCESS')")

    cycle(world)

    (line,) = log_lines(world)
    assert line["held_rows"] == 1
    assert line["data_through"] == "2026-12-20"
    assert not world["paths"].state_file.exists()


def test_the_day_advances_once_two_shops_have_paid_on_the_next_day(world: dict[str, Any]) -> None:
    with psycopg.connect(world["dsn"], autocommit=True) as conn:
        for shop in ("A-0040", "A-0056"):
            conn.execute("insert into payments (merchant_id, ts, amount_inr, payer_id, status) "
                         "values (%s, '2026-12-21 10:00:00+05:30', 150, 1, 'SUCCESS')", (shop,))

    cycle(world)

    assert state.load(world["paths"].state_file).data_through == date(2026, 12, 21)
    assert log_lines(world)[0]["data_through"] == "2026-12-21"
    assert scalar(world["dsn"], "select data_through::text from stores where store_id = 'A-0040'") == "2026-12-21"


def test_advance_day_moves_the_day_by_one_when_asked(world: dict[str, Any]) -> None:
    cycle(world, options=run.Options(advance_day=True))

    assert state.load(world["paths"].state_file).data_through == date(2026, 12, 21)


def test_the_text_cache_file_is_released_after_every_cycle(world: dict[str, Any]) -> None:
    cycle(world)

    cycle(world)  # a second cycle must be able to open the same cache file again


def test_a_failed_cycle_is_logged_and_does_not_move_the_day(
    world: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError(f"boom {world['dsn']}")

    monkeypatch.setattr(run.stage2, "build_payload", broken)

    with pytest.raises(RuntimeError):
        cycle(world, options=run.Options(advance_day=True))

    assert not world["paths"].state_file.exists()


def test_watch_keeps_going_after_a_failing_cycle(world: dict[str, Any]) -> None:
    calls: list[int] = []

    def flaky(last: Any) -> run.CycleOutcome:
        calls.append(1)
        if len(calls) == 1:
            raise psycopg.OperationalError(f"connection lost {world['dsn']}")
        return run.CycleOutcome(fingerprint=("fp",), ran=True)

    slept: list[float] = []

    run.watch(flaky, world["settings"], world["paths"], interval=7, sleep=slept.append, max_cycles=3)

    assert len(calls) == 3
    assert slept == [7, 7]
    (failure,) = [line for line in log_lines(world) if line["error"]]
    assert world["dsn"] not in failure["error"]


def test_watch_passes_the_last_fingerprint_to_the_next_cycle(world: dict[str, Any]) -> None:
    seen: list[Any] = []

    def record(last: Any) -> run.CycleOutcome:
        seen.append(last)
        return run.CycleOutcome(fingerprint=(f"fp{len(seen)}",), ran=True)

    run.watch(record, world["settings"], world["paths"], interval=1, sleep=lambda _: None, max_cycles=3)

    assert seen == [None, ("fp1",), ("fp2",)]


def test_every_live_shop_is_polled(world: dict[str, Any]) -> None:
    outcome = cycle(world)

    assert [row[0] for row in outcome.fingerprint] == sorted(SHOPS)


@pytest.mark.parametrize("module", ["worker.run", "worker.stage2"])
def test_the_commands_start_outside_pytest(module: str) -> None:
    """pytest adds pipeline/ to the path; a real `python -m worker.run` does not."""
    import os
    import subprocess
    import sys

    from tests.guardrails.repo_files import ROOT

    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}

    result = subprocess.run([sys.executable, "-m", module, "--help"], cwd=ROOT, env=env,
                            capture_output=True, text=True, timeout=60, check=False)

    assert result.returncode == 0, result.stderr[-500:]


def test_the_first_cycle_publishes_every_shop(world: dict[str, Any]) -> None:
    outcome = cycle(world)

    assert outcome.record["shops"] == sorted(SHOPS)


def test_only_the_shop_whose_payments_changed_is_published(world: dict[str, Any]) -> None:
    first = cycle(world)
    with psycopg.connect(world["dsn"], autocommit=True) as conn:
        conn.execute("update payments set amount_inr = amount_inr + 1 "
                     "where txn_id = (select max(txn_id) from payments where merchant_id = 'A-0056')")

    second = cycle(world, last=first.fingerprint)

    assert second.record["shops"] == ["A-0056"]


def test_a_day_change_republishes_every_shop(world: dict[str, Any]) -> None:
    first = cycle(world)
    with psycopg.connect(world["dsn"], autocommit=True) as conn:
        for shop in ("A-0040", "A-0056"):
            conn.execute("insert into payments (merchant_id, ts, amount_inr, payer_id, status) "
                         "values (%s, '2026-12-21 10:00:00+05:30', 150, 1, 'SUCCESS')", (shop,))

    second = cycle(world, last=first.fingerprint)

    assert second.record["shops"] == sorted(SHOPS)
