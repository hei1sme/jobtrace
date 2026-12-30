import argparse
import json
import os
from pathlib import Path

from jobtrace.collector import collect
from jobtrace.evidence import fixture_capture, save_capture
from jobtrace.pipeline import ingest
from jobtrace.reporting import health_report
from jobtrace.store import connect, history, migrate


def main():
    parser = argparse.ArgumentParser(description="JobTrace local evidence pipeline")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("migrate")
    fixture = sub.add_parser("fixture")
    fixture.add_argument("path", type=Path)
    fixture.add_argument("--interval")
    replay = sub.add_parser("replay")
    replay.add_argument("capture", type=Path)
    live = sub.add_parser("collect")
    live.add_argument("provider", choices=["greenhouse", "lever", "jobicy"])
    live.add_argument("board")
    live.add_argument("--interval", required=True, help="Timezone-aware logical interval start")
    sub.add_parser("report")
    timeline = sub.add_parser("history")
    timeline.add_argument("provider", choices=["greenhouse", "lever", "jobicy"])
    timeline.add_argument("board")
    timeline.add_argument("job_id")
    health = sub.add_parser("health")
    health.add_argument("--start", required=True, help="Inclusive UTC midnight")
    health.add_argument("--end", required=True, help="Exclusive UTC midnight")
    args = parser.parse_args()
    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        parser.error("DATABASE_URL is required; see README")
    if args.command == "migrate":
        migrate(dsn)
        print(json.dumps({"migration": "001_initial"}))
        return
    if args.command == "health":
        print(json.dumps(health_report(dsn, args.start, args.end), default=str, indent=2))
        return
    if args.command == "history":
        print(
            json.dumps(history(dsn, args.provider, args.board, args.job_id), default=str, indent=2)
        )
        return
    if args.command == "report":
        with connect(dsn) as conn:
            report = {
                "attempts": conn.execute("""
                    select provider,board,health,synthetic,count(*) attempts,
                    sum(request_count) requests,sum(accepted) accepted,
                    max(observed_at) latest_observation from jobtrace.attempts
                    group by provider,board,health,synthetic
                    order by provider,board,health""").fetchall(),
                "jobs": conn.execute(
                    "select * from jobtrace.job_state order by provider,board,job_id"
                ).fetchall(),
            }
        print(json.dumps(report, default=str, indent=2))
        return
    if args.command == "fixture":
        capture = save_capture(args.data_dir, fixture_capture(args.path, args.interval))
    elif args.command == "collect":
        capture = collect(args.data_dir, args.provider, args.board, args.interval)
    else:
        capture = args.capture
    result = ingest(dsn, args.data_dir, capture, collecting=args.command == "collect")
    print(json.dumps(result))
    if result["health"] != "complete":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
