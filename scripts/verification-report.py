"""Summarize local check artifacts and fixture/live evidence without copying live source text."""

import json
import os
import platform
from pathlib import Path

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

from jobtrace import RULE_VERSION
from jobtrace.evidence import digest, fixture_capture, software_hash, utcnow

root = Path(__file__).resolve().parents[1]
fixtures = {}
for path in sorted((root / "tests/fixtures").glob("*.json")):
    capture = fixture_capture(path)
    fixtures[path.name] = {
        "fixture_sha256": digest(path.read_bytes()),
        "page_sha256": [digest(page["body"]) for page in capture["pages"]],
    }
with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as conn:
    live = conn.execute("""
        select b.provider,b.board,b.interval_start,b.snapshot_hash,a.observed_at,
               a.manifest_hash,a.manifest_path,count(o.job_id) records,
               count(o.job_id) filter (where o.status='closed') explicitly_closed_records
        from jobtrace.batches b join jobtrace.attempts a using(attempt_id)
        join jobtrace.observations o using(batch_id)
        where not a.synthetic
        group by b.batch_id,a.attempt_id order by b.provider,b.interval_start
    """).fetchall()
    for row in live:  # keep machine paths out of the committed report
        row["manifest_path"] = os.path.relpath(row["manifest_path"], root)
    server_version = conn.execute("show server_version").fetchone()["server_version"]
options = conninfo_to_dict(os.environ["DATABASE_URL"])
options["dbname"] = "airflow_meta"
with psycopg.connect(**options, row_factory=dict_row) as conn:
    airflow = conn.execute("""
        select dr.run_id,dr.logical_date,dr.start_date,dr.end_date,dr.state,
               json_agg(json_build_object('task_id',ti.task_id,'try_number',ti.try_number,
                        'state',ti.state) order by ti.task_id) tasks
        from dag_run dr join task_instance ti on ti.dag_id=dr.dag_id and ti.run_id=dr.run_id
        where dr.dag_id='jobtrace_daily' and dr.state='success' and ti.working_set is true
          and dr.run_type='manual' and dr.conf->>'fixture'='true'
        group by dr.id having count(*)=4 order by dr.id desc limit 1
    """).fetchone()
assert airflow and all(t["state"] == "success" for t in airflow["tasks"]), (
    "no successful four-task Airflow fixture run found"
)
results = json.loads((root / "dbt/target/run_results.json").read_bytes())
report = {
    "generated_at": utcnow(),
    "project_version": "0.1.0",
    "rule_version": RULE_VERSION,
    "software_sha256": software_hash(),
    "python": platform.python_version(),
    "platform": platform.platform(),
    "postgresql": server_version,
    "dependency_locks": {p.name: digest(p.read_bytes()) for p in root.glob("requirements*.lock")},
    "fixtures": fixtures,
    "live_sample": live,
    "airflow_fixture_run": airflow,
    "dbt": {
        "generated_at": results["metadata"]["generated_at"],
        "results": [{"id": r["unique_id"], "status": r["status"]} for r in results["results"]],
    },
    "closure_contract": {
        "provider": "jobicy",
        "rule": "jobicy_explicit_closed",
        "documentation": "https://github.com/Jobicy/remote-jobs-api#batch-status-check",
        "revision": "93de6162ef5669c03408aa93cb8078f6b65eaa55",
        "scope": "Jobicy listing status; not proof a third-party employer filled a vacancy",
        "fixture_sequence": ["jobicy_open.json", "jobicy_closed.json", "jobicy_reopened.json"],
    },
    "open_gates": ["seven-calendar-days-scheduled-history"],
    "note": "Live sample counts are not throughput. Airflow run is synthetic and manual. "
    "Pytest/reproduction/startup commands and logs are recorded in VERIFICATION.md.",
}
path = root / "docs/verification.json"
path.write_text(json.dumps(report, indent=2, default=str) + "\n")
print(f"Wrote {path}; {len(fixtures)} fixtures; {len(live)} live batches")
