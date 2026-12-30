#!/usr/bin/env bash
# Foreground local operation. No scheduler or startup hook is installed.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a
source .env
set +a
source scripts/airflow-env.sh
exec .venv-airflow/bin/python scripts/airflow-supervisor.py
