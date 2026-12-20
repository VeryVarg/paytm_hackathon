"""List the files the guardrails inspect: everything git tracks plus new files git does not ignore."""
from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAX_SCAN_BYTES = 2_000_000
BINARY_SUFFIXES = frozenset({
    ".parquet", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".woff", ".woff2",
    ".pdf", ".pptx", ".duckdb", ".zip", ".mp4", ".mov",
})
NEW_CODE_GLOBS = (
    "worker/*.py", "pipeline/llm_text.py", "pipeline/peer_reference.py", "pipeline/capture_baseline.py",
    "pipeline/export_fallback.py",
    "db/load_payments.py", "db/cleanup.py",
)


def repo_files() -> list[Path]:
    """Tracked files plus untracked, non-ignored files, so a leak is caught before `git add`."""
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=ROOT, capture_output=True, check=True,
    ).stdout
    paths = (ROOT / name for name in out.decode().split("\0") if name)
    return sorted(p for p in paths if p.is_file())


def text_files() -> list[Path]:
    return [p for p in repo_files()
            if p.suffix.lower() not in BINARY_SUFFIXES and p.stat().st_size <= MAX_SCAN_BYTES]


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def new_code_files() -> list[Path]:
    """The modules written for the live-payments build, as they appear on disk."""
    found: set[Path] = set()
    for pattern in NEW_CODE_GLOBS:
        found.update(ROOT.glob(pattern))
    return sorted(found)


def git_ignored(relative_path: str) -> bool:
    result = subprocess.run(["git", "check-ignore", "-q", relative_path], cwd=ROOT)
    return result.returncode == 0
