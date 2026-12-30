# Run JobTrace on a server

A guide for one Ubuntu 24.04 machine (`x86_64` or `aarch64`) with Python 3.12, Docker with Compose v2, and systemd. No
GPU is used. The scripts refuse other systems, root and WSL. Results from the author's server are in
[the study report](HOMELAB_DEPLOYMENT_RESULT.md).

## Install

Ports 55432 (PostgreSQL) and 8089 (Airflow) must be free. From the project folder:

```bash
bash scripts/homelab/setup.sh
```

This creates `.venv` and `.venv-airflow`, a random database password in `~/.config/jobtrace/runtime.env` (mode 600),
a local PostgreSQL container, the tables, and the Airflow metadata. It also runs the tests. It does not start any
schedule. Running it again keeps the password and the data.

Check that a real Airflow run retries correctly. This uses invented data and no network:

```bash
set -a; source .env; set +a
source scripts/airflow-env.sh
DATABASE_URL="${DATABASE_URL%/jobtrace}/jobtrace_test" JOBTRACE_DATABASE=jobtrace_test \
  .venv-airflow/bin/python scripts/check-airflow.py
```

## Start the daily schedule

Read the [source policy](SOURCE_POLICY.md) first. Then install the service and turn on the DAG:

```bash
bash scripts/homelab/install-service.sh --user    # without --user: a system service, needs sudo
.venv-airflow/bin/airflow dags unpause jobtrace_daily
.venv/bin/python scripts/observation-status.py --start    # fixes the dates of a new seven-day study
```

`--user` needs systemd lingering, so that the service starts at boot: `loginctl enable-linger`.

The DAG runs at 00:00 UTC. The service starts at boot and restarts after a failure. Everything listens on 127.0.0.1
only. Do not put Airflow's simple login on the internet. To open the page from another computer, use an SSH tunnel:

```bash
ssh -N -L 8089:127.0.0.1:8089 USER@SERVER
```

## Pause, stop, back up

```bash
.venv-airflow/bin/airflow dags pause jobtrace_daily    # stop collecting, keep the service
systemctl --user stop jobtrace.service                 # stop Airflow, keep the database
```

Never use `docker compose down -v`: it deletes the database.

A useful backup has the `jobtrace` and `airflow_meta` databases and the whole `data/` folder from the same moment, taken
while the service is stopped. Restore it into a separate container and compare row counts and hashes. Do not start
Airflow on the copy, because it would collect again. A dump file alone does not prove that a restore works.
