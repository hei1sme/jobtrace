"""Four invented days through the real parser, loader and state rules. No network access.

Uses its own database, `jobtrace_example`, and a temporary evidence folder.
"""

import os
import tempfile
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from jobtrace.evidence import fixture_capture, save_capture
from jobtrace.pipeline import ingest
from jobtrace.store import connect, history, migrate

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
DATABASE = "jobtrace_example"
# (day, what happens, fixture)
EVENTS = [
    (1, "feed lists two jobs", "greenhouse_open"),
    (1, "status check says active", "jobicy_open"),
    (2, "feed times out", "greenhouse_timeout"),
    (2, "status check says closed", "jobicy_closed"),
    (3, "complete feed, one job is missing", "greenhouse_missing"),
    (3, "status check says active again", "jobicy_reopened"),
    (4, "feed lists two jobs again", "greenhouse_open"),
    (1, "day 1 is processed a second time", "greenhouse_open"),
]
JOBS = [("greenhouse", "101"), ("greenhouse", "202"), ("jobicy", "123456")]


def run(dsn, data_dir):
    """Ingest every event; return the event log, each job's daily states, and row counts."""
    log = []
    for day, event, name in EVENTS:
        capture = fixture_capture(FIXTURES / f"{name}.json", f"2026-11-0{day}T00:00:00Z")
        result = ingest(dsn, data_dir, save_capture(data_dir, capture))
        log.append((day, capture["provider"], event, result["health"]))
    timeline = {}
    for provider, job_id in JOBS:
        for state in history(dsn, provider, "fixture-co", job_id):
            day = state["evaluated_interval"].day
            timeline[provider, job_id, day] = (state["status"], state["reason"])
    with connect(dsn) as conn:
        counts = conn.execute(
            """select (select count(*) from jobtrace.attempts) attempts,
                      (select count(*) from jobtrace.batches) batches,
                      (select count(*) from jobtrace.observations) observations"""
        ).fetchone()
    return log, timeline, counts


def main():
    options = conninfo_to_dict(os.environ["DATABASE_URL"])
    with psycopg.connect(**{**options, "dbname": "postgres"}, autocommit=True) as conn:
        name = sql.Identifier(DATABASE)
        conn.execute(sql.SQL("drop database if exists {}").format(name))
        conn.execute(sql.SQL("create database {}").format(name))
    dsn = make_conninfo(**{**options, "dbname": DATABASE})
    migrate(dsn)
    with tempfile.TemporaryDirectory() as folder:
        log, timeline, counts = run(dsn, Path(folder))
    print("All data below is invented.\n\nWhat happened")
    for day, provider, event, health in log:
        print(f"  day {day}  {provider:<10}  {event:<34}  {health}")
    print("\nWhat JobTrace concluded")
    for (provider, job_id, day), (status, reason) in timeline.items():
        print(f"  day {day}  {provider:<10}  {job_id:<6}  {status:<9}  {reason}")
    print(
        f"\n{counts['attempts']} attempts, {counts['batches']} published batches, "
        f"{counts['observations']} observations. The repeated day added an attempt, not data."
    )


if __name__ == "__main__":
    main()
