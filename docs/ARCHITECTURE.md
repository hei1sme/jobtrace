# Architecture and decisions

## Runtime and evidence

Python 3.12 runs in a project `.venv`; Airflow has its own environment, to keep its version
constraints away from dbt. PostgreSQL 17 runs in Docker, published only at 127.0.0.1:55432.

The collector performs allowlisted HTTPS GETs, refuses redirects, caps response
bytes, times out, and spaces requests. Successful pages are pinned per logical
interval under a file lock. Replay reads saved captures without network access.
`data/raw/<sha256>.bin` holds actual response bytes; captures refer to those hashes.
Attempt manifests precede publication. A separate receipt records successful or
conflicting publication; PostgreSQL records rolled-back loads. Local content hashes
detect accidental modification; they do not provide signatures or protection from
an administrator rewriting both files and database.

## State and concurrency

An attempt is first committed as pending. One transaction-scoped advisory lock per
source serializes business publication. A unique source/board/interval/rules key
pins the first complete snapshot; a changed response for that interval conflicts.
Each valid batch is all-or-nothing. Invalid rows are quarantined by raw hash and
record position; the entire invalid batch is withheld. Attempts remain auditable.
An interrupted pending load is visible in the report and may be retried from its
capture. Migrations use their own advisory lock.

State is reconstructed in logical interval order from committed evidence. Replaying
an older interval cannot overwrite a newer interval. Complete publication takes
precedence over failure attempts for the same interval. A failure in a later
interval marks known jobs uncertain while preserving title, last valid status,
source time and last observed time. An absent listing in a complete snapshot is
also uncertain, with a different reason. Missing observations do not invent a
source update or closure time. Source timestamps and collection timestamps are
stored separately. Rule version is `jobtrace-v1`; changing rules requires a new
projection/migration strategy, not silently mixing versions.

`jobtrace history` uses the same projection under a repeatable-read snapshot to
explain each interval's state, reason, evidence attempt and last valid batch.
Applied SQL migrations are checksummed; changing an applied file fails instead of
silently pretending the existing database was upgraded. Attempt durations include
collection time when collecting, validation and publication; immutable manifests
describe the prepublication phase and database rows record the final load outcome.

Company identity is scoped to provider and board. There is no fuzzy company merge.

## Jobicy retries

A final Jobicy answer is pinned for the day and reused. A temporary failure (network error, HTTP 408, 500, 502, 503 or
504) is kept in its capture but not pinned. The next request can go out one hour after the previous one; before that, a
retry fails without a request. The DAG therefore gives Jobicy two retries, one hour apart. HTTP 429 is not retried on
the same day. The type of a network error is saved, but not its message.

## Closure limitation

The documented Greenhouse and Lever public lists contain published jobs; absence
and HTTP 404 do not prove closure. Those adapters continue to preserve uncertainty.

Jobicy supplies an explicit public status-check contract, added after reviewing its
documentation and fair-use policy. A fixed three-job catalog supplies names and
canonical URLs; each daily status check must cover that exact ID set. Only its
explicit `closed` value produces `jobicy_explicit_closed`; `active` opens/reopens.
Unknown statuses and failed or malformed checks withhold the whole cohort and
preserve the last valid fields. This is source-defined listing closure, not a
claim that an employer filled a role. The contract is exercised with synthetic
open/closed/reopened evidence; the first live records were active. Source `checkedAt`
is a status-check timestamp, never a fabricated actual closure time.

`board` denotes a collection scope. For Jobicy it names the tracked sample and
does not identify a single employer; no companies are merged by name.

## Observation service

A project supervisor starts the Airflow API, scheduler, DAG processor and triggerer. The API binds to
127.0.0.1:8089. Airflow's extra log servers listen on all addresses by default, so they are disabled with
`--skip-serve-logs`; task logs stay on disk. On the laptop this ran as a temporary user service with an
eight-day limit. On the server it is a systemd user service that starts at boot.

The study manifest freezes three sources and seven daily intervals. The observation
report reconciles actual scheduled DagRuns and active task-instance rows, excludes
manual/fixture runs, requires pipeline success, and reports missing versus not-due
intervals. Laptop/WSL shutdown can stop the transient unit; downtime stays visible
and does not authorize replacing historical observations with current data.

## Analytics

dbt exposes one row per source-scoped job with evidence and last valid state,
and one row per attempted interval with collection health. These are different
grains, so separate models are justified. Views avoid stale copies at this scale.
Source/observation relationships and a no-unsupported-closure business test
check the properties a reviewer relies on. Source freshness is checked independently
for each allowlisted board. No third-party dbt package is needed.

## Scope

No API, frontend, candidate data, account integration, cloud service or paid
dependency. Synthetic fixtures are labeled. The seven-day study used real days,
not simulated ones.
