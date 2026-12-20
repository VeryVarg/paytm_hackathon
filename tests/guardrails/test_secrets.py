"""Guardrail: no secret may ever reach the repo or the browser code."""
from __future__ import annotations

import base64
import json
import re

import pytest

from tests.guardrails.repo_files import ROOT, git_ignored, read, rel, text_files

pytestmark = pytest.mark.guardrail

OPENAI_KEY = re.compile(r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}")
DB_URL = re.compile(r"postgres(?:ql)?://([^:/\s@]+):([^@\s]+)@")
JWT = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.([A-Za-z0-9_-]{8,})\.[A-Za-z0-9_-]{8,}")
SB_SECRET = re.compile(r"\bsb_secret_[A-Za-z0-9_-]{16,}")
PGPASSWORD = re.compile(r"\b(?:PGPASSWORD|password)=['\"]?([^\s'\"&;,)]+)", re.I)   # env or DSN form
# The whole password must be a placeholder, so a real password that merely contains "example" is caught.
PLACEHOLDER = re.compile(
    r"(?:<[^>]*>|\[[^\]]*\]|\{[^}]*\}|\$\{?\w+\}?|\*{3,}|x{3,}|(?:your|changeme|example|password|dummy|fake)[\w.-]*)",
    re.I)
PUBLIC_KEY_FILES = frozenset({"app/config.js"})
BROWSER_SKIP = ("app/vendor/", "app/data/")
BROWSER_FORBIDDEN = ("service_role", "DATABASE_URL", "OPENAI_API_KEY", "postgres://", "postgresql://")
SECRET_ENV_NAMES = ("DATABASE_URL", "OPENAI_API_KEY", "SUPABASE_ANON_KEY", "SUPABASE_SERVICE_ROLE_KEY")


def jwt_role(payload_b64: str) -> str | None:
    padded = payload_b64 + "=" * (-len(payload_b64) % 4)
    try:
        return json.loads(base64.urlsafe_b64decode(padded)).get("role")
    except (ValueError, json.JSONDecodeError):
        return None


def test_no_openai_keys_in_repo() -> None:
    hits = [rel(p) for p in text_files() if OPENAI_KEY.search(read(p))]
    assert not hits, f"OpenAI-style key found in: {hits}"


def test_no_database_passwords_in_repo() -> None:
    hits = []
    for path in text_files():
        for match in DB_URL.finditer(read(path)):
            if not PLACEHOLDER.fullmatch(match.group(2)):
                hits.append(rel(path))
    assert not hits, f"connection string with a real-looking password in: {sorted(set(hits))}"


def test_only_the_public_anon_key_is_committed() -> None:
    bad = []
    for path in text_files():
        for match in JWT.finditer(read(path)):
            role = jwt_role(match.group(1))
            if role != "anon" or rel(path) not in PUBLIC_KEY_FILES:
                bad.append((rel(path), role))
    assert not bad, f"JWT that is not the anon key in app/config.js: {bad}"


def test_browser_code_has_no_server_secrets() -> None:
    bad = []
    for path in text_files():
        name = rel(path)
        if not name.startswith("app/") or name.startswith(BROWSER_SKIP):
            continue
        text = read(path)
        bad.extend((name, word) for word in BROWSER_FORBIDDEN if word in text)
    assert not bad, f"server-side secret names in browser code: {bad}"


def test_env_is_ignored_and_example_is_not() -> None:
    assert git_ignored(".env"), ".env must be gitignored"
    assert not git_ignored(".env.example"), ".env.example must be committable (add !.env.example)"


def test_env_example_holds_no_secret_values() -> None:
    example = ROOT / ".env.example"
    assert example.exists(), ".env.example is missing"
    for line in read(example).splitlines():
        name, _, value = line.partition("=")
        if name.strip() in SECRET_ENV_NAMES:
            assert value.strip() == "", f"{name} must be empty in .env.example"


def test_local_worker_state_is_ignored() -> None:
    assert git_ignored("data/cache/worker.duckdb")
    assert git_ignored("data/cache/state.json")
    assert git_ignored("data/cache/runs.log")


def test_no_new_style_secret_keys_in_repo() -> None:
    hits = [rel(p) for p in text_files() if SB_SECRET.search(read(p))]
    assert not hits, f"Supabase secret key (sb_secret_...) found in: {hits}"


def test_the_placeholder_rule_is_strict() -> None:
    assert PLACEHOLDER.fullmatch("<PASSWORD>") and PLACEHOLDER.fullmatch("[YOUR-PASSWORD]")
    assert PLACEHOLDER.fullmatch("changeme-pw") and PLACEHOLDER.fullmatch("${DB_PASSWORD}")
    assert not PLACEHOLDER.fullmatch("Pa$$w0rd") and not PLACEHOLDER.fullmatch("Zq81-example-9fKd")


def test_no_password_assignments_in_repo() -> None:
    hits = []
    for path in text_files():
        if rel(path).startswith(("tests/", "docs/", "app/vendor/")) or rel(path).endswith((".md", ".example")):
            continue
        for match in PGPASSWORD.finditer(read(path)):
            if not PLACEHOLDER.fullmatch(match.group(1)):
                hits.append(rel(path))
    assert not hits, f"password assignment in: {sorted(set(hits))}"
