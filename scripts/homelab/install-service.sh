#!/usr/bin/env bash
# Explicit opt-in: install this project's persistent homelab service after validation.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
scope=${1:-}
if [[ $# -gt 1 || ( -n $scope && $scope != --user ) ]]; then
  echo 'Usage: bash scripts/homelab/install-service.sh [--user]' >&2
  exit 2
fi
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
if [[ $scope == --user ]]; then
  if [[ $(loginctl show-user "$deploy_user" -p Linger --value) != yes ]]; then
    echo 'User service requires existing systemd linger for boot startup.' >&2
    exit 1
  fi
  if [[ $(systemctl show jobtrace.service -p LoadState --value) != not-found ]]; then
    echo 'A system-level jobtrace.service exists; inspect it before installing a user unit.' >&2
    exit 1
  fi
  unit_dir="$HOME/.config/systemd/user"
  unit="$unit_dir/jobtrace.service"
  manager=(systemctl --user)
  installer=(install -m 644)
  verifier=(systemd-analyze --user verify)
  dependencies=
  identity=
  # The user manager cannot order its units after the system Docker service.
  wait_docker="ExecStartPre=/usr/bin/timeout 90 /bin/bash -c 'until /usr/bin/docker info >/dev/null 2>&1; do sleep 2; done'"
  boot_target=default.target
else
  if [[ $(systemctl --user show jobtrace.service -p LoadState --value) != not-found ]]; then
    echo 'A user-level jobtrace.service exists; inspect it before installing a system unit.' >&2
    exit 1
  fi
  unit=/etc/systemd/system/jobtrace.service
  manager=(sudo systemctl)
  installer=(sudo install -m 644)
  verifier=(systemd-analyze verify)
  dependencies=$'Wants=network-online.target\nAfter=network-online.target docker.service\nRequires=docker.service'
  identity=$(printf 'User=%s\nGroup=%s' "$deploy_user" "$deploy_group")
  wait_docker=
  boot_target=multi-user.target
fi
cat > "$candidate" <<EOF
[Unit]
Description=JobTrace homelab Airflow and PostgreSQL
$dependencies
StartLimitIntervalSec=300
StartLimitBurst=5

[Service]
Type=simple
$identity
WorkingDirectory=$PWD
Environment=HOME=$HOME
UMask=0077
$wait_docker
ExecStartPre=/usr/bin/docker compose --env-file $HOME/.config/jobtrace/runtime.env -f $PWD/compose.yaml -f $PWD/compose.homelab.yaml up -d --wait
ExecStart=/bin/bash $PWD/scripts/run-airflow-local.sh
Restart=on-failure
RestartSec=15
TimeoutStopSec=60
KillMode=control-group

[Install]
WantedBy=$boot_target
EOF
"${verifier[@]}" "$candidate"
if [[ -L $unit ]] || { [[ -e $unit ]] && ! cmp -s "$candidate" "$unit"; }; then
  echo 'A different jobtrace.service exists; inspect it before replacing.' >&2
  exit 1
fi
if [[ $scope == --user ]]; then mkdir -p "$unit_dir"; fi
"${installer[@]}" "$candidate" "$unit"
"${manager[@]}" daemon-reload
"${manager[@]}" enable --now jobtrace.service
echo 'Service installed. Verify health before unpausing jobtrace_daily.'
