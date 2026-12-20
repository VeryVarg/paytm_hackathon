"""LLM card text: reword the template text of cards already chosen, and never at the cost of correctness.

For each card the rewriter looks up a fingerprint in a local cache, otherwise asks the model once (and once
more with the failure reasons), then runs the reply through `cards.check_card`. Anything that fails, or any
provider error, leaves the card with its template text. The shop name and payer ids are never sent.
"""
from __future__ import annotations

import functools
import hashlib
import json
import logging
import re
import threading
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

import cards
import duckdb

from worker.guards import redact

LOG = logging.getLogger("kirana.llm_text")

PROMPT_VERSION = "v4"
TEXT_FIELDS = ("action_title", "why_action_works", "saw_title", "saw_evidence", "samjhiye")
MAX_ATTEMPTS = 2                     # the first call plus one retry with the failure reasons
MAX_PARALLEL_CALLS = 8               # model calls in flight at once while rewriting a batch of cards
MAX_COMPLETION_TOKENS = 2000         # headroom for models that spend tokens on reasoning
FATAL_STATUSES = frozenset({400, 401, 403, 404})   # bad key, bad model id, bad request: retrying cannot help
DIGIT = re.compile(r"\d")

SYSTEM_PROMPT = (
    "You write short insight cards for small shop owners in India. "
    "Voice: write like a sharp friend who has read this one shop's own payment records. Be direct, warm and "
    "specific, and talk to one owner as 'you' and 'your shop'. Lead with the decision the owner can make "
    "(when to be at the counter and when to step out, which regulars to win back, what to stock for), then "
    "show what the shop's own numbers say and, where the facts include a rupee figure, what it is worth. "
    "Call the other shops in a comparison 'shops like yours', never 'peers' or 'benchmark'. "
    "Call customers who pay often 'regulars'. "
    "Say 'UPI sales' for totals, because cash is not visible to us. "
    "Talk about customers only in counts and never name or describe one. "
    "When a card is about a festival, report what this shop's own record from last year shows, "
    "in a neutral tone, and never say a festival or any group is good or bad. "
    "Prefer short sentences and everyday words. "
    "Keep the exact action of the style example in action_title, with the same verb and object: "
    "never swap it for 'compare', 'check', 'review' or 'consider'. "
    "When you give a festival figure, say it was above the shop's normal level, never just 'higher'. "
    "In samjhiye, say 'aapke jaise dusre dukaan' for shops like yours, never the English phrase. "
    "English fields: plain English, no Hinglish words, no jargon. "
    "samjhiye: Hinglish written in Roman script only, never Devanagari, at most 60 words. "
    "Use only the facts you are given. Never add a number, date, bank or customer detail of your own, "
    "and write each figure exactly as it appears in the facts. "
    "Do not guess why customers behave as they do and do not give product advice. "
    "Never use the words: guarantee, guaranteed, fraud, cheat, stole, stolen, blame, your fault. "
    "The style example shows what the card means. Keep the same recommended action and the same practical "
    "advice in action_title, why_action_works and the last sentence of samjhiye: change the wording, "
    "never the advice, and add no advice of your own. "
    "action_title must be something the owner can do, starting with a verb, never just a description. "
    "saw_evidence states the facts; do not define terms there. "
    "Avoid jargon such as uplift. "
    "Keep every field within its character limit. Reply with JSON only."
)

Messages = list[dict[str, str]]
LlmFn = Callable[[Messages], str]


class LlmError(Exception):
    """A provider call failed. `fatal` means retrying in this run cannot help (bad key, bad model id)."""

    def __init__(self, message: str, fatal: bool = False) -> None:
        super().__init__(message)
        self.fatal = fatal


@dataclass(frozen=True)
class LlmOptions:
    enabled: bool
    model: str
    max_calls: int
    stores: frozenset[str] | None = None     # None means every shop may be sent
    secrets: tuple[str, ...] = ()


@dataclass
class LlmReport:
    calls: int = 0
    cache_hits: int = 0
    accepted: int = 0
    fallbacks: list[tuple[str, str]] = field(default_factory=list)   # (insight_id, reason)
    errors: list[str] = field(default_factory=list)


# ---- cache ----------------------------------------------------------------------------------------------

class TextCache:
    """Accepted LLM text, keyed by fingerprint. Lives in the worker's local DuckDB file."""

    def __init__(self, path: str) -> None:
        self._db = duckdb.connect(path)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS card_text (fingerprint VARCHAR PRIMARY KEY, fields VARCHAR, "
            "model VARCHAR, created_at TIMESTAMP DEFAULT current_timestamp)")

    def get(self, fingerprint: str) -> dict[str, str] | None:
        row = self._db.execute("SELECT fields FROM card_text WHERE fingerprint = ?", [fingerprint]).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, fingerprint: str, fields: dict[str, str], model: str) -> None:
        self._db.execute("INSERT OR REPLACE INTO card_text (fingerprint, fields, model) VALUES (?, ?, ?)",
                         [fingerprint, json.dumps(fields, ensure_ascii=False), model])

    def close(self) -> None:
        self._db.close()


