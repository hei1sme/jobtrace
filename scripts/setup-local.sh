#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ! -e .env ]]; then
  umask 077
  password=$(openssl rand -hex 24)
  printf 'JOBTRACE_DB_PASSWORD=%s\nDATABASE_URL=postgresql://jobtrace:%s@127.0.0.1:55432/jobtrace\n' "$password" "$password" > .env
fi
echo 'Local environment file ready. Load it with: set -a; source .env; set +a'
