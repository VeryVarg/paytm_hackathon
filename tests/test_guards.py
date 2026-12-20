"""Runtime guards: wrong-project lock and secret redaction."""
from __future__ import annotations

import pytest

from worker import guards

REF = "dabtuegtunxzbuwxmuyf"


def test_pooler_url_for_the_right_project_is_accepted() -> None:
    url = f"postgresql://postgres.{REF}:changeme@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    guards.require_project(url, REF)


def test_pooler_url_for_the_least_privilege_worker_login_is_accepted() -> None:
    url = f"postgresql://kirana_worker.{REF}:changeme@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    guards.require_project(url, REF)


def test_pooler_url_for_an_unknown_login_is_refused() -> None:
    url = f"postgresql://intruder.{REF}:changeme@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    with pytest.raises(guards.WrongProjectError):
        guards.require_project(url, REF)


def test_worker_login_for_another_project_is_refused() -> None:
    url = "postgresql://kirana_worker.someotherproject:changeme@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    with pytest.raises(guards.WrongProjectError):
        guards.require_project(url, REF)


def test_direct_url_for_the_right_project_is_accepted() -> None:
    guards.require_project(f"postgresql://postgres:changeme@db.{REF}.supabase.co:5432/postgres", REF)


def test_other_supabase_project_is_refused() -> None:
    url = "postgresql://postgres.someotherproject:changeme@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    with pytest.raises(guards.WrongProjectError):
        guards.require_project(url, REF)


def test_loopback_database_is_allowed_for_tests() -> None:
    guards.require_project("postgresql://postgres@127.0.0.1:5433/t_abc", REF)


def test_unknown_remote_host_is_refused() -> None:
    with pytest.raises(guards.WrongProjectError):
        guards.require_project("postgresql://u:changeme@db.example.com:5432/postgres", REF)


def test_empty_url_is_refused_with_a_clear_message() -> None:
    with pytest.raises(guards.WrongProjectError, match="DATABASE_URL"):
        guards.require_project("", REF)


def test_redact_masks_known_secrets_and_url_passwords() -> None:
    text = "failed: postgresql://postgres.abc:changeme-pw@host:5432/db with key FAKE-TOKEN-abcdefghijklmnop"
    cleaned = guards.redact(text, secrets=["FAKE-TOKEN-abcdefghijklmnop"])

    assert "changeme-pw" not in cleaned
    assert "FAKE-TOKEN-abcdefghijklmnop" not in cleaned
    assert "postgresql://postgres.abc:***@host" in cleaned


def test_redact_ignores_empty_secrets() -> None:
    assert guards.redact("hello", secrets=["", None]) == "hello"


# ---- review hardening: the guard must judge what libpq will actually connect to ----------------------------

POOLER = "aws-0-ap-south-1.pooler.supabase.com"


@pytest.mark.parametrize("url", [
    f"postgresql://u:changeme@db.{REF}.evil.com/postgres",                 # ref as a substring of another host
    f"postgresql://u:changeme@{REF}.evil.com/x",
    f"postgresql://postgres.{REF}:changeme@evil.com/postgres",             # right user, wrong host
    f"postgresql://u:changeme@db.{REF}.supabase.co/postgres?host=evil.com",     # query overrides the host
    "postgresql://u:changeme@localhost/postgres?host=evil.com",                 # loopback, then overridden
    "postgresql://u:changeme@127.0.0.1/x?hostaddr=6.6.6.6",                     # pinned address
    f"postgresql://u:changeme@evil.com,db.{REF}.supabase.co/postgres",          # multi-host list
    f"postgresql://u:changeme@db.{REF}.supabase.co/postgres?service=other",     # service file indirection
    f"postgresql://postgres.{REF}:changeme@{POOLER}.evil.com/postgres",
    f"postgresql://postgres.other:changeme@{POOLER}/postgres",                  # pooler, wrong project user
    f"postgresql://postgres:changeme@{POOLER}/postgres",                        # pooler without a project user
    f"postgresql://postgres:changeme@db.{REF}.supabase.co/postgres?sslmode=disable",
    f"postgresql://postgres:changeme@db.{REF}.supabase.co/postgres?sslmode=prefer",
    "not a url at all",
])
def test_lookalike_hosts_and_connection_overrides_are_refused(url: str) -> None:
    with pytest.raises(guards.WrongProjectError):
        guards.require_project(url, REF)


@pytest.mark.parametrize("url", [
    f"postgresql://postgres:changeme@db.{REF}.supabase.co:5432/postgres?sslmode=require",
    f"postgresql://postgres.{REF}:changeme@{POOLER}:6543/postgres?sslmode=verify-full",
])
def test_exact_hosts_with_strong_tls_are_accepted(url: str) -> None:
    guards.require_project(url, REF)


def test_remote_connections_are_forced_to_tls_and_loopback_is_not() -> None:
    remote = guards.connect_options(f"postgresql://postgres:changeme@db.{REF}.supabase.co/postgres")
    local = guards.connect_options("postgresql://postgres@127.0.0.1:5433/t_abc")

    assert remote == {"sslmode": "require"}
    assert local == {}


def test_the_refusal_message_never_contains_the_password() -> None:
    with pytest.raises(guards.WrongProjectError) as info:
        guards.require_project("postgresql://u:changeme-pw-two@evil.com/postgres", REF)

    assert "changeme-pw-two" not in str(info.value)
