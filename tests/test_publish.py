"""Publisher: payload -> 7 result tables, touching only rows that changed (runs on a throwaway local Postgres)."""
from __future__ import annotations

import copy
import queue
import socket
import threading
import time
from pathlib import Path
from typing import Any

import psycopg
import psycopg.conninfo
import pytest

from tests.guardrails.repo_files import ROOT
from worker import publish

RESULT_TABLES = ("stores", "store_kpis", "store_hourly", "store_daily", "store_peer", "store_outlook", "insights")


def count(dsn: str, table: str) -> int:
    with psycopg.connect(dsn) as conn:
        return conn.execute(f"select count(*) from {table}").fetchone()[0]  # noqa: S608 - fixed table names


def row_versions(dsn: str) -> dict[str, list[tuple]]:
    """xmin of every row: it changes whenever Postgres writes a new row version (what wakes Realtime)."""
    with psycopg.connect(dsn) as conn:
        return {t: conn.execute(f"select xmin::text, ctid::text from {t} order by 1, 2").fetchall()  # noqa: S608
                for t in RESULT_TABLES}


def publish_to(dsn: str, payload: dict[str, Any], dry_run: bool = False) -> publish.PublishReport:
    with psycopg.connect(dsn) as conn:
        return publish.publish(payload, conn, dry_run=dry_run)


def test_first_publish_writes_every_row(pg_db: str, baseline: dict[str, Any]) -> None:
    report = publish_to(pg_db, baseline)

    expected_insights = sum(len(s["insights"]) for s in baseline["stores"])
    assert count(pg_db, "stores") == 3
    assert count(pg_db, "store_hourly") == 72
    assert count(pg_db, "store_daily") == 84
    assert count(pg_db, "insights") == expected_insights
    assert report.totals()["inserted"] == sum(count(pg_db, t) for t in RESULT_TABLES)
    assert report.totals()["updated"] == report.totals()["deleted"] == 0


def test_second_identical_publish_writes_nothing_at_all(pg_db: str, baseline: dict[str, Any]) -> None:
    publish_to(pg_db, baseline)
    before = row_versions(pg_db)

    report = publish_to(pg_db, copy.deepcopy(baseline))

    assert report.totals() == {"inserted": 0, "updated": 0, "deleted": 0, "unchanged": report.totals()["unchanged"]}
    assert report.totals()["unchanged"] > 0
    assert row_versions(pg_db) == before, "an identical publish must not create new row versions"


def test_one_changed_number_updates_exactly_one_row(pg_db: str, baseline: dict[str, Any]) -> None:
    publish_to(pg_db, baseline)
    changed = copy.deepcopy(baseline)
    changed["stores"][0]["kpis"]["sales_7d_inr"] += 100

    report = publish_to(pg_db, changed)

    assert report.totals()["updated"] == 1
    assert report.tables["store_kpis"].updated == 1
    assert report.totals()["inserted"] == report.totals()["deleted"] == 0


def test_a_card_that_no_longer_applies_is_deleted(pg_db: str, baseline: dict[str, Any]) -> None:
    publish_to(pg_db, baseline)
    changed = copy.deepcopy(baseline)
    dropped = changed["stores"][0]["insights"].pop()

    report = publish_to(pg_db, changed)

    assert report.tables["insights"].deleted == 1
    with psycopg.connect(pg_db) as conn:
        left = conn.execute("select count(*) from insights where insight_id = %s", (dropped["insight_id"],))
        assert left.fetchone()[0] == 0


def test_cards_are_stored_with_rank_in_payload_order(pg_db: str, baseline: dict[str, Any]) -> None:
    publish_to(pg_db, baseline)
    first = baseline["stores"][0]

    with psycopg.connect(pg_db) as conn:
        rows = conn.execute("select insight_id from insights where store_id = %s order by rank",
                            (first["store_id"],)).fetchall()
    assert [r[0] for r in rows] == [i["insight_id"] for i in first["insights"]]


def test_featured_label_and_unmanaged_columns_are_never_touched(pg_db: str, baseline: dict[str, Any]) -> None:
    publish_to(pg_db, baseline)
    sid = baseline["stores"][0]["store_id"]
    with psycopg.connect(pg_db, autocommit=True) as conn:
        conn.execute("update stores set featured_label = 'Rush hours', city = 'Chennai', is_holdout = true "
                     "where store_id = %s", (sid,))
    changed = copy.deepcopy(baseline)
    changed["stores"][0]["name"] = "Renamed Shop"

    publish_to(pg_db, changed)

    with psycopg.connect(pg_db) as conn:
        row = conn.execute("select name, featured_label, city, is_holdout from stores where store_id = %s",
                           (sid,)).fetchone()
    assert row == ("Renamed Shop", "Rush hours", "Chennai", True)


