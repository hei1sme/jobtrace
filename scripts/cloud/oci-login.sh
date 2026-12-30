#!/usr/bin/env bash
# Temporary session authentication; no API-key upload or credentials in the checkout.
set -euo pipefail
cd "$(dirname "$0")/../.."
umask 077
auth_dir="$HOME/.config/jobtrace/oci"
mkdir -p "$auth_dir/sessions"
chmod 700 "$auth_dir" "$auth_dir/sessions"
if [[ -f '/mnt/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe' ]]; then
  export BROWSER="'/mnt/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe' --inprivate %s"
fi
exec .venv-oci/bin/oci session authenticate \
  --region "${JOBTRACE_OCI_REGION:-ap-singapore-1}" \
  --profile-name JOBTRACE --config-location "$auth_dir/config" \
  --token-location "$auth_dir/sessions"
