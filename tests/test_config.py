"""Settings come from the environment, validate early, and never print their secrets."""
from __future__ import annotations

import pytest

from worker.config import ConfigError, Settings, load_settings

BASE = {
    "DATABASE_URL": "postgresql://postgres.abc:changeme-pw@host:5432/postgres",
    "SUPABASE_PROJECT_REF": "abc",
    "OPENAI_API_KEY": "FAKE-TOKEN-abcdefghijklmnop",
    "LLM_MODEL": "gpt-6-luna",
}


def test_defaults_are_filled_in() -> None:
    s = load_settings(BASE)

    assert s.llm_model == "gpt-6-luna"
    assert s.llm_enabled is True
    assert s.llm_max_calls == 12
    assert s.llm_timeout_s == 20.0
    assert s.poll_interval_s == 10


def test_llm_can_be_switched_off() -> None:
    assert load_settings({**BASE, "KIRANA_LLM": "off"}).llm_enabled is False


def test_missing_openai_key_turns_the_llm_off_instead_of_failing() -> None:
    env = {k: v for k, v in BASE.items() if k != "OPENAI_API_KEY"}
    assert load_settings(env).llm_enabled is False


def test_database_url_is_required_when_asked() -> None:
    with pytest.raises(ConfigError, match="DATABASE_URL"):
        load_settings({}, require_database=True)


def test_numbers_are_validated() -> None:
    with pytest.raises(ConfigError, match="KIRANA_LLM_MAX_CALLS"):
        load_settings({**BASE, "KIRANA_LLM_MAX_CALLS": "many"})
    with pytest.raises(ConfigError, match="LLM_TIMEOUT_S"):
        load_settings({**BASE, "LLM_TIMEOUT_S": "-1"})


def test_repr_and_str_never_contain_secrets() -> None:
    s = load_settings(BASE)

    shown = f"{s!r} {s}"
    assert "changeme-pw" not in shown
    assert "FAKE-TOKEN" not in shown
    assert isinstance(s, Settings)
    assert s.secrets() == ["postgresql://postgres.abc:changeme-pw@host:5432/postgres", "FAKE-TOKEN-abcdefghijklmnop", "changeme-pw"]
