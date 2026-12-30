#!/usr/bin/env bash
# Source from the project root after loading .env.
export PATH="$PWD/.venv-airflow/bin:$PATH"
export AIRFLOW_HOME="${JOBTRACE_AIRFLOW_HOME:-$PWD/airflow/runtime}"
export AIRFLOW__CORE__DAGS_FOLDER="$PWD/dags"
export AIRFLOW__CORE__LOAD_EXAMPLES=False
export AIRFLOW__CORE__EXECUTOR=LocalExecutor
export AIRFLOW__CORE__DAGS_ARE_PAUSED_AT_CREATION=True
export AIRFLOW__CORE__PARALLELISM=2
export AIRFLOW__CORE__AUTH_MANAGER=airflow.api_fastapi.auth.managers.simple.simple_auth_manager.SimpleAuthManager
export AIRFLOW__DATABASE__SQL_ALCHEMY_CONN="postgresql+psycopg2://jobtrace:${JOBTRACE_DB_PASSWORD}@127.0.0.1:55432/airflow_meta"
export AIRFLOW__API__HOST=127.0.0.1
export AIRFLOW__API__PORT=8089
export AIRFLOW__CORE__EXECUTION_API_SERVER_URL=http://127.0.0.1:8089/execution/
export AIRFLOW__METRICS__STATSD_ON=False
export AIRFLOW__CORE__ENABLE_XCOM_PICKLING=False
export DO_NOT_TRACK=1
