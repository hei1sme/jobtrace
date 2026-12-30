# Server deployment and seven-day study

**Everything on this page is reported** by the agent that operates the home server, unless a line says "checked
here". Sources: the server's own result document of 10 December 2026, a read-only report of 30 December, and an export
of 31 December. Logs and collected evidence stay on the server. Times are UTC+7.
[Machine-readable copy](homelab-study-report.json).

## The study

Window: 25 November 07:00 to 2 December 07:00, end excluded. Exported files: [study manifest](server-study/study.json)
and [final report](server-study/report.json).

| Measure | Result |
|---|---|
| Scheduled runs expected / attempted | 7 / 7 |
| Succeeded / failed / missed | **6 / 1 / 0** |
| Source intervals attempted | 21 of 21 |
| Source intervals inside a fully successful run | 18 of 21 |

Checked here: the numbers in this table follow from the exported report. This checks the arithmetic, not the server's
database.

18 of 21 does not mean three source failures. On the failed day only Jobicy failed. Greenhouse and Lever succeeded,
but the run as a whole did not, so none of its three intervals count.

Zero missed runs is not zero downtime. On 10 December the server found no downtime in the records it still had. By
30 December its journal no longer covered the window. Short interruptions between runs stay unknown.

## The failure of 25 November

- Jobicy: `transport_failure`, no HTTP status, after about 17 seconds.
- The two retries reused the failed capture and sent no request. The analytics task became `upstream_failed`.
- A manual recovery at 10:23 got HTTP 200. The scheduled run still counts as failed.
- The network cause is unknown, because the exception type was not saved.

Checked here: the first deployed version behaves this way ([reproduction](VERIFICATION.md#the-jobicy-retry-defect)).

**The fix:** `jobicy.py` allows a new request for temporary errors after a shared one-hour cooldown and keeps the
failed capture. `collector.py` records `transport_error_type`. The DAG gives Jobicy two retries, one hour apart.
Checked here: these files are merged, the pipeline hash equals the server's, and all tests pass. After the fix, Jobicy
succeeded on the first attempt for the rest of the study, so the new retry has no real failure to show yet.

## After the study

| Period | Scheduled runs succeeded | Reported on |
|---|---|---|
| 26 November to 1 December (in the study) | 6 of 6 | 10 December |
| 2 to 10 December | 9 of 9 | 10 December |
| 10 to 30 December | 21 of 21 | 30 December |

Together this is one run for each of 35 days, 26 November to 30 December, with 10 December counted once.

Reboots: on 5 December the service was active about 20 seconds after the machine started, and the 07:00 run succeeded.
The service also recovered after a reboot on 20 December; the length of that interruption is not reported.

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
  here: 43 pass on the first version, and the same 48 plus one new example test pass now.
- 31 December: a new backup of the running version was restored in isolation and matched
  ([result](BACKUP_RESTORE_RESULT.md)). An older backup from 25 November, before the fix, is also kept.
