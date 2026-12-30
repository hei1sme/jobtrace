"""Atomic publication plus source-serialized, interval-ordered state reconstruction."""

from importlib.resources import files

import psycopg
from psycopg.rows import dict_row

from jobtrace.evidence import digest


def connect(dsn):
    return psycopg.connect(dsn, row_factory=dict_row, connect_timeout=10)


def migrate(dsn):
    with connect(dsn) as conn:
        conn.execute("select pg_advisory_xact_lock(721104)")
        conn.execute("create schema if not exists jobtrace")
        conn.execute("""create table if not exists jobtrace.schema_migrations
                        (name text primary key, sha256 text not null,
                         applied_at timestamptz not null default now())""")
        for path in sorted(files("jobtrace").joinpath("sql").iterdir(), key=lambda p: p.name):
            if not path.name.endswith(".sql"):
                continue
            body = path.read_bytes()
            prior = conn.execute(
                "select sha256 from jobtrace.schema_migrations where name=%s", (path.name,)
            ).fetchone()
            if prior:
                if prior["sha256"] != digest(body):
                    raise ValueError("applied migration changed; add a new migration instead")
            else:
                conn.execute(body.decode())
                conn.execute(
                    "insert into jobtrace.schema_migrations values (%s,%s,now())",
                    (path.name, digest(body)),
                )


def projected_intervals(conn, provider, board):
    """Yield decision snapshots in interval order from preserved collection evidence."""
    attempts = conn.execute(
        """select distinct on (interval_start) * from jobtrace.attempts
           where provider=%s and board=%s and health in ('complete','incomplete')
           order by interval_start, observed_at desc, attempt_id""",
        (provider, board),
    ).fetchall()
    batches = conn.execute(
        """select b.*, a.observed_at from jobtrace.batches b
           join jobtrace.attempts a using (attempt_id)
           where b.provider=%s and b.board=%s order by b.interval_start""",
        (provider, board),
    ).fetchall()
    by_interval = {b["interval_start"]: b for b in batches}
    states = {}
    for attempt in attempts:
        interval = attempt["interval_start"]
        batch = by_interval.get(interval)
        observations = (
            []
            if batch is None
            else conn.execute(
                "select * from jobtrace.observations where batch_id=%s order by job_id",
                (batch["batch_id"],),
            ).fetchall()
        )
        present = {o["job_id"] for o in observations}
        for job_id, state in states.items():
            if job_id not in present:
                state.update(
                    status="uncertain",
                    evaluated_interval=interval,
                    reason="collection_incomplete"
                    if batch is None
                    else "absent_from_complete_feed",
                    evidence_attempt=attempt["attempt_id"]
                    if batch is None
                    else batch["attempt_id"],
                )
        for obs in observations:
            states[obs["job_id"]] = {
                "provider": provider,
                "board": board,
                "job_id": obs["job_id"],
                "title": obs["title"],
                "source_url": obs["source_url"],
                "status": obs["status"],
                "last_valid_status": obs["status"],
                "last_seen_at": batch["observed_at"],
                "source_time": obs["source_time"],
                "evaluated_interval": interval,
                "reason": obs["reason"],
                "evidence_attempt": batch["attempt_id"],
                "last_valid_batch": batch["batch_id"],
            }
        yield [state.copy() for state in states.values()]


def history(dsn, provider, board, job_id):
    with connect(dsn) as conn:
        conn.execute("set transaction isolation level repeatable read, read only")
        return [
            state
            for interval in projected_intervals(conn, provider, board)
            for state in interval
            if state["job_id"] == job_id
        ]


def rebuild(conn, provider, board):
    """Use logical intervals for precedence; replayed history cannot overwrite the present."""
    states = []
    for interval in projected_intervals(conn, provider, board):
        states = interval
    conn.execute("delete from jobtrace.job_state where provider=%s and board=%s", (provider, board))
    for state in states:
        conn.execute(
            """insert into jobtrace.job_state values
               (%(provider)s,%(board)s,%(job_id)s,%(title)s,%(source_url)s,%(status)s,
                %(last_valid_status)s,%(last_seen_at)s,%(source_time)s,%(evaluated_interval)s,
                %(reason)s,%(evidence_attempt)s,%(last_valid_batch)s)""",
            state,
        )


