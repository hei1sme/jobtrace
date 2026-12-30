# Laptop observation study — final reconciliation

Reconciled **10 December 2026 at 13:56 UTC / 20:56 Asia/Saigon**, by reading the
existing laptop PostgreSQL volume, Airflow metadata, application attempts/batches
and preserved evidence. This is independent laptop evidence, not the reported
homelab result. [Machine-readable result](laptop-study-report.json).

## Window and outcome

The original manifest is unchanged: inclusive **17 November 2026, 00:00 UTC**,
exclusive **24 November 2026, 00:00 UTC** (07:00 Vietnam on each date), three
sources per daily interval. Manifest SHA-256:
`300b16ba942921c0046375d4da7d7bae7cbc184056b3561ee59fd6b0ab2edb98`.

| Measure | Final result |
| --- | --- |
| Expected scheduled DAG runs | 7 |
| Present / attempted scheduled DAG runs | 1 |
| Successful scheduled DAG runs | **1/7 expected** |
| Failed recorded scheduled DAG runs | 0 |
| Missed scheduled DAG runs | **6/7 expected** |
| Expected source intervals | 21 |
| Attempted / end-to-end successful source intervals | **3/21** |
| Missing source intervals | **18/21** |
| Observation wall-time elapsed | Yes |

Zero failed recorded runs does not mean a reliable seven-day service: six runs
are absent. Reconciliation is complete, but collection coverage was incomplete.
No backfill, manual rerun, new study window or homelab data was substituted.

| Logical interval date (UTC, 07:00 Vietnam) | Scheduled run | Successful source intervals |
| --- | --- | --- |
| 17 November | Success, late recovery | 3/3 |
| 18 November | Missing | 0/3 |
| 19 November | Missing | 0/3 |
| 20 November | Missing | 0/3 |
| 21 November | Missing | 0/3 |
| 22 November | Missing | 0/3 |
| 23 November | Missing | 0/3 |

## Actual run and evidence

The only measured scheduled run is
`scheduled__2026-11-17T00:00:00+00:00`. It started **17 November 06:26:55.800587 UTC**
and ended **06:27:08.835653 UTC**. Analytics, Greenhouse, Lever and Jobicy all
finished successfully on try 1. The source intervals each have a complete,
nonsynthetic collection attempt and published batch. The 16 November scheduled
startup run and manual fixture run are outside the measured logical window.

Verified three attempt manifests against database hashes, three capture files
against their content hashes, the separate semantic snapshot hashes, four
distinct raw objects against SHA-256, and all three receipts against attempt IDs
with `publication=complete`. All checks passed. The recorded application/rule
version is `jobtrace-v1`; each attempt records software hash
`b5fc70ab981cc3005163f0f06817dbb9247bea2d3706bf7c109797cf0e43f840`.

The durable audit directory is ignored/private:
`data/observation/reconciliation/20261210T135653Z/`. It contains the final
report, original prior report/manifest/incidents, complete relevant attempt/batch
rows, DagRun/task exports, integrity checks and a summary. Exact artifact hashes
and attempt/capture references are in the machine-readable result. Raw source
bodies and credentials are not copied into docs or the closeout handoff.

## Failure and downtime limits

The retained incident at **17 November 06:26:47 UTC** records services found
stopped, unknown interruption duration, and restart without resetting dates.
The late successful run follows that recovery. No measured scheduled runs or
application attempts exist for 18–23 November in the inspected database; the
metadata export also includes all available JobTrace DagRuns to check scope.

The exact cause/start/end of the later gaps is not established. The inactive
transient unit and stopped database observed on 10 December are current-state
facts, not proof of when they stopped or of continuous host downtime. Do not
attribute every missing day to sleep, power loss or the eight-day cap without
additional historical evidence. Lost task evidence, if discovered later, should
be handled as an explicitly revised reconciliation rather than silently replaced.

## Reconciliation method and final state

The original volume `jobtrace_postgres_data` was verified present (created
16 November). Only its existing
container was resumed; no empty replacement volume/database
was created. Airflow/scheduler were not started, no live HTTP collections ran,
and audit connections used `default_transaction_read_only=on`. The original
study hash was checked before/after. Old reports were retained before refreshing.

The audit used a local helper script (not published) that ran `scripts/observation-status.py` and compared its
counts with read-only queries on Airflow runs, tasks and application tables. It followed each attempt manifest's
`capture_path` and `capture_hash`; the semantic snapshot hash is a different value.

On 30 December 2026 the saved files were checked again: the study manifest hash matches, all 10 raw files match
their SHA-256 names, and the three attempts of 17 November load and parse (21 Greenhouse, 10 Lever demo and 3
Jobicy records). The database itself was not opened again.

After exports/checks completed, the existing PostgreSQL container was stopped
again. The observation unit remains inactive. No study was restarted.

## Acceptance interpretation

The laptop's seven-day window is fully accounted for with poor availability:
1 successful and 6 missed runs. It must not be described as seven successful
days. Keep this result separate from the [server study](HOMELAB_DEPLOYMENT_RESULT.md).
