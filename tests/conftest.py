"""Shared fixtures. `pg_db` starts a throwaway local PostgreSQL (Homebrew server binaries) with our schema."""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import tempfile
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "tests" / "fixtures" / "baseline_dataset_A_3shops.json"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="session")
def pg_server() -> Iterator[dict[str, Any]]:
    if shutil.which("initdb") is None or shutil.which("pg_ctl") is None:
        pytest.skip("local PostgreSQL server binaries (initdb, pg_ctl) not found")
    base = Path(tempfile.mkdtemp(prefix="kirana-pg-"))
    data, port = base / "data", _free_port()
    env = {**os.environ, "LC_ALL": "en_US.UTF-8"}  # Postgres 18 on macOS refuses to start without a valid locale
    subprocess.run(["initdb", "-D", str(data), "-U", "postgres", "-A", "trust", "-E", "UTF8"],
                   check=True, capture_output=True, env=env)
    options = f"-p {port} -c listen_addresses=127.0.0.1 -c unix_socket_directories={base}"
    subprocess.run(["pg_ctl", "-D", str(data), "-o", options, "-l", str(base / "pg.log"), "-w", "start"],
                   check=True, capture_output=True, env=env)
    admin = f"host=127.0.0.1 port={port} user=postgres dbname=postgres"
    try:
        with psycopg.connect(admin, autocommit=True) as conn:
            conn.execute("create role anon nologin")
            conn.execute("create role authenticated nologin")
        yield {"admin": admin, "port": port}
    finally:
        subprocess.run(["pg_ctl", "-D", str(data), "-m", "immediate", "stop"], capture_output=True)
        shutil.rmtree(base, ignore_errors=True)


@pytest.fixture
def pg_db(pg_server: dict[str, Any]) -> Iterator[str]:
    """A fresh database with db/schema.sql and db/live.sql applied. Yields its connection string."""
    name = f"t_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(pg_server["admin"], autocommit=True) as conn:
        conn.execute(f'create database "{name}"')
    dsn = pg_server["admin"].replace("dbname=postgres", f"dbname={name}")
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute("create publication supabase_realtime")
        conn.execute((ROOT / "db" / "schema.sql").read_text())
        conn.execute((ROOT / "db" / "live.sql").read_text())
    try:
        yield dsn
    finally:
        with psycopg.connect(pg_server["admin"], autocommit=True) as conn:
            conn.execute(f'drop database "{name}" with (force)')


@pytest.fixture
def baseline() -> dict[str, Any]:
    """The 3 shops' dataset entries captured from the 400-shop run (Stage 0)."""
    return json.loads(BASELINE.read_text())
