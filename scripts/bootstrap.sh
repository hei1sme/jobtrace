#!/usr/bin/env bash
# Create .venv with Python 3.12 and the locked dependencies, then a local .env.
# Uses JOBTRACE_BOOTSTRAP_PYTHON if set, otherwise uv, otherwise python3.12.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ! -x .venv/bin/pip ]]; then
  if [[ -z ${JOBTRACE_BOOTSTRAP_PYTHON:-} ]] && command -v uv >/dev/null; then
    uv venv --seed --python 3.12 .venv
  else
    bootstrap_python=${JOBTRACE_BOOTSTRAP_PYTHON:-python3.12}
    "$bootstrap_python" -c 'import sys; assert sys.version_info[:2] == (3, 12), sys.version'
    "$bootstrap_python" -m venv --copies .venv
  fi
fi
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/python -m pip install --no-deps -e .
.venv/bin/python -m pip check
bash scripts/setup-local.sh
