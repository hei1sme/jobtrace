# Status

Updated 31 December 2026. Three labels are used in all documents:

- **Checked here**: run or recomputed on the laptop checkout, with evidence.
- **Reported**: stated by the agent that operates the home server. Not verified here.
- **Unknown**: no evidence.

## Version

This repository has the same pipeline code as the home server. `software_hash()` gives
`946755b193397d3139c66e3d764f12b3c81bda1e457751fa6bac7f0598e69b8d` here, and the server reports the same value. The hash
covers the `.py` and `.sql` files in `src/jobtrace`. The DAG, scripts and tests were compared separately, file by file. In
the received copies, 127.0.0.1 had been masked in three scripts; it was put back from the laptop versions.

The first deployed version was `b5fc70ab981cc3005163f0f06817dbb9247bea2d3706bf7c109797cf0e43f840`. It had the
[Jobicy retry defect](VERIFICATION.md#the-jobicy-retry-defect). The seven-day study started with it. The fix was
deployed on 25 November, the first day of the study.

## Next

Decide whether daily collection continues ([source policy](SOURCE_POLICY.md#review-of-30-december-2026)). The tested
backup that should come first now [exists](BACKUP_RESTORE_RESULT.md).

[Closeout](PROJECT_CLOSEOUT.md) maps each acceptance item to its evidence.
