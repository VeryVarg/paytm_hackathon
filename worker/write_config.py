"""Write app/config.js (public settings for the browser) from SUPABASE_URL and SUPABASE_ANON_KEY.

    ./.venv/bin/python -m worker.write_config

The browser may only ever hold the public anon key. This refuses anything else: a key whose JWT role is
not `anon` (for example a service-role key), a value that is not a JWT, or a URL that is not
https://<project>.supabase.co. On refusal the existing file is left untouched.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import json
import logging
import os
import re
import sys
from pathlib import Path

LOG = logging.getLogger("write_config")
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "app" / "config.js"
URL_PATTERN = re.compile(r"^https://[a-z0-9-]+\.supabase\.co/?$")
JWT_PARTS = 3
PUBLISHABLE = re.compile(r"sb_publishable_[A-Za-z0-9_-]{8,}")


class ConfigWriteError(ValueError):
    """The values cannot safely go into a public file. The message never repeats the key."""


def _jwt_role(token: str) -> str:
    parts = token.split(".")
    if len(parts) != JWT_PARTS:
        raise ConfigWriteError("SUPABASE_ANON_KEY is not a JWT (expected three dot-separated parts)")
    payload = parts[1] + "=" * (-len(parts[1]) % 4)
    try:
        claims = json.loads(base64.urlsafe_b64decode(payload))
    except (binascii.Error, ValueError) as exc:
        raise ConfigWriteError("SUPABASE_ANON_KEY is not a JWT (payload cannot be read)") from exc
    return str(claims.get("role")) if isinstance(claims, dict) else ""


def _check_public_key(key: str) -> None:
    """Only a public key may go in the browser: the legacy anon JWT or a new-style publishable key."""
    if key.startswith("sb_secret_"):
        raise ConfigWriteError("SUPABASE_ANON_KEY is a secret key; only the public key may go in the browser")
    if key.startswith("sb_publishable_"):
        if not PUBLISHABLE.fullmatch(key):
            raise ConfigWriteError("SUPABASE_ANON_KEY looks like a publishable key but is malformed")
        return
    role = _jwt_role(key)
    if role != "anon":
        raise ConfigWriteError(
            f"SUPABASE_ANON_KEY has role {role!r}; only the public 'anon' key may go in the browser"
        )


def render(url: str, anon_key: str) -> str:
    if not URL_PATTERN.match(url or ""):
        raise ConfigWriteError("SUPABASE_URL must look like https://<project>.supabase.co")
    _check_public_key(anon_key or "")
    body = json.dumps({"SUPABASE_URL": url.rstrip("/"), "SUPABASE_ANON_KEY": anon_key}, indent=2)
    return f"window.KIRANA_CONFIG = {body};\n"


def _load_env() -> None:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write app/config.js from .env")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    _load_env()
    try:
        text = render(os.environ.get("SUPABASE_URL", ""), os.environ.get("SUPABASE_ANON_KEY", ""))
    except ConfigWriteError as exc:
        LOG.error("not written: %s", exc)
        return 1
    args.out.write_text(text, encoding="utf-8")
    LOG.info("wrote %s", args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