def publish(dsn, attempt, valid, rejected, fail_after=None):
    """Attempt survives rollback; business observations and state publish in one transaction."""
    with connect(dsn) as conn:
        conn.execute(
            """insert into jobtrace.attempts values
            (%(attempt_id)s,%(provider)s,%(board)s,%(interval_start)s,%(observed_at)s,
             %(finished_at)s,'pending',%(reason)s,%(manifest_path)s,%(manifest_hash)s,
             %(snapshot_hash)s,%(rule_version)s,%(request_count)s,%(observed)s,%(accepted)s,
             %(quarantined)s,%(duration_seconds)s,%(synthetic)s)""",
            attempt,
        )
        for page, record, reason, raw_hash in rejected:
            conn.execute(
                "insert into jobtrace.quarantine values (%s,%s,%s,%s,%s)",
                (attempt["attempt_id"], page, record, reason, raw_hash),
            )
    try:
        with connect(dsn) as conn:
            conn.execute(
                "select pg_advisory_xact_lock(hashtextextended(%s,0))",
                (f"{attempt['provider']}:{attempt['board']}",),
            )
            prior = conn.execute(
                """select * from jobtrace.batches
                   where provider=%s and board=%s and interval_start=%s and rule_version=%s""",
                (
                    attempt["provider"],
                    attempt["board"],
                    attempt["interval_start"],
                    attempt["rule_version"],
                ),
            ).fetchone()
            if attempt["health"] == "complete":
                if prior and prior["snapshot_hash"] != attempt["snapshot_hash"]:
                    conn.execute(
                        """update jobtrace.attempts
                           set health='conflict',reason='interval_already_pinned',accepted=0,
                               duration_seconds=duration_seconds
                                   + extract(epoch from clock_timestamp()-finished_at),
                               finished_at=clock_timestamp()
                           where attempt_id=%s""",
                        (attempt["attempt_id"],),
                    )
                    return "conflict"
                if not prior:
                    batch = conn.execute(
                        """insert into jobtrace.batches
                           (provider,board,interval_start,rule_version,snapshot_hash,attempt_id)
                           values (%(provider)s,%(board)s,%(interval_start)s,%(rule_version)s,
                                   %(snapshot_hash)s,%(attempt_id)s) returning batch_id""",
                        attempt,
                    ).fetchone()["batch_id"]
                    for index, record in enumerate(valid, 1):
                        conn.execute(
                            """insert into jobtrace.observations values
                               (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                            (
                                batch,
                                record["job_id"],
                                record["title"],
                                record["source_url"],
                                record["source_time"],
                                record["location"],
                                record["record_hash"],
                                record["raw_hash"],
                                record["page_index"],
                                record["record_index"],
                                record["status"],
                                record["reason"],
                            ),
                        )
                        if fail_after == index:
                            raise RuntimeError("injected transactional failure")
            conn.execute(
                "update jobtrace.attempts set health=%s where attempt_id=%s",
                (attempt["health"], attempt["attempt_id"]),
            )
            rebuild(conn, attempt["provider"], attempt["board"])
            conn.execute(
                """update jobtrace.attempts
                            set duration_seconds=duration_seconds
                                + extract(epoch from clock_timestamp()-finished_at),
                                finished_at=clock_timestamp() where attempt_id=%s""",
                (attempt["attempt_id"],),
            )
    except Exception:
        with connect(dsn) as conn:
            conn.execute(
                """update jobtrace.attempts
                   set health='load_failed',reason='publication_rolled_back',accepted=0,
                       duration_seconds=duration_seconds
                           + extract(epoch from clock_timestamp()-finished_at),
                       finished_at=clock_timestamp()
                   where attempt_id=%s""",
                (attempt["attempt_id"],),
            )
        raise
    return attempt["health"]
