"""Runtime guards for the worker: wrong-project lock and secret redaction."""
from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

import psycopg
from psycopg.conninfo import conninfo_to_dict

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_URL_PASSWORD = re.compile(
    r"(?P<head>[a-z][a-z0-9+.-]*://[^:/@\s]+:)(?P<secret>[^@\s]+)(?P<tail>@)", re.IGNORECASE
)
MASK = "***"


class WrongProjectError(RuntimeError):
    """The database URL does not point at the Supabase project this repo is wired to."""


STRONG_SSLMODES = frozenset({"require", "verify-ca", "verify-full"})
FORBIDDEN_PARAMS = ("hostaddr", "service")
# `postgres` is the owner login; `kirana_worker` is the least-privilege login created by db/worker_role.sql.
ALLOWED_LOGINS = ("postgres", "kirana_worker")
_POOLER_HOST = re.compile(r"aws-\d+-[a-z0-9-]+\.pooler\.supabase\.com")


def _effective_params(database_url: str) -> dict[str, Any]:
    """The connection parameters libpq will really use. Query-string options override the URL authority."""
    try:
        return conninfo_to_dict(database_url)
    except psycopg.ProgrammingError as exc:
        raise WrongProjectError("DATABASE_URL is not a valid PostgreSQL connection string.") from exc


def _refuse(reason: str) -> WrongProjectError:
    return WrongProjectError(f"{reason} Refusing to connect.")


def require_project(database_url: str, project_ref: str) -> None:
    """Refuse to continue unless `database_url` really targets `project_ref` (or a loopback test database).

    The check runs on the parameters libpq will use, with exact host matching: `db.<ref>.supabase.co`, or a
    Supabase pooler host together with the pooler user `postgres.<ref>` or `kirana_worker.<ref>`. Overrides
    that could redirect the connection (`host=` in the query, `hostaddr`, `service`, several hosts) and weak
    TLS modes are refused.
    The message never includes the URL, so a password cannot leak through it.
    """
    if not database_url:
        raise WrongProjectError("DATABASE_URL is empty. Put the connection string in .env.")
    params = _effective_params(database_url)
    host = params.get("host", "").lower()
    for name in FORBIDDEN_PARAMS:
        if name in params:
            raise _refuse(f"DATABASE_URL sets {name!r}, which can redirect the connection.")
    if "," in host or not host:
        raise _refuse("DATABASE_URL must name exactly one host.")
    if host in LOOPBACK_HOSTS:
        return
    if not project_ref:
        raise _refuse("SUPABASE_PROJECT_REF is not set, so the target project cannot be verified.")
    if params.get("sslmode", "require") not in STRONG_SSLMODES:
        raise _refuse(f"DATABASE_URL sets sslmode={params['sslmode']!r}; use require or stronger.")
    direct = host == f"db.{project_ref}.supabase.co"
    allowed_pooler_users = {f"{login}.{project_ref}" for login in ALLOWED_LOGINS}
    pooled = bool(_POOLER_HOST.fullmatch(host)) and params.get("user", "") in allowed_pooler_users
    if not (direct or pooled):
        raise _refuse(f"DATABASE_URL points at host {host!r}, which is not project {project_ref!r}.")


def connect_options(database_url: str) -> dict[str, Any]:
    """Extra psycopg.connect() keywords: TLS is mandatory for anything that is not loopback."""
    host = _effective_params(database_url).get("host", "").lower()
    return {} if host in LOOPBACK_HOSTS else {"sslmode": "require"}


def redact(text: str, secrets: Iterable[str | None] = ()) -> str:
    """Mask known secret values and any password inside a URL, for logs and error messages."""
    cleaned = text
    for secret in sorted((s for s in secrets if s), key=len, reverse=True):
        cleaned = cleaned.replace(secret, MASK)
    return _URL_PASSWORD.sub(lambda m: f"{m['head']}{MASK}{m['tail']}", cleaned)
