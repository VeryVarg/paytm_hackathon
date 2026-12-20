"""LLM card text: rewrite, verify every number, retry once, cache, and fall back to the template on any failure."""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import cards
import openai
import pytest
from triggers import Fired

from pipeline import llm_text

LIVE = frozenset({"A-0040"})
GOOD = {
    "action_title": "Get your shelves and counter ready for the 6–8 pm rush",
    "why_action_works": "Your busiest hours bring the most payments, so a queue costs you the most then.",
    "saw_title": "Your rush is 6–8 pm",
    "saw_evidence": "Over the last 4 weeks, 38% of your UPI sales came in those two hours, every week.",
    "samjhiye": "Aapki sabse zyada bheed 6–8 pm ke beech hoti hai. 4 hafte mein 38% sales yahin aayi. Counter taiyaar rakhiye.",
}


def t5_fired(store: str = "A-0040", share: float = 38.0) -> Fired:
    slots = dict(hours="6–8 pm", share=share, weeks=4, hour_a=18, hour_b=19)
    return Fired(store, "T5", 0.8, 1000.0, None, "neutral", slots)


def make_card(store: str = "A-0040", share: float = 38.0) -> dict[str, Any]:
    return cards.render(t5_fired(store, share))


class FakeLlm:
    """Stands in for the OpenAI call: returns queued replies and records every request."""

    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.requests: list[list[dict[str, str]]] = []

    def __call__(self, messages: list[dict[str, str]]) -> str:
        self.requests.append(messages)
        reply = self.replies.pop(0) if self.replies else GOOD
        if isinstance(reply, Exception):
            raise reply
        return reply if isinstance(reply, str) else json.dumps(reply)


def make_rewriter(llm: FakeLlm, **overrides: Any) -> llm_text.CardRewriter:
    options = llm_text.LlmOptions(**{"enabled": True, "model": "test-model", "max_calls": 10, "stores": LIVE, **overrides})
    return llm_text.CardRewriter(options, llm_text.TextCache(":memory:"), llm)


# ---- cards.py: facts and the rewrite hook -------------------------------------------------------------

def test_render_records_the_formatted_text_of_each_slot_it_shows() -> None:
    card = make_card()

    assert card["_facts"] == {"hours": "6–8 pm", "share": "38%", "weeks": "4"}
    assert "_brief" in card and card["_brief"]


def test_build_cards_applies_the_hook_and_strips_every_hidden_field() -> None:
    seen: list[str] = []

    def hook(card: dict) -> dict:
        seen.append(card["insight_id"])
        return {**card, "action_title": "Hooked title"}

    out, _ = cards.build_cards([t5_fired()], rewrite=hook)

    assert seen == ["A-0040-T5"]
    assert out["A-0040"][0]["action_title"] == "Hooked title"
    assert not [k for k in out["A-0040"][0] if k.startswith("_")]


def test_build_cards_keeps_the_template_when_the_hook_returns_unsafe_text() -> None:
    bad = lambda card: {**card, "saw_evidence": "Sales rose 91% last week."}  # noqa: E731 - 91 is not a rendered number

    out, log = cards.build_cards([t5_fired()], rewrite=bad)

    assert "91%" not in out["A-0040"][0]["saw_evidence"]
    assert log["rewrite_rejected"] and log["dropped"] == [], "the card is still shown, with its template text"


def test_without_a_hook_build_cards_is_unchanged() -> None:
    plain, _ = cards.build_cards([t5_fired()])
    hooked, _ = cards.build_cards([t5_fired()], rewrite=lambda c: c)

    assert plain == hooked


# ---- fingerprint ----------------------------------------------------------------------------------------

def test_fingerprint_is_stable_and_sensitive_to_every_input() -> None:
    card = make_card()
    base = llm_text.fingerprint(card, "m1")

    assert base == llm_text.fingerprint(make_card(), "m1")
    assert base != llm_text.fingerprint(card, "m2")
    assert base != llm_text.fingerprint(make_card(share=41.0), "m1")


# ---- rewrite: happy path, cache, retry, fallback --------------------------------------------------------

