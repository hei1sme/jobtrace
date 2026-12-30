"""Daily local pipeline. DAG parsing performs no I/O, networking, or environment mutation."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from airflow.sdk import dag, get_current_context, task

PROJECT = Path(__file__).resolve().parents[1]


@dag(
    dag_id="jobtrace_daily",
    schedule="0 0 * * *",
    start_date=datetime(2026, 11, 1, tzinfo=UTC),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(seconds=5)},
    params={"fixture": False, "retry_probe": False},
    tags=["local", "public-job-feeds"],
)
def jobtrace_daily():
    @task
    def source(provider, board):
        import json
        import os
        import subprocess

        context = get_current_context()
        interval = context["data_interval_start"].isoformat()
        fixture = context["params"]["fixture"] is True
        probe = fixture and context["params"]["retry_probe"] is True
        # Retry uses the same interval. The collector enforces source-specific polling limits.
        arguments = (
            [
                "fixture",
                str(PROJECT / "tests" / "fixtures" / f"{provider}_open.json"),
                "--interval",
                interval,
            ]
            if fixture
            else ["collect", provider, board, "--interval", interval]
        )
        result = subprocess.run(
            [str(PROJECT / ".venv" / "bin" / "jobtrace"), *arguments],
            cwd=PROJECT,
            env=os.environ.copy(),
            text=True,
            capture_output=True,
            check=True,
        )
        evidence = json.loads(result.stdout)
        if probe and context["ti"].try_number == 1:
            # Deliberate post-commit failure tests idempotent Airflow task retries.
            raise RuntimeError("synthetic retry probe after committed fixture publication")
        return {"capture": evidence["capture"], "snapshot_hash": evidence["snapshot_hash"]}

    @task
    def analytics():
        import os
        import subprocess

        subprocess.run(
            [
                str(PROJECT / ".venv" / "bin" / "dbt"),
                "build",
                "--project-dir",
                str(PROJECT / "dbt"),
                "--profiles-dir",
                str(PROJECT / "dbt"),
                "--select",
                "+current_jobs",
                "run_health",
            ],
            cwd=PROJECT,
            env=os.environ.copy(),
            check=True,
        )

    greenhouse = source.override(task_id="greenhouse")("greenhouse", "greenhouse")
    lever = source.override(task_id="lever")("lever", "leverdemo")
    jobicy = source.override(task_id="jobicy", retry_delay=timedelta(hours=1))(
        "jobicy", "tracked-sample"
    )
    [greenhouse, lever, jobicy] >> analytics()


pipeline = jobtrace_daily()
