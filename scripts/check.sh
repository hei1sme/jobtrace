#!/usr/bin/env bash
set -euo pipefail
shopt -s nullglob
cd "$(dirname "$0")/.."
: "${JOBTRACE_TEST_DATABASE_URL:?Set a disposable *_test database URL}"
.venv/bin/python -m pip check
.venv/bin/ruff check src tests dags examples scripts/*.py scripts/cloud/*.py
.venv/bin/ruff format --check src tests dags examples scripts/*.py scripts/cloud/*.py
for script in scripts/*.sh; do bash -n "$script"; done
for script in scripts/cloud/*.sh; do bash -n "$script"; done
for script in scripts/homelab/*.sh; do bash -n "$script"; done
.venv/bin/pytest -q