def test_a_valid_reply_replaces_the_text_but_not_the_impact_label() -> None:
    llm = FakeLlm(GOOD)
    card = make_card()

    out = make_rewriter(llm)(card)

    assert out["saw_title"] == GOOD["saw_title"]
    assert out["samjhiye"] == GOOD["samjhiye"]
    assert out["impact_label"] == card["impact_label"]
    assert cards.check_card(out) == []


def test_the_input_card_is_never_modified() -> None:
    card = make_card()
    snapshot = copy.deepcopy(card)

    make_rewriter(FakeLlm(GOOD))(card)

    assert card == snapshot


def test_the_same_facts_are_answered_from_the_cache_without_a_second_call() -> None:
    llm = FakeLlm(GOOD)
    rewriter = make_rewriter(llm)

    first = rewriter(make_card())
    second = rewriter(make_card())

    assert len(llm.requests) == 1
    assert first == second
    assert rewriter.report().cache_hits == 1


def test_changed_facts_make_a_new_call() -> None:
    other = {**GOOD, "saw_evidence": "Over the last 4 weeks, 41% of sales came in those two hours.",
             "samjhiye": "Aapki sabse zyada bheed 6–8 pm ke beech hoti hai. 4 hafte mein 41% sales yahin aayi."}
    llm = FakeLlm(GOOD, other)
    rewriter = make_rewriter(llm)

    rewriter(make_card(share=38.0))
    rewriter(make_card(share=41.0))

    assert len(llm.requests) == 2


def test_a_wrong_number_is_retried_once_with_the_reason_and_then_accepted() -> None:
    wrong = {**GOOD, "saw_evidence": "Over the last 4 weeks, 57% of your UPI sales came in those two hours."}
    llm = FakeLlm(wrong, GOOD)

    out = make_rewriter(llm)(make_card())

    assert out["saw_evidence"] == GOOD["saw_evidence"]
    assert len(llm.requests) == 2
    retry_text = json.dumps(llm.requests[1])
    assert "57" in retry_text and "rejected" in retry_text.lower()


def test_two_bad_replies_fall_back_to_the_template_and_say_why() -> None:
    wrong = {**GOOD, "saw_evidence": "Over the last 4 weeks, 57% of your UPI sales came in those two hours."}
    rewriter = make_rewriter(FakeLlm(wrong, wrong))
    card = make_card()

    out = rewriter(card)

    assert out == card
    report = rewriter.report()
    assert report.fallbacks and report.fallbacks[0][0] == "A-0040-T5"
    assert "57" in report.fallbacks[0][1]


@pytest.mark.parametrize("field,value,reason", [
    ("samjhiye", "आपकी सबसे ज़्यादा भीड़ 6–8 pm 38%", "devanagari"),
    ("action_title", "x" * 200, "too long"),
    ("why_action_works", "This is guaranteed to raise sales.", "banned"),
    ("saw_evidence", "Your busy hours are very busy and customers like them a lot.", "number"),
])
def test_unsafe_or_ungrounded_replies_are_rejected(field: str, value: str, reason: str) -> None:
    bad = {**GOOD, field: value}
    rewriter = make_rewriter(FakeLlm(bad, bad))

    out = rewriter(make_card())

    assert out["saw_evidence"] == make_card()["saw_evidence"]
    assert reason in rewriter.report().fallbacks[0][1].lower()


@pytest.mark.parametrize("reply", ["not json at all", "[1, 2]", json.dumps({"action_title": "only one field"}),
                                   json.dumps({**GOOD, "samjhiye": 42})])
def test_malformed_replies_fall_back_after_one_retry(reply: str) -> None:
    llm = FakeLlm(reply, reply)

    out = make_rewriter(llm)(make_card())

    assert out == make_card()
    assert len(llm.requests) == 2


# ---- switches and limits --------------------------------------------------------------------------------

def test_a_disabled_rewriter_returns_the_card_and_never_calls() -> None:
    llm = FakeLlm(GOOD)

    out = make_rewriter(llm, enabled=False)(make_card())

    assert out == make_card()
    assert llm.requests == []


