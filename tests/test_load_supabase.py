"""db/load_supabase.py is the old one-shot loader. It must not write to the wrong project or leak the password."""
from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path
from typing import Any

import pytest

from tests.guardrails.repo_files import ROOT

REF = "dabtuegtunxzbuwxmuyf"
OTHER = "postgresql://postgres.otherproject:changeme-pw@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
RIGHT = f"postgresql://postgres:changeme-pw@db.{REF}.supabase.co:5432/postgres"


def load_module() -> Any:
    spec = importlib.util.spec_from_file_location("load_supabase", ROOT / "db" / "load_supabase.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_url_for_another_project_is_refused_before_any_data_is_read(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    module = load_module()
    monkeypatch.setenv("DATABASE_URL", OTHER)
    monkeypatch.setenv("SUPABASE_PROJECT_REF", REF)
    monkeypatch.setattr(module, "build_rows", lambda: pytest.fail("data was read before the project check"))

    code = module.main()

    assert code == 1
    assert "changeme-pw" not in capsys.readouterr().err


def test_psql_gets_the_url_through_the_environment_not_the_command_line(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    module = load_module()
    seen: dict[str, Any] = {}

    def fake_run(argv: list[str], **kwargs: Any) -> None:
        seen["argv"], seen["env"] = argv, kwargs.get("env", {})

    monkeypatch.setattr(subprocess, "run", fake_run)

    module.run_psql(RIGHT, str(tmp_path / "x.sql"))

    assert "changeme-pw" not in " ".join(seen["argv"]), "the password would be visible in `ps`"
    assert seen["env"].get("PGDATABASE") == RIGHT


def test_a_failing_psql_never_prints_the_command_line(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    module = load_module()
    monkeypatch.setenv("DATABASE_URL", RIGHT)
    monkeypatch.setenv("SUPABASE_PROJECT_REF", REF)
    monkeypatch.setattr(module, "build_rows", lambda: {})

    def boom(url: str, script: str) -> None:
        raise subprocess.CalledProcessError(2, ["psql", url, "-f", script])

    monkeypatch.setattr(module, "run_psql", boom)

    code = module.main()

    assert code == 1
    assert "changeme-pw" not in capsys.readouterr().err