def test_daily_window_that_moves_forward_deletes_the_dropped_day(pg_db: str, baseline: dict[str, Any]) -> None:
    publish_to(pg_db, baseline)
    moved = copy.deepcopy(baseline)
    days = moved["stores"][0]["charts"]["daily_28d"]
    days.pop(0)
    days.append({"date": "2026-12-21", "sales_inr": 1000, "baseline_inr": 900})

    report = publish_to(pg_db, moved)

    assert report.tables["store_daily"].deleted == 1
    assert report.tables["store_daily"].inserted == 1
    assert count(pg_db, "store_daily") == 84


def test_dry_run_reports_the_diff_but_writes_nothing(pg_db: str, baseline: dict[str, Any]) -> None:
    report = publish_to(pg_db, baseline, dry_run=True)

    assert report.totals()["inserted"] > 0
    assert all(count(pg_db, t) == 0 for t in RESULT_TABLES)


def test_a_bad_shop_rolls_back_only_itself(pg_db: str, baseline: dict[str, Any]) -> None:
    broken = copy.deepcopy(baseline)
    broken["stores"][1]["size_band"] = "gigantic"  # violates the table's check constraint
    bad_id = broken["stores"][1]["store_id"]

    with pytest.raises(publish.PublishError, match=bad_id):
        publish_to(pg_db, broken)

    with psycopg.connect(pg_db) as conn:
        good = conn.execute("select count(*) from store_kpis where store_id = %s",
                            (broken["stores"][0]["store_id"],)).fetchone()[0]
        bad = {t: conn.execute(f"select count(*) from {t} where store_id = %s", (bad_id,)).fetchone()[0]  # noqa: S608
               for t in RESULT_TABLES}
    assert good == 1, "shops published before the failure stay committed"
    assert not any(bad.values()), f"nothing of the failed shop may remain: {bad}"


def test_flatten_gives_one_row_per_hour_and_day(baseline: dict[str, Any]) -> None:
    rows = publish.flatten_store(baseline["stores"][0], baseline["meta"])

    assert len(rows["store_hourly"]) == 24
    assert len(rows["store_daily"]) == 28
    assert [r[1] for r in rows["store_hourly"] if r[3]] == baseline["stores"][0]["charts"]["rush_hours"]
    assert len(rows["stores"]) == len(rows["store_kpis"]) == len(rows["store_peer"]) == len(rows["store_outlook"]) == 1


def test_missing_peer_or_outlook_block_is_skipped_not_fatal(baseline: dict[str, Any]) -> None:
    store = copy.deepcopy(baseline["stores"][0])
    store.pop("peer")
    store["outlook"] = None

    rows = publish.flatten_store(store, baseline["meta"])

    assert rows["store_peer"] == [] and rows["store_outlook"] == []


def test_the_publisher_never_lists_featured_label_as_a_written_column() -> None:
    columns = {c for spec in publish.TABLES for c in spec.columns}
    source = (ROOT / "worker" / "publish.py").read_text()
    assert "featured_label" not in columns
    assert "featured_label =" not in source, "no statement may assign featured_label"


def test_cli_refuses_a_database_of_another_project_and_never_logs_the_password(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    other = "postgresql://postgres.otherproject:changeme-pw@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    monkeypatch.setenv("DATABASE_URL", other)
    monkeypatch.setenv("SUPABASE_PROJECT_REF", "dabtuegtunxzbuwxmuyf")
    fixture = ROOT / "tests" / "fixtures" / "baseline_dataset_A_3shops.json"

    with caplog.at_level("INFO"):
        code = publish.main(["--payload", str(fixture), "--dry-run"])

    assert code == 1
    assert "changeme-pw" not in caplog.text
    assert "Refusing to connect" in caplog.text


@pytest.mark.parametrize("body", ["{not json", "[]", '{"stores": [{"nope": 1}]}'])
def test_cli_returns_1_with_a_log_line_for_an_unusable_payload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, body: str
) -> None:
    payload = tmp_path / "payload.json"
    payload.write_text(body)
    monkeypatch.setenv("DATABASE_URL", "postgresql://postgres@127.0.0.1:1/none")
    monkeypatch.setenv("SUPABASE_PROJECT_REF", "dabtuegtunxzbuwxmuyf")

    with caplog.at_level("INFO"):
        code = publish.main(["--payload", str(payload), "--dry-run"])

    assert code == 1
    assert "publish failed" in caplog.text


# ---- what a payload without a block, or with an empty list, does to the stored rows -------------------------

def only_store_rows(dsn: str, table: str, store_id: str) -> int:
    with psycopg.connect(dsn) as conn:
        return conn.execute(f"select count(*) from {table} where store_id = %s", (store_id,)).fetchone()[0]  # noqa: S608