def fingerprint(card: dict[str, Any], model: str) -> str:
    """Same facts, same template, same model and prompt give the same key, so the wording stays stable."""
    parts = [PROMPT_VERSION, model, card["trigger_id"], json.dumps(card["_facts"], sort_keys=True,
                                                                   ensure_ascii=False)]
    parts += [card[f] for f in TEXT_FIELDS]
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


# ---- prompt and reply -----------------------------------------------------------------------------------

def build_messages(card: dict[str, Any]) -> Messages:
    request = {
        "trigger": card["trigger_id"],
        "goal": card["_brief"],
        "facts": card["_facts"],
        "style_example": {f: card[f] for f in TEXT_FIELDS},
        "character_limits": {f: cards.LIMITS[f] for f in TEXT_FIELDS},
        "reply_format": "JSON object with exactly these string fields: " + ", ".join(TEXT_FIELDS),
    }
    return [{"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(request, ensure_ascii=False)}]


def retry_messages(messages: Messages, reply: str, reasons: Sequence[str]) -> Messages:
    note = (f"Your last answer was rejected: {'; '.join(reasons)}. "
            "Rewrite it fixing only that. Same JSON format, same facts.")
    return [*messages, {"role": "assistant", "content": reply}, {"role": "user", "content": note}]


def parse_reply(reply: str) -> tuple[dict[str, str] | None, list[str]]:
    try:
        data = json.loads(reply)
    except ValueError:
        return None, ["malformed reply: not JSON"]
    if not isinstance(data, dict):
        return None, ["malformed reply: not a JSON object"]
    missing = [f for f in TEXT_FIELDS if not isinstance(data.get(f), str) or not data[f].strip()]
    if missing:
        return None, [f"malformed reply: missing or non-text fields {missing}"]
    return {f: data[f].strip() for f in TEXT_FIELDS}, []


def judge(card: dict[str, Any], fields: dict[str, str]) -> tuple[dict[str, Any], list[str]]:
    """Merge the model's text into a copy of the card and list every reason it cannot be shown."""
    candidate = {**card, **fields}
    reasons = cards.check_card(candidate)
    if DIGIT.search(card["saw_evidence"]) and not DIGIT.search(fields["saw_evidence"]):
        reasons.append("saw_evidence cites no number from the facts")
    return candidate, reasons


# ---- the rewriter ---------------------------------------------------------------------------------------

class CardRewriter:
    """Callable `card -> card`, for `cards.build_cards(rewrite=...)`. Never raises, never edits its input."""

    def __init__(self, options: LlmOptions, cache: TextCache, llm: LlmFn) -> None:
        self._opt, self._cache, self._llm = options, cache, llm
        self._report = LlmReport()
        self._stopped = ""           # set after a fatal provider error: no more calls this run
        self._lock = threading.Lock()  # guards report, call cap, `_stopped` and cache while calls overlap

    def report(self) -> LlmReport:
        return self._report

    def close(self) -> None:
        """Release the text cache file. The worker builds one rewriter per cycle and closes it after."""
        self._cache.close()

    def __call__(self, card: dict[str, Any]) -> dict[str, Any]:
        return self.rewrite_many([card])[0]

    def rewrite_many(self, items: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        """One card out per card in, same order. Cached text is used as is; the rest is asked for at once."""
        out: list[dict[str, Any] | None] = [None] * len(items)
        pending: list[tuple[int, dict[str, Any], str]] = []
        for index, card in enumerate(items):
            if not self._eligible(card):
                out[index] = card
                continue
            key = fingerprint(card, self._opt.model)
            cached = self._from_cache(card, key)
            if cached is not None:
                out[index] = cached
            else:
                pending.append((index, card, key))
        if pending:
            with ThreadPoolExecutor(max_workers=min(len(pending), MAX_PARALLEL_CALLS)) as pool:
                results = pool.map(lambda job: self._ask(job[1], job[2]), pending)
                for (index, _, _), result in zip(pending, results, strict=True):
                    out[index] = result
        return [card for card in out if card is not None]

    def _eligible(self, card: dict[str, Any]) -> bool:
        if not self._opt.enabled:
            return False
        stores = self._opt.stores
        return stores is None or card["insight_id"].rsplit("-", 1)[0] in stores

    def _from_cache(self, card: dict[str, Any], key: str) -> dict[str, Any] | None:
        stored = self._cache.get(key)
        if stored is None:
            return None
        candidate, reasons = judge(card, stored)
        if reasons:
            return None              # text that no longer passes today's checks is ignored, then replaced
        self._report.cache_hits += 1
        return candidate

    def _fall_back(self, card: dict[str, Any], reason: str) -> dict[str, Any]:
        LOG.warning("template text kept for %s: %s", card["insight_id"], reason)
        with self._lock:
            self._report.fallbacks.append((card["insight_id"], reason))
        return card

    def _reserve_call(self) -> bool:
        """Count one model call unless the cap is reached. Atomic: overlapping calls cannot overshoot it."""
        with self._lock:
            if self._report.calls >= self._opt.max_calls:
                return False
            self._report.calls += 1
            return True

    def _ask(self, card: dict[str, Any], key: str) -> dict[str, Any]:
        if self._stopped:
            return self._fall_back(card, f"model calls stopped this run: {self._stopped}")
        messages, reasons = build_messages(card), ["no attempt"]
        for _ in range(MAX_ATTEMPTS):
            if not self._reserve_call():
                return self._fall_back(card, f"call cap reached ({self._opt.max_calls})")
            try:
                reply = self._llm(messages)
            except LlmError as exc:
                return self._fall_back(card, self._record_error(exc))
            fields, reasons = parse_reply(reply)
            if fields is not None:
                candidate, reasons = judge(card, fields)
                if not reasons:
                    with self._lock:
                        self._cache.put(key, fields, self._opt.model)
                        self._report.accepted += 1
                    return candidate
            messages = retry_messages(build_messages(card), reply, reasons)
        return self._fall_back(card, "; ".join(reasons))

    def _record_error(self, exc: LlmError) -> str:
        text = redact(str(exc), self._opt.secrets)
        LOG.error("model call failed: %s", text)
        with self._lock:
            self._report.errors.append(text)
            if exc.fatal:
                self._stopped = text
        return f"model call failed: {text}"


# ---- OpenAI adapter -------------------------------------------------------------------------------------

def response_format() -> dict[str, Any]:
    schema = {"type": "object", "properties": {f: {"type": "string"} for f in TEXT_FIELDS},
              "required": list(TEXT_FIELDS), "additionalProperties": False}
    return {"type": "json_schema", "json_schema": {"name": "card_text", "strict": True, "schema": schema}}


def make_openai_fn(client: Any, model: str, secrets: Sequence[str], timeout_s: float = 20.0) -> LlmFn:
    """Wrap an OpenAI client as `messages -> reply text`. Provider errors become `LlmError`."""
    import openai

    def call(messages: Messages) -> str:
        try:
            response = client.chat.completions.create(
                model=model, messages=messages, response_format=response_format(),
                max_completion_tokens=MAX_COMPLETION_TOKENS, timeout=timeout_s)
        except openai.APIStatusError as exc:
            detail = redact(f"{exc.status_code}: {getattr(exc, 'message', exc)}", secrets)
            raise LlmError(detail, fatal=exc.status_code in FATAL_STATUSES) from exc
        except openai.APIError as exc:       # timeouts, dropped connections: worth trying the next card
            raise LlmError(redact(f"{type(exc).__name__}: {exc}", secrets)) from exc
        content = response.choices[0].message.content
        if not content:
            raise LlmError("the model returned an empty reply")
        return content

    return call


IPV4_ONLY = "0.0.0.0"  # noqa: S104 - the address an outgoing socket binds to, not a listening server
KEEP_ALIVE_S = 60.0    # keep the TLS connection to OpenAI open between cycles


def openai_http_client(transport_factory: Callable[..., Any] | None = None) -> Any:
    """An HTTP client for the OpenAI SDK that only uses IPv4.

    On a machine without a working IPv6 route the default client waits about 12 s on the dead IPv6 address
    before it falls back to IPv4. A socket bound to an IPv4 address never tries IPv6. Only this client is
    affected: the database connection (libpq) and the browser are not.
    """
    import httpx2
    import openai

    factory = transport_factory or httpx2.HTTPTransport
    limits = httpx2.Limits(max_connections=100, max_keepalive_connections=20, keepalive_expiry=KEEP_ALIVE_S)
    return openai.DefaultHttpxClient(transport=factory(local_address=IPV4_ONLY, limits=limits))


@functools.cache
def shared_client(api_key: str) -> Any:
    """One OpenAI client per key for the whole process, so later cycles reuse the open connection."""
    from openai import OpenAI
    return OpenAI(api_key=api_key, max_retries=0, http_client=openai_http_client())


def build_rewriter(settings: Any, cache_path: str, stores: frozenset[str] | None) -> CardRewriter:
    """The rewriter the worker uses. With the LLM off or no key it is a pass-through that never calls."""
    options = LlmOptions(
        enabled=settings.llm_enabled, model=settings.llm_model, max_calls=settings.llm_max_calls,
        stores=stores, secrets=tuple(settings.secrets()))
    cache = TextCache(cache_path)
    if not settings.llm_enabled:
        return CardRewriter(options, cache, _never_called)
    client = shared_client(settings.openai_api_key)
    return CardRewriter(options, cache, make_openai_fn(client, settings.llm_model, options.secrets,
                                                       settings.llm_timeout_s))


def _never_called(messages: Messages) -> str:
    raise LlmError("the model is switched off", fatal=True)
