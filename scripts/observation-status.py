"""Freeze the expected source schedule and reconcile real scheduled task outcomes."""

import argparse
import json
import os
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

from jobtrace.collector import ALLOWLIST
from jobtrace.evidence import canonical, immutable, utcnow

parser = argparse.ArgumentParser()
parser.add_argument("--start", action="store_true")
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
path = root / "data/observation/study.json"
if args.start and not path.exists():
    with urllib.request.urlopen(
        "http://127.0.0.1:8089/api/v2/monitor/health", timeout=5
    ) as response:
        health = json.load(response)
    if any(
        health[k]["status"] != "healthy" for k in ("metadatabase", "scheduler", "dag_processor")
    ):
        raise SystemExit("Observation services are not healthy yet; rerun --start after startup")
    first = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    immutable(
        path,
        canonical(
            {
                "started_at": utcnow(),
                "first_expected_interval": first.isoformat(),
                "exclusive_end": (first + timedelta(days=7)).isoformat(),
                "sources": sorted([list(s) for s in ALLOWLIST]),
                "expected_source_intervals": 7 * len(ALLOWLIST),
                "schedule": "0 0 * * * UTC",
                "dag_id": "jobtrace_daily",
                "note": "Manual/test runs excluded. Missing scheduled runs can include "
                "host or service downtime.",
            }
        ),
    )
if not path.exists():
    raise SystemExit("No study manifest exists. Start healthy services first.")
study = json.loads(path.read_bytes())
options = conninfo_to_dict(os.environ["DATABASE_URL"])
options["dbname"] = "airflow_meta"
with psycopg.connect(**options, row_factory=dict_row) as conn:
    rows = conn.execute(
        """
        select dr.run_id, dr.logical_date, dr.run_type, dr.state as dag_state,
               ti.task_id,ti.state as task_state,ti.try_number
        from dag_run dr join task_instance ti using(dag_id,run_id)
        where dr.dag_id='jobtrace_daily' and dr.run_type='scheduled'
          and dr.logical_date >= %s and dr.logical_date < %s and ti.working_set is true
        order by dr.logical_date,ti.task_id
    """,
        (study["first_expected_interval"], study["exclusive_end"]),
    ).fetchall()
now = datetime.now(UTC)
first = datetime.fromisoformat(study["first_expected_interval"])
intervals = []
for day in range(7):
    interval = first + timedelta(days=day)
    for provider, board in study["sources"]:
        matches = [r for r in rows if r["logical_date"] == interval and r["task_id"] == provider]
        row = matches[-1] if matches else None
        state = row["task_state"] if row else None
        if state == "success" and row["dag_state"] != "success":
            state = "pipeline_incomplete"
        intervals.append(
            {
                "provider": provider,
                "board": board,
                "interval_start": interval,
                "outcome": state or ("missing" if interval < now else "not_due"),
                "run_id": row["run_id"] if row else None,
                "attempts": row["try_number"] if row else 0,
            }
        )
report = {
    "checked_at": now.isoformat(),
    "study": study,
    "elapsed_gate_complete": now >= datetime.fromisoformat(study["exclusive_end"]),
    "expected_total": len(intervals),
    "due": sum(i["interval_start"] <= now for i in intervals),
    "attempted": sum(i["attempts"] > 0 for i in intervals),
    "successful": sum(i["outcome"] == "success" for i in intervals),
    "missing": sum(i["outcome"] == "missing" for i in intervals),
    "intervals": intervals,
}
output = root / "data/observation/latest-report.json"
output.write_text(json.dumps(report, indent=2, default=str) + "\n")
print(json.dumps({k: v for k, v in report.items() if k != "intervals"}, indent=2))