def test_an_empty_daily_list_is_a_pipeline_glitch_and_never_wipes_the_history(
    pg_db: str, baseline: dict[str, Any]
) -> None:
    publish_to(pg_db, baseline)
    glitch = copy.deepcopy(baseline)
    sid = glitch["stores"][0]["store_id"]
    glitch["stores"][0]["charts"]["daily_28d"] = []

    publish_to(pg_db, glitch)

    assert only_store_rows(pg_db, "store_daily", sid) == 28


def test_a_store_that_loses_every_card_has_its_insights_removed(pg_db: str, baseline: dict[str, Any]) -> None:
    publish_to(pg_db, baseline)
    quiet = copy.deepcopy(baseline)
    sid = quiet["stores"][0]["store_id"]
    quiet["stores"][0]["insights"] = []

    publish_to(pg_db, quiet)

    assert only_store_rows(pg_db, "insights", sid) == 0


@pytest.mark.parametrize("block,table", [("peer", "store_peer"), ("outlook", "store_outlook"),
                                         ("kpis", "store_kpis")])
def test_a_block_missing_from_the_payload_removes_its_stale_row(
    pg_db: str, baseline: dict[str, Any], block: str, table: str
) -> None:
    publish_to(pg_db, baseline)
    changed = copy.deepcopy(baseline)
    sid = changed["stores"][0]["store_id"]
    changed["stores"][0][block] = None

    publish_to(pg_db, changed)

    assert only_store_rows(pg_db, table, sid) == 0
    assert only_store_rows(pg_db, table, baseline["stores"][1]["store_id"]) == 1, "other shops are untouched"


def test_trailing_hours_that_the_payload_no_longer_has_are_removed(pg_db: str, baseline: dict[str, Any]) -> None:
    publish_to(pg_db, baseline)
    shorter = copy.deepcopy(baseline)
    sid = shorter["stores"][0]["store_id"]
    shorter["stores"][0]["charts"]["hourly_share_pct"] = shorter["stores"][0]["charts"]["hourly_share_pct"][:20]

    publish_to(pg_db, shorter)

    assert only_store_rows(pg_db, "store_hourly", sid) == 20


class SlowLink:
    """A TCP proxy in front of Postgres that delays every chunk by `one_way` seconds, like a distant server."""

    def __init__(self, host: str, port: int, one_way: float) -> None:
        self._target, self._delay = (host, port), one_way
        self._server = socket.socket()
        self._server.bind(("127.0.0.1", 0))
        self._server.listen(4)
        self.port = self._server.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self) -> None:
        while True:
            try:
                client, _ = self._server.accept()
            except OSError:
                return
            upstream = socket.create_connection(self._target)
            for source, sink in ((client, upstream), (upstream, client)):
                chunks: queue.Queue = queue.Queue()
                threading.Thread(target=self._read, args=(source, chunks), daemon=True).start()
                threading.Thread(target=self._deliver, args=(sink, chunks), daemon=True).start()

    @staticmethod
    def _read(source: socket.socket, chunks: queue.Queue) -> None:
        try:
            while data := source.recv(65536):
                chunks.put((time.monotonic(), data))
        except OSError:
            pass
        chunks.put((time.monotonic(), None))

    def _deliver(self, sink: socket.socket, chunks: queue.Queue) -> None:
        while True:
            arrived, data = chunks.get()
            time.sleep(max(0.0, arrived + self._delay - time.monotonic()))
            if data is None:
                sink.close()
                return
            try:
                sink.sendall(data)
            except OSError:
                return

    def close(self) -> None:
        self._server.close()


def test_publishing_three_shops_over_a_slow_link_takes_a_handful_of_round_trips(
    pg_db: str, baseline: dict[str, Any]
) -> None:
    one_way = 0.05   # a 100 ms round trip; the old writer needed about 16 of them per shop, so about 5 s
    info = psycopg.conninfo.conninfo_to_dict(pg_db)
    link = SlowLink(info["host"], int(info["port"]), one_way)
    try:
        via_link = psycopg.conninfo.make_conninfo(pg_db, host="127.0.0.1", port=link.port)
        with psycopg.connect(via_link) as conn:
            conn.execute("select 1")
            started = time.monotonic()

            report = publish.publish(baseline, conn)
            elapsed = time.monotonic() - started
    finally:
        link.close()

    assert report.totals()["inserted"] > 0
    assert elapsed < 2.0, f"{elapsed:.1f}s for 3 shops at 100 ms per round trip"


def test_a_failing_shop_leaves_the_connection_usable_for_the_next_publish(
    pg_db: str, baseline: dict[str, Any]
) -> None:
    broken = copy.deepcopy(baseline)
    broken["stores"][1]["size_band"] = "gigantic"  # violates the table's check constraint
    with psycopg.connect(pg_db) as conn:
        with pytest.raises(publish.PublishError):
            publish.publish(broken, conn)

        report = publish.publish(baseline, conn)   # the same connection works again

    assert report.totals()["inserted"] > 0
