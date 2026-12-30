"""Fixed, read-only summaries for the synthetic CLI recording. Never print credentials."""

import argparse
import json
import os
from pathlib import Path

from jobtrace.store import connect, history

parser = argparse.ArgumentParser()
parser.add_argument("view", choices=["counts", "state", "evidence", "history", "observation"])
args = parser.parse_args()
if args.view == "history":
    for decision in history(os.environ["DATABASE_URL"], "jobicy", "fixture-co", "123456"):
        print(decision["evaluated_interval"].date(), decision["status"], decision["reason"])
elif args.view == "observation":
    report = json.loads(Path("data/observation/latest-report.json").read_bytes())
    print("Seven-day observation:", "elapsed" if report["elapsed_gate_complete"] else "IN PROGRESS")
    print("Started:", report["study"]["started_at"])
    print("First expected:", report["study"]["first_expected_interval"])
    print("End:", report["study"]["exclusive_end"])
    print("Expected source intervals:", report["expected_total"])
    print("Due:", report["due"], "Successful:", report["successful"], "Missing:", report["missing"])
else:
    queries = {
        "counts": """select (select count(*) from jobtrace.attempts) attempts,
                     (select count(*) from jobtrace.observations) observations,
                     (select count(*) from jobtrace.job_state) current_jobs""",
        "state": """select provider,job_id,status,last_valid_status,reason
                    from jobtrace.job_state order by provider,job_id""",
        "evidence": """select s.provider,s.job_id,s.status,o.raw_hash,s.source_time
                       from jobtrace.job_state s join jobtrace.observations o
                       on o.batch_id=s.last_valid_batch and o.job_id=s.job_id
                       order by provider,job_id""",
    }
    with connect(os.environ["DATABASE_URL"]) as conn:
        for row in conn.execute(queries[args.view]).fetchall():
            print(json.dumps(row, default=str))
