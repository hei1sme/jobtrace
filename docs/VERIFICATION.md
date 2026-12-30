# Verification

## Checks of 30 December 2026, laptop

All of these are **checked here**, on Ubuntu 24.04 (WSL2) with Python 3.12 and a new PostgreSQL 17.12 container.
Pipeline SHA-256: `b5fc70ab981cc3005163f0f06817dbb9247bea2d3706bf7c109797cf0e43f840`, equal to the first version deployed
on the server and different from the version that runs there now.

| Check | Result |
|---|---|
| `scripts/check.sh` before any change | Lint, format and dependencies pass; **43 tests passed** |
| `scripts/check.sh` with the new example test | **44 tests passed** |
| `dbt build` on invented data | 3 views built, 11 tests passed |
| `scripts/check-airflow.py` | 4 tasks succeeded: 3 collectors on try 2 after a forced failure, analytics on try 1 |
| Clean clone in an empty folder | The README steps with uv work: install, example, **44 tests passed**, dbt 3 views and 11 tests. The Airflow environment was not rebuilt in the clone; the check above used the existing one |
| Saved laptop evidence | 10 of 10 raw files match their hash; the study manifest hash matches |

The first Airflow attempt on this day failed, because the new test database had no tables yet. It passed after
`jobtrace migrate`. `scripts/check.sh` also creates the tables, so run it first.

### Repeat them

```bash
set -a; source .env; set +a
.venv/bin/python scripts/setup-databases.py
export JOBTRACE_TEST_DATABASE_URL="${DATABASE_URL%/jobtrace}/jobtrace_test"
bash scripts/check.sh

# dbt, on the example database
.venv/bin/python examples/synthetic_week.py
JOBTRACE_DATABASE=jobtrace_example .venv/bin/dbt build --project-dir dbt --profiles-dir dbt

# Airflow, in its own environment
python3.12 -m venv .venv-airflow     # or: uv venv --seed --python 3.12 .venv-airflow
.venv-airflow/bin/python -m pip install -r requirements-airflow.lock
source scripts/airflow-env.sh
.venv-airflow/bin/airflow db migrate
DATABASE_URL="$JOBTRACE_TEST_DATABASE_URL" JOBTRACE_DATABASE=jobtrace_test \
  .venv-airflow/bin/python scripts/check-airflow.py
```

## The Jobicy retry defect

The server reported that retries after the failure of 25 November sent no request. This was reproduced here with the
first deployed version and a fake network that always fails on the status request:

| Call for the same day | Requests sent | Can be published |
|---|---|---|
| First try | 2 (discovery and status) | No |
| Second try | 0 | No |
| Third try | 0 | No |
| After the one-hour limit has passed | 0 | No |

`collect_jobicy` saves the status response for the day even when it is an error, and later calls read that file. This
supports the reported explanation. It does not test the fix, which is not in this repository yet.

## Which test covers which rule

| Rule | Tests |
|---|---|
| A repeated run adds no data | `test_rerun_and_evidence`, `test_concurrent_duplicate_publication` |
| A failed fetch or bad data keeps the last valid state | `test_failure_preserves_last_valid`, `test_unresolved_status_never_becomes_closure`, `test_page_cap_is_incomplete` |
| A missing job is not closed | `test_missing_is_uncertain_and_out_of_order_replay_is_safe` |
| Only an explicit status closes or reopens | `test_explicit_closure_and_reopening_preserve_source_evidence` |
| A failed load leaves nothing half-written | `test_atomic_rollback_retry` |
| Replay gives the same state | `test_rebuild_from_preserved_history`, `test_closure_replay_is_idempotent_and_does_not_undo_reopening` |
| Similar company names are not merged | `test_company_name_similarity_never_merges_source_identity` |
| Text from a posting is never executed | `test_parser_preserves_hostile_text_as_data`, `test_hostile_sql_text_is_stored_without_execution` |

## Earlier checks

[verification.json](verification.json) is the machine record of 16 November 2026: fixture hashes, one Airflow run, dbt
results and the first live sample (20 Greenhouse, 10 Lever demo and 3 Jobicy records). Its file paths were made relative
before publication. The CI workflow has never run on GitHub.