def test_shops_that_are_not_live_are_never_sent_to_the_model() -> None:
    llm = FakeLlm(GOOD)

    out = make_rewriter(llm)(make_card(store="A-0999"))

    assert out == make_card(store="A-0999")
    assert llm.requests == []


def test_the_call_cap_stops_further_calls_and_falls_back() -> None:
    llm = FakeLlm(GOOD, GOOD)
    rewriter = make_rewriter(llm, max_calls=1)

    rewriter(make_card(share=38.0))
    out = rewriter(make_card(share=41.0))

    assert len(llm.requests) == 1
    assert out == make_card(share=41.0)
    assert "cap" in rewriter.report().fallbacks[0][1].lower()


def test_a_provider_error_falls_back_and_never_leaks_the_key() -> None:
    secret = "FAKE-TOKEN-abcdefghijklmnop"
    llm = FakeLlm(llm_text.LlmError(f"401 Unauthorized for key {secret}", fatal=True))
    rewriter = make_rewriter(llm, secrets=(secret,))

    out = rewriter(make_card())

    assert out == make_card()
    assert secret not in json.dumps(rewriter.report().errors)
    assert rewriter.report().errors


def test_a_fatal_error_stops_all_further_calls_in_the_run() -> None:
    llm = FakeLlm(llm_text.LlmError("model not found", fatal=True), GOOD)
    rewriter = make_rewriter(llm)

    rewriter(make_card(share=38.0))
    rewriter(make_card(share=41.0))

    assert len(llm.requests) == 1


def test_a_temporary_error_does_not_stop_later_cards() -> None:
    llm = FakeLlm(llm_text.LlmError("timeout", fatal=False), GOOD)
    rewriter = make_rewriter(llm)

    first = rewriter(make_card())
    second = rewriter(make_card())

    assert first == make_card(), "the card that hit the timeout keeps its template text"
    assert len(llm.requests) == 2
    assert second["saw_title"] == GOOD["saw_title"]


# ---- what is sent to the model --------------------------------------------------------------------------

def test_the_request_carries_facts_and_rules_but_no_identifiers() -> None:
    llm = FakeLlm(GOOD)

    make_rewriter(llm)(make_card())

    sent = json.dumps(llm.requests[0], ensure_ascii=False)
    assert "6–8 pm" in sent and "38%" in sent
    assert "Roman script" in sent and "Devanagari" in sent
    for field in llm_text.TEXT_FIELDS:
        assert str(cards.LIMITS[field]) in sent
    assert "A-0040" not in sent, "the shop id must not be sent"


# ---- the cache -----------------------------------------------------------------------------------------

def test_the_cache_survives_a_restart(tmp_path) -> None:
    path = tmp_path / "worker.duckdb"
    first = llm_text.TextCache(str(path))
    first.put("abc", GOOD, "test-model")
    first.close()

    second = llm_text.TextCache(str(path))

    assert second.get("abc") == GOOD


def test_a_cache_row_that_no_longer_passes_the_checks_is_ignored() -> None:
    cache = llm_text.TextCache(":memory:")
    card = make_card()
    cache.put(llm_text.fingerprint(card, "test-model"), {**GOOD, "saw_evidence": "Sales rose 91% last week."}, "test-model")
    llm = FakeLlm(GOOD)
    rewriter = llm_text.CardRewriter(llm_text.LlmOptions(enabled=True, model="test-model", max_calls=5, stores=LIVE),
                                     cache, llm)

    out = rewriter(card)

    assert out["saw_evidence"] == GOOD["saw_evidence"]
    assert len(llm.requests) == 1


# ---- the OpenAI adapter --------------------------------------------------------------------------------

class FakeCompletions:
    def __init__(self, result: Any) -> None:
        self.result, self.kwargs = result, {}

    def create(self, **kwargs: Any) -> Any:
        self.kwargs = kwargs
        if isinstance(self.result, Exception):
            raise self.result
        message = type("M", (), {"content": self.result})()
        return type("R", (), {"choices": [type("C", (), {"message": message})()]})()


