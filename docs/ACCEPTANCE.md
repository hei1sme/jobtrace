# JobTrace acceptance scenarios

These are release criteria, not tests already passed.

| Scenario | Required observation |
| --- | --- |
| Repeated successful interval | No duplicate business observations/state; collection attempts remain auditable |
| Failed page or incomplete source | Collection health says incomplete; active jobs are not silently closed |
| Schema drift or malformed response | Invalid input is quarantined with a reason; last valid state survives |
| Confirmed source-specific closure | State change has a documented rule and source evidence |
| Missing listing or ambiguous 404 | Uncertainty is preserved unless the source contract provides conclusive evidence |
| Ambiguous company match | No unsupported company merge |
| Historical replay | Same versioned snapshot and rules reproduce the derived result |
| Retry after partial processing | Transaction/state behavior prevents incomplete publication or duplication |
| Real source integration | Small approved sample uses the same parsing contract as fixtures |
| Scheduled observation | Expected/attempted/successful intervals and downtime are reported for seven days |
| Reproduction | Fresh documented environment can execute the vertical slice and meaningful checks |

Each result must point to its fixture or permitted source, input hash, version/commit, exact command, date and observed output. Include negative cases and limitations. Zero false closures in fixtures is not a general accuracy claim about every source.

The seven-day item asks for honest reporting of failures and downtime. It does not ask for seven successful days.

Current result for each item: [closeout](PROJECT_CLOSEOUT.md).
