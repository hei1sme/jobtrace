# Project closeout

31 December 2026, against [the acceptance criteria](ACCEPTANCE.md). "Checked here", "reported" and "unknown" are
defined in [status](STATUS.md). Test names and commands are in [verification](VERIFICATION.md).

**Every criterion is met by the code in this repository, which is the version running on the server.** The server's
operation is known from its reports and exported files. It was not inspected independently.

| Criterion | Code, checked here | Operation on the server, reported |
|---|---|---|
| Repeated interval adds no data | Pass | 114 attempts gave 111 batches |
| Incomplete source closes nothing | Pass | - |
| Bad format is quarantined, last state survives | Pass | 3 quarantined items |
| Closure needs a source rule and evidence | Pass, on invented data | 3 tracked Jobicy listings are closed; evidence not seen here |
| Missing listing or 404 stays uncertain | Pass | 15 Greenhouse postings are uncertain; evidence not seen here |
| No unsupported company merge | Pass | - |
| Replay gives the same result | Pass | - |
| Retry after partial processing | Pass, including the Jobicy fix | No real Jobicy failure since the fix during the study |
| Real sources use the same code as fixtures | Pass: 33 live records on 16 November and 34 on 17 November | 51 postings, 1,234 observations |
| Seven scheduled days accounted for | Laptop: 1 succeeded, 6 missed | 6 succeeded, 1 failed, 0 missed ([export](server-study/report.json)) |
| Fresh environment reproduces it | Pass, clean clone | Installed on Ubuntu 24.04 |

Outside the criteria: the [first CI run on GitHub](https://github.com/hei1sme/jobtrace/actions/runs/52831654558) passed, and a backup of the running version was [restored and matched](BACKUP_RESTORE_RESULT.md) (reported).

## Open items

1. **Collection after the study.** The owner decides: stop, change or continue
   ([review](SOURCE_POLICY.md#review-of-30-december-2026)).
2. **Backup location.** No copy outside the server is reported, and Airflow was not started from the restored copy.

These will stay unknown: the network cause of the 25 November failure, short interruptions between server runs during the
study, and why the laptop stopped after 17 November.