def fake_openai_client(result: Any) -> tuple[Any, FakeCompletions]:
    completions = FakeCompletions(result)
    chat = type("Chat", (), {"completions": completions})()
    return type("Client", (), {"chat": chat})(), completions


def test_the_openai_adapter_asks_for_strict_json_and_returns_the_text() -> None:
    client, completions = fake_openai_client(json.dumps(GOOD))
    call = llm_text.make_openai_fn(client, "gpt-test", secrets=())

    text = call([{"role": "user", "content": "hi"}])

    assert json.loads(text) == GOOD
    kw = completions.kwargs
    assert kw["model"] == "gpt-test"
    assert kw["response_format"]["type"] == "json_schema"
    assert kw["response_format"]["json_schema"]["strict"] is True
    assert set(kw["response_format"]["json_schema"]["schema"]["required"]) == set(llm_text.TEXT_FIELDS)
    assert kw["max_completion_tokens"] > 0


class FakeStatusError(openai.APIStatusError):
    def __init__(self, status: int, message: str) -> None:  # bypass the SDK constructor, keep the type
        Exception.__init__(self, message)
        self.status_code, self.message = status, message


@pytest.mark.parametrize("status,fatal", [(401, True), (404, True), (400, True), (429, False), (500, False)])
def test_the_adapter_marks_account_and_model_errors_as_fatal(status: int, fatal: bool) -> None:
    client, _ = fake_openai_client(FakeStatusError(status, "The model `gpt-6-luna` does not exist"))
    call = llm_text.make_openai_fn(client, "gpt-6-luna", secrets=())

    with pytest.raises(llm_text.LlmError) as info:
        call([{"role": "user", "content": "hi"}])

    assert info.value.fatal is fatal
    assert "gpt-6-luna" in str(info.value), "the provider's own message must reach the log"


def test_the_adapter_redacts_secrets_from_provider_errors() -> None:
    secret = "FAKE-TOKEN-abcdefghijklmnop"
    client, _ = fake_openai_client(FakeStatusError(401, f"Incorrect API key provided: {secret}"))
    call = llm_text.make_openai_fn(client, "m", secrets=(secret,))

    with pytest.raises(llm_text.LlmError) as info:
        call([{"role": "user", "content": "hi"}])

    assert secret not in str(info.value)


def test_an_empty_completion_is_an_error_not_a_blank_card() -> None:
    client, _ = fake_openai_client(None)
    call = llm_text.make_openai_fn(client, "m", secrets=())

    with pytest.raises(llm_text.LlmError):
        call([{"role": "user", "content": "hi"}])


def test_the_prompt_tells_the_model_to_keep_the_template_advice() -> None:
    llm = FakeLlm(GOOD)

    make_rewriter(llm)(make_card())

    system = llm.requests[0][0]["content"]
    assert "same recommended action" in system and "starting with a verb" in system


def test_closing_the_rewriter_closes_its_cache() -> None:
    class SpyCache:
        closed = False

        def close(self) -> None:
            self.closed = True

    cache = SpyCache()
    options = llm_text.LlmOptions(enabled=False, model="m", max_calls=1)
    rewriter = llm_text.CardRewriter(options, cache, lambda messages: "")  # type: ignore[arg-type]

    rewriter.close()

    assert cache.closed


# ---- rewriting several cards at once ------------------------------------------------------------------

SHARES = (38.0, 39.0, 40.0)
WORD_FOR_SHARE = {"38%": "alpha", "39%": "beta", "40%": "gamma"}


def tagged_echo(messages: list[dict[str, str]]) -> str:
    """Valid by construction (the template text) with a digit-free tag so each reply is traceable."""
    request = json.loads(messages[1]["content"])
    reply = dict(request["style_example"])
    reply["action_title"] = f"Be ready now {WORD_FOR_SHARE[request['facts']['share']]}"
    return json.dumps(reply)


def test_rewrite_many_returns_one_card_per_input_in_order() -> None:
    rewriter = make_rewriter(tagged_echo)

    out = rewriter.rewrite_many([make_card(share=s) for s in SHARES])

    assert [c["action_title"] for c in out] == ["Be ready now alpha", "Be ready now beta", "Be ready now gamma"]


