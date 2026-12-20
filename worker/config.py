"""Worker settings, read once from the environment (loaded from .env by the entry point)."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit

DEFAULT_MODEL = "gpt-6-luna"
DEFAULT_MAX_CALLS = 12
DEFAULT_TIMEOUT_S = 20.0
DEFAULT_POLL_S = 10
OFF_VALUES = frozenset({"off", "0", "false", "no"})


class ConfigError(ValueError):
    """A setting is missing or malformed. The message names the variable, never its value."""


@dataclass(frozen=True)
class Settings:
    project_ref: str
    llm_model: str
    llm_enabled: bool
    llm_max_calls: int
    llm_timeout_s: float
    poll_interval_s: int
    database_url: str = field(default="", repr=False)
    openai_api_key: str = field(default="", repr=False)

    def secrets(self) -> list[str]:
        """Every secret value, for `guards.redact`. Includes the password parsed out of the URL."""
        password = urlsplit(self.database_url).password if self.database_url else None
        return [s for s in (self.database_url, self.openai_api_key, password) if s]

    def __str__(self) -> str:
        return repr(self)


def _number(env: Mapping[str, str], name: str, default: float, cast: type, minimum: float) -> float:
    raw = env.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = cast(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be a number") from exc
    if value < minimum:
        raise ConfigError(f"{name} must be at least {minimum}")
    return value


def load_settings(env: Mapping[str, str], require_database: bool = False) -> Settings:
    database_url = env.get("DATABASE_URL", "")
    if require_database and not database_url:
        raise ConfigError("DATABASE_URL is required. Put it in .env")
    api_key = env.get("OPENAI_API_KEY", "")
    switch_on = env.get("KIRANA_LLM", "on").strip().lower() not in OFF_VALUES
    return Settings(
        project_ref=env.get("SUPABASE_PROJECT_REF", ""),
        llm_model=env.get("LLM_MODEL") or DEFAULT_MODEL,
        llm_enabled=switch_on and bool(api_key),
        llm_max_calls=int(_number(env, "KIRANA_LLM_MAX_CALLS", DEFAULT_MAX_CALLS, int, 0)),
        llm_timeout_s=float(_number(env, "LLM_TIMEOUT_S", DEFAULT_TIMEOUT_S, float, 1)),
        poll_interval_s=int(_number(env, "WORKER_POLL_S", DEFAULT_POLL_S, int, 1)),
        database_url=database_url,
        openai_api_key=api_key,
    )
