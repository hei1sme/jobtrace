![JobTrace: three postings marked open, uncertain and closed](docs/cover.png)

# JobTrace

A job posting disappears from a feed. Did the job close, or did the download fail?

JobTrace is a small data pipeline (Airflow, PostgreSQL, dbt) that collects job postings every day and tracks the
state of each one. It marks a job `closed` only when the source says so. When a download fails or a job is just
missing, the job becomes `uncertain`, and the last known data stays.

## Result

I ran it for seven scheduled days on a home server. **6 of 7 daily runs succeeded, 1 failed and 0 were missed.**
The failure was a network error at one source. It also showed a design mistake in my retry logic
([what went wrong](#what-went-wrong)).

| Seven-day study | Runs succeeded | Failed | Missed | Source |
|---|---|---|---|---|
| Home server, 25 Nov to 2 Dec 2026 | 6 of 7 | 1 | 0 | [Report exported from the server](docs/HOMELAB_DEPLOYMENT_RESULT.md) |
| Laptop, 17 to 24 Nov 2026 | 1 of 7 | 0 | 6 | [Checked against saved evidence](docs/LAPTOP_STUDY_RESULT.md) |

The two studies are separate and are never added together.

**The data is small.** On 30 December the server reported 51 distinct postings from three sources: one company
board, one vendor demo feed, and three tracked listings. This tests the pipeline. It says
nothing about the job market.

## Try it

Needs Linux, Docker, and either [uv](https://docs.astral.sh/uv/) or Python 3.12. No account and no API key.

```bash
git clone https://github.com/hei1sme/jobtrace && cd jobtrace
bash scripts/bootstrap.sh                 # .venv, locked packages, a local .env with a random password
docker compose up -d --wait               # PostgreSQL on 127.0.0.1:55432
set -a; source .env; set +a
.venv/bin/python examples/synthetic_week.py
```

The example sends four invented days through the real parser, loader and state rules. It does not contact any job
source. Part of the output:

```text
What JobTrace concluded
  day 1  greenhouse  202     open       listed_in_public_feed
  day 2  greenhouse  202     uncertain  collection_incomplete       <- the feed timed out
  day 3  greenhouse  202     uncertain  absent_from_complete_feed   <- missing, but nobody said "closed"
  day 4  greenhouse  202     open       listed_in_public_feed
  day 1  jobicy      123456  open       jobicy_explicit_active
  day 2  jobicy      123456  closed     jobicy_explicit_closed      <- the source said so
  day 3  jobicy      123456  open       jobicy_explicit_active
```

(The arrows are added here.) Stop the database with `docker compose stop`.

## How it works

```mermaid
flowchart LR
  subgraph Airflow["Airflow, every day at 00:00 UTC"]
    G[Greenhouse] & L[Lever demo] & J[Jobicy status] --> D[dbt models and tests]
  end
  G & L & J --> R[Raw bytes and manifests<br/>named by SHA-256]
  R --> P{Valid and<br/>complete?}
  P -- yes --> O[(Observations)]
  P -- no --> Q[(Quarantine)]
  O --> S[(Job state)]
  Q --> S
  S --> D
```

1. **Save first.** The exact response bytes go to disk before anything reads them. Any result can be replayed
   later without the network.
2. **Publish all or nothing.** One invalid record stops the whole batch. A batch enters PostgreSQL in one
   transaction.
3. **One snapshot per source per day.** A repeated run adds an attempt to the log. It does not add data twice.
4. **Rebuild state in date order.** Replaying an old day cannot overwrite a newer one.

### How a state is decided

| What happened | State | Last known data |
|---|---|---|
| The job is in a complete, valid feed | `open` | Updated |
| Jobicy's status check says `closed` | `closed` | Updated |
| Jobicy's status check says `active` again | `open` | Updated |
| The feed is complete but the job is missing | `uncertain` | Kept |
| Timeout, HTTP error, bad format, wrong count or status `unknown` | `uncertain` | Kept |

Greenhouse and Lever have no "closed" signal in their public lists, so their jobs can never become `closed` here.
A dbt test fails the run if one does. `closed` means that Jobicy closed the listing, not that a person was hired.

More detail: [architecture](docs/ARCHITECTURE.md).

## What went wrong

**The retry that never asked again.** On 25 November the Jobicy request failed with a network error. Airflow
retried twice, as configured. Both retries failed without sending a request.

The cause was a rule of my own. To respect Jobicy's limit of one polling pass per hour, the collector saves the first
answer of the day and reuses it. It saved the *failure* too, so every retry read the same failure. I
[reproduced this](docs/VERIFICATION.md#the-jobicy-retry-defect) with the first version and a fake network. Waiting
an hour did not help, because the failure stayed saved for that day.

The fix, now in this repository: a temporary error is kept as evidence but not reused. Airflow waits one hour and
asks again. The five tests written for the fix fail on the old code and pass on the new code. The server reports
that all 35 scheduled runs from 26 November to 30 December succeeded. Jobicy did not fail again during the study, so
there is no evidence yet of the new retry working on a real failure. Why the network failed is unknown: the first
version did not save the type of error.

**Six silent days.** The laptop study has no runs for its last six days. When and why the scheduler stopped is
unknown. The report counts these days as missed and does not fill them in later.

## Run the checks

```bash
.venv/bin/python scripts/setup-databases.py     # creates the separate test database
export JOBTRACE_TEST_DATABASE_URL="${DATABASE_URL%/jobtrace}/jobtrace_test"
bash scripts/check.sh                           # lint, format, 49 tests
```

The tests erase only a database whose name ends in `_test`, and they do not use the network.
GitHub Actions runs the same checks, plus dbt and a real Airflow retry, on every push.
[Verification](docs/VERIFICATION.md) has the commands and results.

<details>
<summary>Collect from the live sources</summary>

Read the [source policy](docs/SOURCE_POLICY.md) first. Only three fixed sources are allowed in the code.

```bash
.venv/bin/jobtrace migrate
.venv/bin/jobtrace collect greenhouse greenhouse --interval 2026-12-30T00:00:00Z
.venv/bin/jobtrace report
.venv/bin/jobtrace replay data/captures/HASH.json    # process saved bytes again, no network
```

For a permanent server with Airflow, see the [server guide](docs/HOMELAB.md).

</details>

## Limits

- Three small sources, 33 postings on the first day. No claim about scale, speed or market coverage.
- The server results come from reports and exported files. I did not repeat them on another machine. The
  [closeout](docs/PROJECT_CLOSEOUT.md) lists what is proven and what is still open.
- Postings that become `uncertain` stay so until the source lists them again.
- Hashes detect damaged files. They do not stop an administrator who changes both the files and the database.
- `scripts/cloud/` holds a deployment to a free Oracle server. No server was available, so it was never used.

## Credits and licence

Postings come from the public interfaces of [Jobicy](https://jobicy.com/jobs-rss-feed),
[Greenhouse](https://docs.greenhouse.io/job-board.html) and [Lever](https://github.com/lever/postings-api). JobTrace is
not connected to these companies. No collected posting is in this repository, and all test data is invented.

Built with Apache Airflow, dbt Core, PostgreSQL and psycopg. The Airflow constraints file in `locks/` comes from the
Airflow project (Apache-2.0). JobTrace is written by [Le Nguyen Gia Hung](https://heiisme.me) ([hei1sme](https://github.com/hei1sme)) with
AI coding agents, under the [MIT licence](LICENSE).