def test_rewrite_many_asks_the_model_for_the_cards_at_the_same_time() -> None:
    import time

    def slow(messages: list[dict[str, str]]) -> str:
        time.sleep(0.4)
        return tagged_echo(messages)

    rewriter = make_rewriter(slow)
    started = time.monotonic()

    rewriter.rewrite_many([make_card(share=s) for s in SHARES])

    assert time.monotonic() - started < 0.9   # three calls of 0.4 s would take 1.2 s one after another
    assert rewriter.report().calls == 3


def test_rewrite_many_serves_cached_cards_without_a_call_and_asks_only_for_the_rest() -> None:
    llm = FakeLlm()
    llm.replies = []
    rewriter = make_rewriter(tagged_echo)
    rewriter.rewrite_many([make_card(share=38.0)])

    out = rewriter.rewrite_many([make_card(share=s) for s in SHARES])

    assert rewriter.report().cache_hits == 1
    assert rewriter.report().calls == 3          # 1 earlier + 2 new
    assert out[0]["action_title"] == "Be ready now alpha"


def test_rewrite_many_respects_the_call_cap_even_when_calls_overlap() -> None:
    rewriter = make_rewriter(tagged_echo, max_calls=2)

    out = rewriter.rewrite_many([make_card(share=s) for s in SHARES])

    assert rewriter.report().calls == 2
    assert len(rewriter.report().fallbacks) == 1
    assert sum(c["action_title"].startswith("Be ready now") for c in out) == 2


def test_rewrite_many_never_raises_when_the_model_fails() -> None:
    def broken(messages: list[dict[str, str]]) -> str:
        raise llm_text.LlmError("overloaded")

    rewriter = make_rewriter(broken)
    inputs = [make_card(share=s) for s in SHARES]

    out = rewriter.rewrite_many(inputs)

    assert out == inputs
    assert len(rewriter.report().fallbacks) == 3


def test_build_cards_rewrites_all_cards_through_rewrite_many_when_the_hook_has_it() -> None:
    rewriter = make_rewriter(tagged_echo)

    out, log = cards.build_cards([t5_fired(share=38.0)], rewrite=rewriter)

    assert out["A-0040"][0]["action_title"] == "Be ready now alpha"
    assert log["rewrite_rejected"] == []


def test_an_unsafe_reply_from_rewrite_many_is_still_rejected_by_build_cards() -> None:
    class Sloppy:
        def rewrite_many(self, items: list[dict]) -> list[dict]:
            return [{**item, "saw_evidence": "Sales rose 91% last week."} for item in items]

    out, log = cards.build_cards([t5_fired()], rewrite=Sloppy())

    assert out["A-0040"][0]["saw_evidence"] != "Sales rose 91% last week."
    assert len(log["rewrite_rejected"]) == 1


# --- the OpenAI connection: IPv4 only, one client reused across cycles ----------------------------------------

def test_the_openai_http_client_connects_over_ipv4_only() -> None:
    import httpx2

    seen: list[dict[str, Any]] = []

    def transport_factory(**kwargs: Any) -> Any:
        seen.append(kwargs)
        return httpx2.HTTPTransport(**kwargs)

    llm_text.openai_http_client(transport_factory=transport_factory)

    assert seen[0]["local_address"] == "0.0.0.0"  # a socket bound to IPv4 cannot try the dead IPv6 route first


def test_one_openai_client_is_reused_for_the_same_key() -> None:
    first = llm_text.shared_client("key-one")

    assert llm_text.shared_client("key-one") is first
    assert llm_text.shared_client("key-two") is not first


def test_build_rewriter_asks_the_shared_client_instead_of_making_a_new_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from worker.config import load_settings

    asked: list[str] = []
    monkeypatch.setattr(llm_text, "shared_client", lambda key: asked.append(key) or object())
    settings = load_settings({"DATABASE_URL": "x", "OPENAI_API_KEY": "sk-test"}, require_database=True)

    rewriter = llm_text.build_rewriter(settings, str(tmp_path / "t.duckdb"), None)
    rewriter.close()

    assert asked == ["sk-test"]
