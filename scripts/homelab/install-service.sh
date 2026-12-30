#!/usr/bin/env bash
# Explicit opt-in: install this project's persistent homelab service after validation.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
if [[ $EUID == 0 ]] || grep -qi microsoft /proc/sys/kernel/osrelease; then
  echo 'Run as the non-root homelab deployment user, not laptop WSL.' >&2
  exit 1
fi
for path in "$PWD" "$HOME"; do
  if [[ ! $path =~ ^/[a-zA-Z0-9_./-]+$ ]]; then
    echo 'Use a deployment path without spaces or systemd special characters.' >&2
    exit 1
  fi
done
deploy_user=$(id -un)
deploy_group=$(id -gn)
if [[ ! $deploy_user =~ ^[a-zA-Z0-9_-]+$ || ! $deploy_group =~ ^[a-zA-Z0-9_-]+$ ]]; then
  echo 'Unsupported account name for the unit template.' >&2
  exit 1
fi
[[ -x .venv-airflow/bin/airflow && -f "$HOME/.config/jobtrace/runtime.env" ]]
[[ $(command -v docker) == /usr/bin/docker ]]
docker version >/dev/null
if systemctl --user is-active --quiet jobtrace-observation.service; then
  echo 'Stop the competing observation service before installing this service.' >&2
  exit 1
fi
candidate=$(mktemp --suffix=.service)
trap 'rm -f "$candidate"' EXIT
cat > "$candidate" <<EOF
[Unit]
Description=JobTrace homelab Airflow and PostgreSQL
Wants=network-online.target
After=network-online.target docker.service
Requires=docker.service
StartLimitIntervalSec=300
StartLimitBurst=5

[Service]
Type=simple
User=$deploy_user
Group=$deploy_group
WorkingDirectory=$PWD
Environment=HOME=$HOME
UMask=0077
ExecStartPre=/usr/bin/docker compose --env-file $HOME/.config/jobtrace/runtime.env -f $PWD/compose.yaml -f $PWD/compose.homelab.yaml up -d --wait
ExecStart=/bin/bash $PWD/scripts/run-airflow-local.sh
Restart=on-failure
RestartSec=15
TimeoutStopSec=60
KillMode=control-group

[Install]
WantedBy=multi-user.target
EOF
systemd-analyze verify "$candidate"
unit=/etc/systemd/system/jobtrace.service
if sudo test -e "$unit" && ! sudo cmp -s "$candidate" "$unit"; then
  echo 'A different jobtrace.service exists; inspect it before replacing.' >&2
  exit 1
fi
sudo install -m 644 "$candidate" "$unit"
sudo systemctl daemon-reload
sudo systemctl enable --now jobtrace.service
echo 'Service installed. Verify health before unpausing jobtrace_daily.'
