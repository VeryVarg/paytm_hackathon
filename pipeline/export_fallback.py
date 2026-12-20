"""Write the offline fallback the page ships with: the 3 live shops, template text, as `app/data/dataset-A.*`.

    ./.venv/bin/python pipeline/export_fallback.py

The live page reads Supabase. This copy is only what it shows when Supabase cannot be reached (and when the
page is opened straight from disk), so it is built from the saved baseline: the exact entries the worker is
proven, by `worker.run --check-parity`, to reproduce.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
BASELINE = ROOT / "tests" / "fixtures" / "baseline_dataset_A_3shops.json"
APP_DATA = ROOT / "app" / "data"
SCRIPT_HEAD = "window.KIRANA_DATASETS = window.KIRANA_DATASETS || {};\n"
LOG = logging.getLogger("export_fallback")


def _write(path: Path, text: str) -> None:
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def export(payload: dict[str, Any], out_dir: Path = APP_DATA) -> None:
    """Write `dataset-A.json` and its `<script>` twin for `payload` into `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=True, separators=(",", ":"))
    _write(out_dir / "dataset-A.json", text)
    _write(out_dir / "dataset-A.js", f'{SCRIPT_HEAD}window.KIRANA_DATASETS["A"] = {text};\n')


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    payload = json.loads(BASELINE.read_text(encoding="utf-8"))
    export(payload)
    LOG.info("wrote %d shops to %s", len(payload["stores"]), APP_DATA.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
