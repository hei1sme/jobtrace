# Status

Updated 30 December 2026. Three labels are used in all documents:

- **Checked here**: run or recomputed on the laptop checkout, with evidence.
- **Reported**: stated by the agent that operates the home server. Not verified here.
- **Unknown**: no evidence.

## Two versions exist

| Version | Pipeline SHA-256 | Where | Label |
|---|---|---|---|
| First deployed | `b5fc70ab981cc3005163f0f06817dbb9247bea2d3706bf7c109797cf0e43f840` | This repository | Checked here |
| With the Jobicy retry fix | `946755b193397d3139c66e3d764f12b3c81bda1e457751fa6bac7f0598e69b8d` | Home server | Reported |

The hash covers the `.py` and `.sql` files in `src/jobtrace`. It does not cover the Airflow DAG, dbt or the tests. The
fix also changed the DAG. The fixed files were requested from the server and have not arrived. The fix is not
rebuilt here from its description.

## Next

1. Receive the server files, verify their hashes, review the differences and merge them.
2. Decide whether daily collection continues ([source policy](SOURCE_POLICY.md#review-of-30-december-2026)).
3. Test a backup and restore of the current server version.

[Closeout](PROJECT_CLOSEOUT.md) maps each acceptance item to its evidence.
