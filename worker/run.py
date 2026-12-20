"""The live worker: notice a changed payment in Supabase, recompute the 3 shops, publish the changed rows.

    ./.venv/bin/python -m worker.run --once                # one cycle, then exit
    ./.venv/bin/python -m worker.run --watch               # poll every WORKER_POLL_S seconds (default 10)
    ./.venv/bin/python -m worker.run --once --dry-run      # recompute and show the diff, write nothing
    ./.venv/bin/python -m worker.run --check-parity        # does live data reproduce the saved baseline?
    ./.venv/bin/python -m worker.run --once --advance-day  # also move the pinned data_through one day on

A cycle is: fingerprint the live shops' payments; if nothing changed, stop. Otherwise copy them to local
parquet, advance the pinned day if enough shops have paid on the next one, run the existing pipeline (with the
frozen peer numbers and the LLM text layer), and publish only the rows that changed. One JSON line per cycle
goes to data/cache/runs.log. A failing cycle is logged and retried on the next poll; the dashboard keeps its
last rows.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg

from worker import guards, listen, parity, publish, scope, stage2, state, sync
from worker.config import ConfigError, Settings, load_settings

# isort: split
# stage2 (imported above) puts pipeline/ on sys.path, which the pipeline's own imports rely on.
from pipeline import llm_text, peer_reference  # noqa: E402

LOG = logging.getLogger("worker")
ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "cache"
BASELINE = ROOT / "tests" / "fixtures" / "baseline_dataset_A_3shops.json"
CONNECT_TIMEOUT_S = 15
RECONCILE_S = 60.0   # with push wake-ups: after this long without news, check the database anyway


@dataclass(frozen=True)
class Paths:
    cache_dir: Path    # the local copy of the live shops' payments (parquet)
    state_file: Path   # the pinned data_through
    text_cache: Path   # accepted LLM text
    run_log: Path      # one JSON line per cycle

    @classmethod
    def default(cls) -> Paths:
        return cls(CACHE / "live", CACHE / "state.json", CACHE / "worker.duckdb", CACHE / "runs.log")


@dataclass(frozen=True)
class Options:
    advance_day: bool = False
    dry_run: bool = False


@dataclass(frozen=True)
class CycleOutcome:
    fingerprint: sync.Fingerprint | None
    ran: bool
    record: dict[str, Any] | None = None


def append_log(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _next_day_due(cache_dir: Path, current: state.State) -> state.State:
    """Move the pinned day forward while enough shops have paid on the day after it."""
    while True:
        following = current.data_through + timedelta(days=1)
        moved = state.advance_if_due(current, sync.shops_active_on(cache_dir, following))
        if moved == current:
            return current
        current = moved


def _advance(cache_dir: Path, current: state.State, options: Options) -> state.State:
    start = state.advance_if_due(current, 0, force=True) if options.advance_day else current
    return _next_day_due(cache_dir, start)


def _changed_shops(head: sync.Fingerprint, last: sync.Fingerprint | None) -> frozenset[str] | None:
    """Shops whose payments differ from the previous poll; None means "all of them" (first cycle)."""
    if last is None:
        return None
    before = {row[0]: row[1:] for row in last}
    return frozenset(row[0] for row in head if before.get(row[0]) != row[1:])


def _only(payload: dict[str, Any], shops: frozenset[str] | None) -> dict[str, Any]:
    """A copy of `payload` holding just `shops` (all of them when None)."""
    if shops is None:
        return payload
    return {**payload, "stores": [s for s in payload["stores"] if s["store_id"] in shops]}


def _build(settings: Settings, paths: Paths, day: date) -> tuple[dict[str, Any], llm_text.LlmReport]:
    rewriter = llm_text.build_rewriter(settings, str(paths.text_cache), scope.LIVE_STORES)
    try:
        return stage2.build_payload(rewriter, raw_dir=paths.cache_dir, data_through=day,
                                    peer_ref=peer_reference.load())
    finally:
        rewriter.close()


def _record(rows: int, held: int, day: date, report: llm_text.LlmReport, published: publish.PublishReport,
            options: Options, started: float) -> dict[str, Any]:
    return {
        "ts": _now(), "rows": rows, "held_rows": held, "data_through": day.isoformat(),
        "shops": list(published.stores), "written": published.totals(), "dry_run": options.dry_run,
        "llm": {"calls": report.calls, "accepted": report.accepted, "cache_hits": report.cache_hits,
                "fallbacks": len(report.fallbacks), "errors": len(report.errors)},
        "seconds": round(time.monotonic() - started, 2), "error": None,
    }


def run_cycle(conn: psycopg.Connection, settings: Settings, paths: Paths, last: sync.Fingerprint | None,
              options: Options, wake: listen.Change | None = None) -> CycleOutcome:
    """One cycle. `wake` (the database's push notification) names the rows that changed, so only those are
    refreshed. Without it, or when it cannot name its rows, the live shops' fingerprint says what changed."""
    if _can_refresh_rows(paths, wake):
        return _wake_cycle(conn, settings, paths, last, options, wake)  # type: ignore[arg-type]  # not None here
    return _full_cycle(conn, settings, paths, last, options)


def _can_refresh_rows(paths: Paths, wake: listen.Change | None) -> bool:
    return (wake is not None and wake.shops is not None and wake.txn_ids is not None
            and (paths.cache_dir / sync.TRANSACTIONS).exists())


def _wake_cycle(conn: psycopg.Connection, settings: Settings, paths: Paths, last: sync.Fingerprint | None,
                options: Options, wake: listen.Change) -> CycleOutcome:
    """Refresh just the named rows and republish just their shops. The fingerprint is left as it was, so the
    next full check still sees that these shops moved on (and finds nothing new to write)."""
    shops = (wake.shops or frozenset()) & scope.LIVE_STORES
    if not shops:
        return CycleOutcome(last, ran=False)
    started = time.monotonic()
    current = state.load(paths.state_file)
    pulled = sync.apply_changes(conn, paths.cache_dir, wake.txn_ids or (), sorted(scope.LIVE_STORES),
                                current.data_through)
    conn.commit()
    return _recompute_and_publish(conn, settings, paths, options, started, pulled, current, shops, last)


def _full_cycle(conn: psycopg.Connection, settings: Settings, paths: Paths, last: sync.Fingerprint | None,
                options: Options) -> CycleOutcome:
    """Nothing when the fingerprint equals `last`, otherwise copy all the live shops and recompute."""
    ids = sorted(scope.LIVE_STORES)
    head = sync.fingerprint(conn, ids)
    conn.commit()
    if head == last:
        return CycleOutcome(head, ran=False)
    started = time.monotonic()
    current = state.load(paths.state_file)
    pulled = sync.pull(conn, paths.cache_dir, ids, current.data_through)
    conn.commit()
    return _recompute_and_publish(conn, settings, paths, options, started, pulled, current,
                                  _changed_shops(head, last), head)


def _recompute_and_publish(conn: psycopg.Connection, settings: Settings, paths: Paths, options: Options,
                           started: float, pulled: sync.SyncReport, current: state.State,
                           changed: frozenset[str] | None, head: sync.Fingerprint | None) -> CycleOutcome:
    """Advance the day if due, rebuild numbers and text together, publish the `changed` shops (None: all)."""
    pinned = _advance(paths.cache_dir, current, options)
    payload, llm_report = _build(settings, paths, pinned.data_through)
    shops = None if pinned != current else changed  # a new day changes every shop
    published = publish.publish(_only(payload, shops), conn, dry_run=options.dry_run)
    if pinned != current and not options.dry_run:
        state.save(pinned, paths.state_file)
    held = sync.held_rows(paths.cache_dir, pinned.data_through)
    record = _record(pulled.rows, held, pinned.data_through, llm_report, published, options, started)
    append_log(paths.run_log, record)
    LOG.info("%s %s for %s (rows %d, held %d, model calls %d)",
             "would publish" if options.dry_run else "published", published.totals(), pinned.data_through,
             pulled.rows, held, llm_report.calls)
    return CycleOutcome(head, ran=True, record=record)


def watch(cycle: Callable[[sync.Fingerprint | None, listen.Change | None], CycleOutcome], settings: Settings,
          paths: Paths, interval: float, sleep: Callable[[float], None] = time.sleep,
          max_cycles: int | None = None, wait: Callable[[], listen.Change | None] | None = None) -> None:
    """Run `cycle` forever (or `max_cycles` times). A failing cycle is logged and retried after `interval`.

    The first cycle checks everything. After that, `wait` (if given) blocks until the database says a payment
    changed and returns what changed, or None after a quiet spell (check everything). Without `wait` the loop
    sleeps `interval` between polls. A cycle that failed, or a lost connection, is followed by a full check,
    so a change is never silently dropped.
    """
    last: sync.Fingerprint | None = None
    wake: listen.Change | None = None
    done = 0
    while max_cycles is None or done < max_cycles:
        failed = False
        try:
            last = cycle(last, wake).fingerprint
        except Exception as exc:  # noqa: BLE001 - one bad cycle must not stop the loop; it is logged
            message = guards.redact(f"{type(exc).__name__}: {exc}", settings.secrets())
            LOG.error("cycle failed, will retry: %s", message)
            append_log(paths.run_log, {"ts": _now(), "error": message})
            failed = True
        done += 1
        if max_cycles is not None and done >= max_cycles:
            break
        wake = _next_wake(wait, sleep, interval, failed)


def _next_wake(wait: Callable[[], listen.Change | None] | None, sleep: Callable[[float], None],
               interval: float, retry: bool) -> listen.Change | None:
    if wait is None or retry:
        sleep(interval)
        return None
    try:
        return wait()
    except listen.ListenerLost as exc:
        LOG.warning("lost the connection that listens for payment changes (%s); checking everything", exc)
        sleep(interval)
        return None


class Session:
    """One long-lived database connection for the watch loop, opened again after any failure."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._conn: psycopg.Connection | None = None

    def connection(self) -> psycopg.Connection:
        if self._conn is None or self._conn.closed:
            self._conn = _connect(self._settings)
        return self._conn

    def drop(self) -> None:
        conn, self._conn = self._conn, None
        if conn is not None:
            try:
                conn.close()
            except psycopg.Error:
                LOG.debug("database connection was already closed")


def _connect(settings: Settings) -> psycopg.Connection:
    return psycopg.connect(settings.database_url, connect_timeout=CONNECT_TIMEOUT_S,
                           **guards.connect_options(settings.database_url))


def check_parity(settings: Settings) -> list[str]:
    """Pull the live payments, run the pipeline with template text only, compare with the saved baseline."""
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    day = date.fromisoformat(baseline["meta"]["data_through"])
    plain = replace(settings, llm_enabled=False)
    with tempfile.TemporaryDirectory() as tmp, _connect(settings) as conn:
        sync.pull(conn, Path(tmp), sorted(scope.LIVE_STORES), day)
        paths = Paths(Path(tmp), Path(tmp) / "state.json", Path(tmp) / "text.duckdb", Path(tmp) / "runs.log")
        payload, _ = _build(plain, paths, day)
    return parity.differences(payload, baseline)


def _once(settings: Settings, paths: Paths, options: Options) -> int:
    try:
        with _connect(settings) as conn:
            run_cycle(conn, settings, paths, None, options)
    except (psycopg.Error, sync.SyncError, publish.PublishError, state.StateError, OSError) as exc:
        LOG.error("cycle failed: %s", guards.redact(f"{type(exc).__name__}: {exc}", settings.secrets()))
        return 1
    return 0


def _open_listener(settings: Settings) -> listen.Listener | None:
    """A listener for push notifications, or None (poll instead) when the database cannot do LISTEN here."""
    url = settings.database_url
    listener = listen.Listener(lambda: psycopg.connect(
        url, autocommit=True, connect_timeout=CONNECT_TIMEOUT_S, **guards.connect_options(url)))
    try:
        listener.wait(0.01)
    except listen.ListenerLost as exc:
        LOG.warning("push notifications are not available (%s); polling instead", guards.redact(
            str(exc), settings.secrets()))
        return None
    return listener


def _watch(settings: Settings, paths: Paths, options: Options, interval: float) -> int:
    session = Session(settings)
    listener = _open_listener(settings)

    def cycle(last: sync.Fingerprint | None, wake: listen.Change | None = None) -> CycleOutcome:
        try:
            return run_cycle(session.connection(), settings, paths, last, options, wake)
        except Exception:
            session.drop()   # the next cycle starts on a fresh connection
            raise

    wait = None if listener is None else (lambda: listener.wait(RECONCILE_S))
    how = f"for pushed changes (full check every {RECONCILE_S:g}s)" if listener else f"every {interval:g}s"
    LOG.info("watching %s; pinned day %s. Ctrl-C to stop.", how, state.load(paths.state_file).data_through)
    try:
        watch(cycle, settings, paths, interval, wait=wait)
    except KeyboardInterrupt:
        LOG.info("stopped")
    finally:
        session.drop()
        if listener is not None:
            listener.close()
    return 0


def _parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Live worker for the three Kirana Insights shops")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--once", action="store_true", help="run one cycle and exit")
    mode.add_argument("--watch", action="store_true", help="poll for changed payments until stopped")
    mode.add_argument("--check-parity", action="store_true", help="compare the live output with the baseline")
    parser.add_argument("--interval", type=float, help="seconds between polls (default WORKER_POLL_S or 10)")
    parser.add_argument("--advance-day", action="store_true", help="also move the pinned day one day on")
    parser.add_argument("--dry-run", action="store_true", help="recompute and show the diff; write nothing")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    try:
        settings = load_settings(os.environ, require_database=True)
        guards.require_project(settings.database_url, settings.project_ref)
    except (ConfigError, guards.WrongProjectError) as exc:
        LOG.error("refused: %s", exc)
        return 1
    paths, options = Paths.default(), Options(args.advance_day, args.dry_run)
    if args.check_parity:
        found = check_parity(settings)
        LOG.info("parity: %s", "identical to the baseline" if not found else "; ".join(found))
        return 1 if found else 0
    if args.once:
        return _once(settings, paths, options)
    return _watch(settings, paths, options, args.interval or settings.poll_interval_s)


if __name__ == "__main__":
    raise SystemExit(main())
