"""Run with .venv-airflow; deterministic real DAG run against the *_test application DB."""

import os
from datetime import UTC, datetime, timedelta

from airflow.dag_processing.dagbag import DagBag
from airflow.models.taskinstance import TaskInstance
from airflow.utils.session import create_session

if not os.environ["DATABASE_URL"].endswith("/jobtrace_test"):
    raise SystemExit("DAG test requires disposable jobtrace_test application database")
bag = DagBag(dag_folder="dags")
assert not bag.import_errors, bag.import_errors
dag = bag.dags.get("jobtrace_daily")
assert dag and set(dag.task_ids) == {"greenhouse", "lever", "jobicy", "analytics"}
assert dag.max_active_runs == 1
assert all(t.retries == 2 for t in dag.tasks)
jobicy = dag.get_task("jobicy")
assert jobicy.retry_delay == timedelta(hours=1)
# This synthetic DagRun makes no HTTP requests and can skip the production wait.
jobicy.retry_delay = timedelta(seconds=5)
run = dag.test(
    logical_date=datetime(2026, 11, 4, tzinfo=UTC),
    run_conf={"fixture": True, "retry_probe": True},
)
assert run.state == "success", run.state
with create_session() as session:
    tasks = session.query(TaskInstance).filter_by(dag_id=dag.dag_id, run_id=run.run_id).all()
    assert len(tasks) == 4, "DAG success without all four task instances is not execution evidence"
    assert {t.state for t in tasks} == {"success"}
    assert all(t.try_number >= 2 for t in tasks if t.task_id in ("greenhouse", "lever", "jobicy"))
    print("Executed tasks:", [(t.task_id, t.state, t.try_number) for t in tasks])
print("JOBTRACE_AIRFLOW_RESULT: DAG imports and real fixture retry run passed")
