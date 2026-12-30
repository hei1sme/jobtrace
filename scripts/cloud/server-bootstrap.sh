#!/usr/bin/env bash
# Run only on the new Ubuntu 24.04 OCI VM after SSH host-key verification and bundle transfer.
set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ $(uname -m) != aarch64 ]] || ! grep -q 'VERSION_ID="24.04"' /etc/os-release; then
  echo 'Expected the designated Ubuntu 24.04 ARM64 cloud VM' >&2
  exit 1
fi
sudo apt-get update
sudo apt-get install -y python3.12-venv docker.io docker-compose-v2
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/python -m pip install --no-deps -e .
.venv/bin/python -m pip check
python3.12 -m venv .venv-airflow
.venv-airflow/bin/python -m pip install -r requirements-airflow.lock
.venv-airflow/bin/python -m pip check
umask 077
runtime_dir="$HOME/.config/jobtrace"
mkdir -p "$runtime_dir"
if [[ ! -e "$runtime_dir/runtime.env" ]]; then
  password=$(openssl rand -hex 24)
  printf 'JOBTRACE_DB_PASSWORD=%s\nDATABASE_URL=postgresql://jobtrace:%s@127.0.0.1:55432/jobtrace\n' \
    "$password" "$password" > "$runtime_dir/runtime.env"
fi
if [[ ! -e .env && ! -L .env ]]; then ln -s "$runtime_dir/runtime.env" .env; fi
set -a; source .env; set +a
sudo docker compose --env-file "$runtime_dir/runtime.env" up -d --wait
.venv/bin/python scripts/setup-databases.py
.venv/bin/jobtrace migrate
export JOBTRACE_TEST_DATABASE_URL="${DATABASE_URL%/jobtrace}/jobtrace_test"
bash scripts/check.sh
source scripts/airflow-env.sh
.venv-airflow/bin/airflow db migrate
echo 'Cloud runtime installed and fixtures checked. Scheduling is paused until final validation.'
echo 'Access Airflow through an SSH tunnel; keep its API and PostgreSQL on loopback.'
