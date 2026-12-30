# Server deployment and seven-day study

**Everything on this page is reported** by the agent that operates the home server, unless a line says "checked
here". The main report is from 30 December 2026, 19:27 (UTC+7), and says it used read-only queries. An earlier summary is from
10 December. No run export, log or evidence file from the server is in this checkout. Times are UTC+7.
[Machine-readable copy](homelab-study-report.json).

## The study

Window: 25 November 07:00 to 2 December 07:00, end excluded.

| Measure | Result |
|---|---|
| Scheduled runs expected / attempted | 7 / 7 |
| Succeeded / failed / missed | **6 / 1 / 0** |
| Source intervals attempted | 21 of 21 |
| Source intervals inside a fully successful run | 18 of 21 |

18 of 21 does not mean three source failures. On the failed day only Jobicy failed. Greenhouse and Lever succeeded,
but the run as a whole did not, so none of its three intervals count.

Zero missed runs is not zero downtime. The remaining server journal does not cover the window, so short
interruptions between runs are unknown.

## The failure of 25 November

- Jobicy: `transport_failure`, no HTTP status, after about 17 seconds.
- The two retries reused the failed capture and sent no request. The analytics task became `upstream_failed`.
- A manual recovery at 10:23 got HTTP 200. The scheduled run still counts as failed.
- The network cause is unknown, because the exception type was not saved.

Checked here: the first deployed version behaves this way ([reproduction](VERIFICATION.md#the-jobicy-retry-defect)).

**The fix:** `jobicy.py` allows a new request for temporary errors after a shared one-hour cooldown and keeps the
failed capture. `collector.py` records `transport_error_type`. The DAG gives Jobicy two retries, one hour apart. The
files are not in this repository yet.

## After the study

- 10 to 30 December: 21 scheduled, 21 succeeded, 0 failed, 0 missed.
- The earlier summary reported 15 of 15 runs after the fix, up to 10 December. The two periods may share 10 December, so
  the numbers are not added.
- Restarts: the earlier summary reports recovery after a reboot on 5 December, and the later one after a reboot on
  20 December. Neither gives the length of the interruption.

## Data on 30 December

| Source | Distinct postings | Current state |
|---|---|---|
| Greenhouse (one company board) | 38 | 23 open, 15 uncertain (the report says "unknown") |
| Lever (vendor demo board) | 10 | 10 open |
| Jobicy (three tracked listings) | 3 | 3 closed |
| **Total** | **51** | |

1,234 observations from scheduled intervals 24 November to 30 December. An observation is one posting seen on one day, so this
is not 1,234 jobs. Database: 9.18 MiB. Raw folder: 69 files.

## Tests and backup

- 30 December: dbt built 3 models and passed 11 tests.
- From older server documents: 48 application tests passed on 25 November after the fix, 43 before it. Checked
  here: the first version has 43 tests and all pass.
- One backup, from 25 November 01:26. Its checksum still matches. An older report says it was restored in isolation,
  without starting Airflow. It was made before the fix, so the current version has **no tested backup**.
