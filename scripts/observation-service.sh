#!/usr/bin/env bash
# Deliberately started for the authorized observation study; no boot hook is installed.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p airflow/runtime
exec bash scripts/run-airflow-local.sh >> airflow/runtime/observation-service.log 2>&1
