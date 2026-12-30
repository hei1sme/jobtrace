from datetime import datetime, timedelta

from jobtrace.collector import ALLOWLIST
from jobtrace.evidence import timestamp
from jobtrace.store import connect


def health_report(dsn, start, end):
    start, end = (datetime.fromisoformat(timestamp(t)) for t in (start, end))
    if start >= end or any(t.hour or t.minute or t.second or t.microsecond for t in (start, end)):
        raise ValueError("health window must be increasing UTC midnights")
    if (end - start).days > 366:
        raise ValueError("health window exceeds 366 days")
    with connect(dsn) as conn:
        rows = conn.execute(
            """select provider,board,interval_start,
               bool_or(health='complete') succeeded,count(*) attempts,
               count(*) filter (where health='pending') pending,
               max(observed_at) filter (where health='complete') last_successful_observation
               from jobtrace.attempts where not synthetic and interval_start >= %s
               and interval_start < %s group by provider,board,interval_start""",
            (start, end),
        ).fetchall()
    indexed = {(r["provider"], r["board"], r["interval_start"]): r for r in rows}
    intervals = []
    current = start
    while current < end:
        for provider, board in sorted(ALLOWLIST):
            row = indexed.get((provider, board, current))
            intervals.append(
                {
                    "provider": provider,
                    "board": board,
                    "interval_start": current,
                    "outcome": "missing"
                    if row is None
                    else "successful"
                    if row["succeeded"]
                    else "failed_or_pending",
                    "attempts": 0 if row is None else row["attempts"],
                }
            )
        current += timedelta(days=1)
    return {
        "start": start,
        "end": end,
        "schedule": "daily at 00:00 UTC per allowlisted source",
        "expected_intervals": len(intervals),
        "attempted_intervals": sum(i["attempts"] > 0 for i in intervals),
        "successful_intervals": sum(i["outcome"] == "successful" for i in intervals),
        "missing_intervals": sum(i["outcome"] == "missing" for i in intervals),
        "failed_or_pending_intervals": sum(i["outcome"] == "failed_or_pending" for i in intervals),
        "intervals": intervals,
        "note": "Counts reconcile logical intervals; missing runs may include laptop downtime. "
        "Manual runs and replays also count and do not prove scheduler operation.",
    }
