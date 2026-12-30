#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
docker version >/dev/null
docker compose up -d --wait
set -a; source .env; set +a
source scripts/airflow-env.sh
.venv/bin/jobtrace migrate
mkdir -p airflow/runtime
.venv-airflow/bin/airflow db migrate > airflow/runtime/observation-migrate.log 2>&1
if ! systemctl --user is-active --quiet jobtrace-observation.service; then
  systemd-run --user --unit=jobtrace-observation --collect \
    --property=Restart=no \
    --property=RuntimeMaxSec=8d --property=TimeoutStopSec=30s \
    --working-directory="$PWD" /bin/bash "$PWD/scripts/observation-service.sh"
fi
.venv/bin/python - <<'PY'
import json,time,urllib.request,urllib.error
deadline=time.monotonic()+60
while time.monotonic()<deadline:
    try:
        with urllib.request.urlopen('http://127.0.0.1:8089/api/v2/monitor/health',timeout=3) as r:
            health=json.load(r)
        if all(health.get(k,{}).get('status')=='healthy'
               for k in ('metadatabase','scheduler','dag_processor')):
            break
    except (OSError,urllib.error.URLError):
        pass
    time.sleep(1)
else:
    raise SystemExit('Airflow did not become healthy; inspect the private local service log')
PY
.venv-airflow/bin/airflow dags unpause jobtrace_daily
.venv/bin/python scripts/observation-status.py --start
