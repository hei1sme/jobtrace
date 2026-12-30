# Project closeout

30 December 2026, against [the acceptance criteria](ACCEPTANCE.md). "Checked here", "reported" and "unknown" are
defined in [status](STATUS.md). Test names and commands are in [verification](VERIFICATION.md).

**The first deployed version meets the criteria that can be checked here. The version running on the server is not
closed**, because its code, exports and backup have not been checked.

| Criterion | First version (this repository) | Running version (server) |
|---|---|---|
| Repeated interval adds no data | Pass, checked here | Open: code not received |
| Incomplete source closes nothing | Pass, checked here | Open: code not received |
| Bad format is quarantined, last state survives | Pass, checked here | Open: code not received |
| Closure needs a source rule and evidence | Pass on invented data, checked here | 3 closed Jobicy listings reported; evidence not seen |
| Missing listing or 404 stays uncertain | Pass, checked here | 15 such postings reported; evidence not seen |
| No unsupported company merge | Pass, checked here | Open: code not received |
| Replay gives the same result | Pass, checked here | Open: code not received |
| Retry after partial processing | Pass for loading and for Airflow, checked here. **Known defect:** a failed Jobicy answer is reused all day | Fix reported; 48 tests reported on 25 November; not reviewed |
| Real sources use the same code as fixtures | Pass: 33 live records on 16 November and 34 on 17 November, saved bytes parsed again here | Reported: 51 postings, 1,234 observations |
| Seven scheduled days accounted for | Laptop: 1 succeeded, 6 missed, checked here | 6 succeeded, 1 failed, 0 missed, reported; short interruptions unknown |
| Fresh environment reproduces it | Pass, clean clone checked here | Reported only |

## Open items

1. **Server code.** Receive the changed files, check that `software_hash()` gives `946755b1…9b8d`, review, run all
   checks, merge.
2. **Server study evidence.** Receive the study manifest and the final report.
3. **Backup.** The only backup is older than the fix. The running version needs a new backup and an isolated restore test.
4. **Collection after the study.** The owner decides: stop, change or continue
   ([review](SOURCE_POLICY.md#review-of-30-december-2026)).
5. **Hosted CI.** Never run. It is not an acceptance criterion.

These will stay unknown: the network cause of the 25 November failure, interruptions between server runs during the study, and
why the laptop stopped after 17 November.
