"""Load the Kirana Insights serving data (synthetic dataset A) into a Postgres database such as Supabase.

Usage (the connection string is read from the environment and is never written to a file):
    export DATABASE_URL='postgresql://postgres:<password>@db.<project-ref>.supabase.co:5432/postgres'
    ./.venv/bin/python db/load_supabase.py

Reads:  app/data/dataset-A.json, data/raw/A/merchants.parquet, data/raw/A/planted_events.parquet
Writes: the tables in db/schema.sql (replaced on every run, inside one transaction).
"""
import csv
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from worker import guards  # noqa: E402
TABLES = ["planted_events", "insights", "store_outlook", "store_peer", "store_daily",
          "store_hourly", "store_kpis", "stores"]


def write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def build_rows() -> dict[str, tuple[list[str], list[list]]]:
    data = json.loads((ROOT / "app/data/dataset-A.json").read_text(encoding="utf-8"))
    meta = data["meta"]
    labels = {f["store_id"]: f["label"] for f in meta.get("featured", [])}
    con = duckdb.connect()
    merchants = {r[0]: r[1:] for r in con.execute(
        "select merchant_id, locality, city, onboarded_on, is_holdout "
        f"from '{ROOT}/data/raw/A/merchants.parquet'").fetchall()}
    out = {k: [] for k in ["stores", "store_kpis", "store_hourly", "store_daily", "store_peer",
                           "store_outlook", "insights"]}
    for s in data["stores"]:
        sid, k, ch = s["store_id"], s["kpis"], s["charts"]
        loc, city, onboarded, holdout = merchants.get(sid, (None, None, None, False))
        out["stores"].append([sid, s["name"], s.get("area"), city, loc, s.get("size_band"), onboarded,
                              holdout, meta["dataset_id"], meta.get("as_of"), meta.get("data_through"), labels.get(sid)])
        out["store_kpis"].append([sid, k.get("sales_7d_inr"), k.get("sales_prev_7d_inr"), k.get("change_pct"),
                                  k.get("txn_7d"), k.get("avg_ticket_inr"), k.get("unique_customers_7d"),
                                  k.get("repeat_rate_pct")])
        rush = set(ch.get("rush_hours") or [])
        for hour, share in enumerate(ch.get("hourly_share_pct") or []):
            out["store_hourly"].append([sid, hour, share, hour in rush])
        for d in ch.get("daily_28d") or []:
            out["store_daily"].append([sid, d.get("date"), d.get("sales_inr"), d.get("baseline_inr")])
        p, o = s.get("peer") or {}, s.get("outlook") or {}
        out["store_peer"].append([sid, p.get("percentile"), p.get("group_size"), p.get("tier_label"), p.get("movement")])
        out["store_outlook"].append([sid, o.get("low_inr"), o.get("mid_inr"), o.get("high_inr"), o.get("label")])
        for rank, i in enumerate(s.get("insights") or [], start=1):
            out["insights"].append([i["insight_id"], sid, rank, i.get("trigger_id"), i.get("family"), i.get("tone"),
                                    i.get("impact_inr_month"), i.get("impact_label"), i.get("action_title"),
                                    i.get("why_action_works"), i.get("saw_title"), i.get("saw_evidence"),
                                    i.get("samjhiye"), json.dumps(i.get("key_numbers") or {})])
    events = con.execute("select merchant_id, is_holdout, event_type, trigger_id, should_fire, start_date, end_date, "
                         f"params from '{ROOT}/data/raw/A/planted_events.parquet'").fetchall()
    out["planted_events"] = [list(e) for e in events]
    cols = {
        "stores": "store_id,name,area,city,locality,size_band,onboarded_on,is_holdout,dataset_id,as_of,data_through,featured_label",
        "store_kpis": "store_id,sales_7d_inr,sales_prev_7d_inr,change_pct,txn_7d,avg_ticket_inr,unique_customers_7d,repeat_rate_pct",
        "store_hourly": "store_id,hour,share_pct,is_rush",
        "store_daily": "store_id,day,sales_inr,baseline_inr",
        "store_peer": "store_id,percentile,group_size,tier_label,movement",
        "store_outlook": "store_id,low_inr,mid_inr,high_inr,label",
        "insights": "insight_id,store_id,rank,trigger_id,family,tone,impact_inr_month,impact_label,action_title,"
                    "why_action_works,saw_title,saw_evidence,samjhiye,key_numbers",
        "planted_events": "store_id,is_holdout,event_type,trigger_id,should_fire,start_date,end_date,params",
    }
    return {t: (cols[t].split(","), out[t]) for t in cols}


def run_psql(url: str, script: str) -> None:
    # The URL goes through the environment: on the command line it would show up in `ps`.
    subprocess.run(["psql", "-v", "ON_ERROR_STOP=1", "-q", "-f", script],
                   check=True, env={**os.environ, "PGDATABASE": url})


def main() -> int:
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("Set DATABASE_URL first (see the top of this file).", file=sys.stderr)
        return 1
    try:
        guards.require_project(url, os.environ.get("SUPABASE_PROJECT_REF", ""))
    except guards.WrongProjectError as exc:
        print(f"Refused: {exc}", file=sys.stderr)
        return 1
    try:
        return load(url)
    except subprocess.CalledProcessError as exc:   # its message would repeat the whole command line
        print(f"psql failed with exit code {exc.returncode}.", file=sys.stderr)
        return 1


def load(url: str) -> int:
    tables = build_rows()
    with tempfile.TemporaryDirectory() as tmp:
        lines = ["\\set ON_ERROR_STOP on", "begin;",
                 "truncate " + ", ".join(TABLES) + " restart identity cascade;"]
        for name, (header, rows) in tables.items():
            path = Path(tmp) / f"{name}.csv"
            write_csv(path, header, rows)
            lines.append(f"\\copy {name} ({','.join(header)}) from '{path}' with (format csv, header true)")
        lines.append("commit;")
        script = Path(tmp) / "load.sql"
        script.write_text("\n".join(lines) + "\n", encoding="utf-8")
        run_psql(url, str(ROOT / "db/schema.sql"))
        run_psql(url, str(script))
    for name, (_, rows) in tables.items():
        print(f"{name:15} {len(rows):>7,} rows loaded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
