"""Stage 2: run the existing pipeline for the live shops with LLM-written card text, optionally publish it.

    ./.venv/bin/python -m worker.stage2 --out data/cache/preview.json     # build and save, touch nothing else
    ./.venv/bin/python -m worker.stage2 --publish --dry-run               # show what would change in Supabase
    ./.venv/bin/python -m worker.stage2 --publish                         # write the changed rows

With KIRANA_LLM=off, or no OPENAI_API_KEY, every card keeps its template text. Only the three live shops are
ever sent to the model, and each reply is checked number by number before it can be shown.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import date
from pathlib import Path
from typing import Any

from worker import guards, scope
from worker.config import ConfigError, load_settings

ROOT = Path(__file__).resolve().parent.parent
PIPELINE_DIR = ROOT / "pipeline"
CACHE_DB = ROOT / "data" / "cache" / "worker.duckdb"
LOG = logging.getLogger("stage2")

if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

import capture_baseline  # noqa: E402
import run_pipeline  # noqa: E402

from pipeline import llm_text  # noqa: E402


def build_payload(
    rewriter: llm_text.CardRewriter, *, raw_dir: Path | None = None, data_through: date | None = None,
    peer_ref: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], llm_text.LlmReport]:
    """The dataset payload cut down to the live shops, with card text passed through `rewriter`.

    By default it reads data/raw/A. The live worker passes its own copy of the payments (`raw_dir`),
    the pinned `data_through` and the frozen peer numbers.
    """
    options = {"raw_dir": raw_dir, "data_through": data_through, "peer_ref": peer_ref}
    result = run_pipeline.run("A", write=False, rewrite=rewriter,
                              **{key: value for key, value in options.items() if value is not None})
    payload = capture_baseline.baseline_payload(result["payload"], sorted(scope.LIVE_STORES))
    return payload, rewriter.report()


def log_report(report: llm_text.LlmReport) -> None:
    LOG.info("model calls %d, accepted %d, cache hits %d, template fallbacks %d, errors %d",
             report.calls, report.accepted, report.cache_hits, len(report.fallbacks), len(report.errors))
    for insight_id, reason in report.fallbacks:
        LOG.info("  fallback %s: %s", insight_id, reason)
    for error in report.errors[:3]:
        LOG.info("  error: %s", error)


def _load_env() -> None:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")


def _publish(payload: dict[str, Any], dry_run: bool) -> int:
    import psycopg

    from worker import publish

    settings = load_settings(os.environ, require_database=True)
    try:
        guards.require_project(settings.database_url, settings.project_ref)
        with psycopg.connect(settings.database_url, connect_timeout=10,
                             **guards.connect_options(settings.database_url)) as conn:
            report = publish.publish(payload, conn, dry_run=dry_run)
    except (guards.WrongProjectError, publish.PublishError, psycopg.Error) as exc:
        LOG.error("publish failed: %s", guards.redact(str(exc), settings.secrets()))
        return 1
    LOG.info("%s %s", "dry run, would write" if dry_run else "wrote", report.totals())
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the live shops' payload with LLM card text")
    parser.add_argument("--out", type=Path, help="save the payload JSON here")
    parser.add_argument("--publish", action="store_true", help="write the changed rows to Supabase")
    parser.add_argument("--dry-run", action="store_true", help="with --publish: roll back instead of writing")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    _load_env()
    try:
        settings = load_settings(os.environ)
    except ConfigError as exc:
        LOG.error("settings: %s", exc)
        return 1
    CACHE_DB.parent.mkdir(parents=True, exist_ok=True)
    rewriter = llm_text.build_rewriter(settings, str(CACHE_DB), scope.LIVE_STORES)
    state = "on" if settings.llm_enabled else "off, template text only"
    LOG.info("model text: %s (%s)", state, settings.llm_model)
    payload, report = build_payload(rewriter)
    log_report(report)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
        LOG.info("saved %s", args.out)
    return _publish(payload, args.dry_run) if args.publish else 0


if __name__ == "__main__":
    raise SystemExit(main())
