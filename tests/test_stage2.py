"""worker.stage2: run the existing pipeline for the live shops with the LLM text layer, then optionally publish."""
from __future__ import annotations

import json
from typing import Any

import pytest

from pipeline import llm_text
from worker import scope, stage2

pytestmark = pytest.mark.integration


def echo_style_example(messages: list[dict[str, str]]) -> str:
    """A model that returns the template text unchanged: valid by construction, so it must be accepted."""
    return json.dumps(json.loads(messages[1]["content"])["style_example"])


def make_rewriter(llm: Any, enabled: bool = True) -> llm_text.CardRewriter:
    options = llm_text.LlmOptions(enabled=enabled, model="test-model", max_calls=50, stores=scope.LIVE_STORES)
    return llm_text.CardRewriter(options, llm_text.TextCache(":memory:"), llm)


def card_count(payload: dict[str, Any]) -> int:
    return sum(len(s["insights"]) for s in payload["stores"])


def test_live_shops_are_the_three_featured_dataset_a_shops() -> None:
    assert scope.LIVE_STORES == frozenset({"A-0040", "A-0056", "A-0301"})


def test_with_the_llm_off_the_payload_is_exactly_the_saved_baseline(baseline: dict[str, Any]) -> None:
    payload, report = stage2.build_payload(make_rewriter(echo_style_example, enabled=False))

    assert [s["store_id"] for s in payload["stores"]] == [s["store_id"] for s in baseline["stores"]]
    assert {s["store_id"]: s for s in payload["stores"]} == {s["store_id"]: s for s in baseline["stores"]}
    assert payload["meta"]["featured"] == baseline["meta"]["featured"]
    assert report.calls == 0


def test_only_live_shops_reach_the_model_and_accepted_text_flows_into_the_payload(baseline: dict[str, Any]) -> None:
    sent: list[str] = []

    def spy(messages: list[dict[str, str]]) -> str:
        sent.append(messages[1]["content"])
        return echo_style_example(messages)

    payload, report = stage2.build_payload(make_rewriter(spy))

    assert report.calls == report.accepted == card_count(baseline)
    assert len(sent) == card_count(baseline), "cards of the other 397 shops must not be sent"
    assert not any("A-0" in body for body in sent), "no shop id may be sent"
    assert {s["store_id"]: s for s in payload["stores"]} == {s["store_id"]: s for s in baseline["stores"]}


def test_a_model_that_always_lies_leaves_the_template_text_and_reports_the_fallbacks(
    baseline: dict[str, Any],
) -> None:
    def liar(messages: list[dict[str, str]]) -> str:
        reply = json.loads(messages[1]["content"])["style_example"]
        reply["saw_evidence"] = "Sales rose 99% last week."
        return json.dumps(reply)

    rewriter = make_rewriter(liar)
    payload, report = stage2.build_payload(rewriter)

    assert {s["store_id"]: s for s in payload["stores"]} == {s["store_id"]: s for s in baseline["stores"]}
    assert len(report.fallbacks) == card_count(baseline)


# ---- the command line ----------------------------------------------------------------------------------

@pytest.fixture
def offline(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    monkeypatch.setenv("KIRANA_LLM", "off")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(stage2, "CACHE_DB", tmp_path / "cache" / "worker.duckdb")
    monkeypatch.setattr(stage2, "_load_env", lambda: None)


def test_the_command_saves_the_payload_with_the_llm_off(offline: None, tmp_path: Any, baseline: dict[str, Any]) -> None:
    out = tmp_path / "preview.json"

    code = stage2.main(["--out", str(out)])

    saved = json.loads(out.read_text())
    assert code == 0
    assert {s["store_id"]: s for s in saved["stores"]} == {s["store_id"]: s for s in baseline["stores"]}


def test_publish_dry_run_writes_nothing_and_a_real_publish_writes_rows(
    offline: None, pg_db: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    import psycopg

    monkeypatch.setenv("DATABASE_URL", pg_db)
    monkeypatch.setenv("SUPABASE_PROJECT_REF", "dabtuegtunxzbuwxmuyf")

    def stores() -> int:
        with psycopg.connect(pg_db) as conn:
            return conn.execute("select count(*) from stores").fetchone()[0]

    assert stage2.main(["--publish", "--dry-run"]) == 0 and stores() == 0
    assert stage2.main(["--publish"]) == 0 and stores() == 3


def test_publish_to_another_project_is_refused(offline: None, monkeypatch: pytest.MonkeyPatch) -> None:
    other = "postgresql://postgres.other:changeme-pw@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    monkeypatch.setenv("DATABASE_URL", other)
    monkeypatch.setenv("SUPABASE_PROJECT_REF", "dabtuegtunxzbuwxmuyf")

    assert stage2.main(["--publish"]) == 1


def test_a_bad_setting_is_reported_not_raised(offline: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KIRANA_LLM_MAX_CALLS", "many")

    assert stage2.main([]) == 1
