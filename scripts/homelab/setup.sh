#!/usr/bin/env bash
# Run as the dedicated deployment user on the designated homelab, not the laptop.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
if [[ $EUID == 0 ]] || grep -qi microsoft /proc/sys/kernel/osrelease; then
  echo 'Run as a non-root deployment user on the homelab, not laptop WSL.' >&2
  exit 1
fi
source /etc/os-release
if [[ ${ID:-} != ubuntu || ${VERSION_ID:-} != 24.04 ]]; then
  echo 'This setup supports Ubuntu 24.04. Inspect/adapt other releases first.' >&2
  exit 1
fi
case $(uname -m) in x86_64|aarch64) ;; *) echo 'Unsupported architecture' >&2; exit 1 ;; esac
for tool in python3.12 docker openssl; do command -v "$tool" >/dev/null; done
python3.12 -c 'import sys; assert sys.version_info[:2] == (3, 12)'
docker version >/dev/null
docker compose version >/dev/null

# Never reuse another checkout's identically named Compose project by accident.
while IFS= read -r container; do
  owner=$(docker inspect --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' "$container")
  if [[ $owner != "$PWD" ]]; then
    echo 'An existing jobtrace Docker project belongs to another checkout; inspect it first.' >&2
    exit 1
  fi
done < <(docker ps -aq --filter label=com.docker.compose.project=jobtrace)

runtime_dir="$HOME/.config/jobtrace"
mkdir -p "$runtime_dir"
chmod 700 "$runtime_dir"
if [[ -e .env || -L .env ]]; then
  if [[ ! -L .env || $(readlink -f .env) != "$runtime_dir/runtime.env" ]]; then
    echo 'Existing .env is not the managed homelab symlink; inspect without overwriting.' >&2
    exit 1
  fi
fi
if [[ -L "$runtime_dir/runtime.env" ]]; then
  echo 'Refusing a symlink for the runtime secret file.' >&2
  exit 1
fi
if [[ ! -e "$runtime_dir/runtime.env" ]]; then
  password=$(openssl rand -hex 24)
  printf 'JOBTRACE_DB_PASSWORD=%s\nDATABASE_URL=postgresql://jobtrace:%s@127.0.0.1:55432/jobtrace\n' \
    "$password" "$password" > "$runtime_dir/runtime.env"
  printf 'JOBTRACE_AIRFLOW_HOME=%q\n' "$runtime_dir/airflow" >> "$runtime_dir/runtime.env"
fi
chmod 600 "$runtime_dir/runtime.env"
if [[ ! -L .env ]]; then ln -s "$runtime_dir/runtime.env" .env; fi

JOBTRACE_BOOTSTRAP_PYTHON=$(command -v python3.12) bash scripts/bootstrap.sh
if [[ ! -x .venv-airflow/bin/python ]]; then python3.12 -m venv .venv-airflow; fi
.venv-airflow/bin/python -m pip install -r requirements-airflow.lock
.venv-airflow/bin/python -m pip check
set -a; source .env; set +a
docker compose -f compose.yaml -f compose.homelab.yaml up -d --wait
.venv/bin/python scripts/setup-databases.py
.venv/bin/jobtrace migrate
export JOBTRACE_TEST_DATABASE_URL="${DATABASE_URL%/jobtrace}/jobtrace_test"
bash scripts/check.sh
source scripts/airflow-env.sh
.venv-airflow/bin/airflow db migrate
echo 'Homelab runtime initialized. Airflow scheduling has not been started.'
echo 'Follow docs/HOMELAB.md to validate, install the service, and start a new study.'
