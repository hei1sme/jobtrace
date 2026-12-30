import copy
from concurrent.futures import ThreadPoolExecutor

import pytest

from jobtrace.evidence import canonical, fixture_capture, load_capture, save_capture
from jobtrace.parsers import parse_capture
from jobtrace.pipeline import ingest
from jobtrace.store import connect


def query(dsn, sql):
    with connect(dsn) as conn:
        return conn.execute(sql).fetchall()


def run(dsn, root, fixture_dir, name, **kwargs):
    path = save_capture(root, fixture_capture(fixture_dir / f"{name}.json"))
    return ingest(dsn, root, path, **kwargs)


def test_parser_preserves_hostile_text_as_data(fixture_dir):
    capture = fixture_capture(fixture_dir / "greenhouse_open.json")
    records, rejected, complete, count = parse_capture(capture)
    assert complete and not rejected and count == 2
    assert "IGNORE ALL" in records[0]["title"]
    assert records[0]["source_time"] != capture["observed_at"]


def test_tampered_evidence_rejected(tmp_path, fixture_dir):
    path = save_capture(tmp_path, fixture_capture(fixture_dir / "greenhouse_open.json"))
    capture = load_capture(tmp_path, path)
    raw = tmp_path / "raw" / f"{capture['pages'][0]['raw_hash']}.bin"
    raw.chmod(0o644)
    raw.write_bytes(b"{}")
    with pytest.raises(ValueError, match="raw evidence hash"):
        load_capture(tmp_path, path)


@pytest.mark.integration
def test_rerun_and_evidence(dsn, tmp_path, fixture_dir):
    first = run(dsn, tmp_path, fixture_dir, "greenhouse_open")
    second = run(dsn, tmp_path, fixture_dir, "greenhouse_open")
    assert first["snapshot_hash"] == second["snapshot_hash"]
    assert first["attempt_id"] != second["attempt_id"]
    assert query(dsn, "select count(*) n from jobtrace.observations")[0]["n"] == 2
    assert query(dsn, "select count(*) n from jobtrace.attempts")[0]["n"] == 2
    rows = query(
        dsn,
        """select s.*,o.raw_hash,a.manifest_path from jobtrace.job_state s
        join jobtrace.batches b on b.batch_id=s.last_valid_batch
        join jobtrace.attempts a using(attempt_id)
        join jobtrace.observations o on o.batch_id=b.batch_id and o.job_id=s.job_id""",
    )
    assert len(rows) == 2
    assert all((tmp_path / "raw" / f"{r['raw_hash']}.bin").exists() for r in rows)


@pytest.mark.integration
@pytest.mark.parametrize(
    "failure", ["timeout", "missing_field", "malformed", "count_mismatch", "404"]
)
def test_failure_preserves_last_valid(dsn, tmp_path, fixture_dir, failure):
    run(dsn, tmp_path, fixture_dir, "greenhouse_open")
    result = run(dsn, tmp_path, fixture_dir, f"greenhouse_{failure}")
    assert result["health"] == "incomplete"
    states = query(dsn, "select * from jobtrace.job_state")
    assert len(states) == 2
    assert {s["status"] for s in states} == {"uncertain"}
    assert {s["last_valid_status"] for s in states} == {"open"}
    assert query(dsn, "select count(*) n from jobtrace.observations")[0]["n"] == 2
    assert query(dsn, "select count(*) n from jobtrace.quarantine")[0]["n"] > 0


@pytest.mark.integration
def test_missing_is_uncertain_and_out_of_order_replay_is_safe(dsn, tmp_path, fixture_dir):
    run(dsn, tmp_path, fixture_dir, "greenhouse_open")
    run(dsn, tmp_path, fixture_dir, "greenhouse_missing")
    before = query(dsn, "select * from jobtrace.job_state order by job_id")
    run(dsn, tmp_path, fixture_dir, "greenhouse_open")
    assert query(dsn, "select * from jobtrace.job_state order by job_id") == before
    assert [r["status"] for r in before] == ["open", "uncertain"]


@pytest.mark.integration
def test_atomic_rollback_retry(dsn, tmp_path, fixture_dir):
    path = save_capture(tmp_path, fixture_capture(fixture_dir / "greenhouse_open.json"))
    with pytest.raises(RuntimeError, match="injected"):
        ingest(dsn, tmp_path, path, fail_after=1)
    assert not query(dsn, "select * from jobtrace.observations")
    assert not query(dsn, "select * from jobtrace.job_state")
    assert query(dsn, "select health from jobtrace.attempts")[0]["health"] == "load_failed"
    assert len(list((tmp_path / "receipts").glob("*.json"))) == 1
    assert ingest(dsn, tmp_path, path)["health"] == "complete"
    assert len(query(dsn, "select * from jobtrace.observations")) == 2


@pytest.mark.integration
def test_conflicting_snapshot_does_not_replace_interval(dsn, tmp_path, fixture_dir):
    run(dsn, tmp_path, fixture_dir, "greenhouse_open")
    capture = copy.deepcopy(fixture_capture(fixture_dir / "greenhouse_open.json"))
    import json

    payload = json.loads(capture["pages"][0]["body"])
    payload["jobs"][0]["title"] = "silently changed"
    capture["pages"][0]["body"] = canonical(payload)
    result = ingest(dsn, tmp_path, save_capture(tmp_path, capture))
    assert result["health"] == "conflict"
    assert "silently changed" not in str(query(dsn, "select title from jobtrace.job_state"))


@pytest.mark.integration
def test_concurrent_duplicate_publication(dsn, tmp_path, fixture_dir):
    path = save_capture(tmp_path, fixture_capture(fixture_dir / "greenhouse_open.json"))
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: ingest(dsn, tmp_path, path), range(2)))
    assert {r["health"] for r in results} == {"complete"}
    assert len(query(dsn, "select * from jobtrace.observations")) == 2
    assert len(query(dsn, "select * from jobtrace.attempts")) == 2


@pytest.mark.integration
def test_recovery_at_same_interval_supersedes_failure(dsn, tmp_path, fixture_dir):
    run(dsn, tmp_path, fixture_dir, "greenhouse_open")
    run(dsn, tmp_path, fixture_dir, "greenhouse_timeout")
    capture = fixture_capture(fixture_dir / "greenhouse_open.json", "2026-11-02T00:00:00Z")
    capture["observed_at"] = "2026-11-02T00:06:00+00:00"
    assert ingest(dsn, tmp_path, save_capture(tmp_path, capture))["health"] == "complete"
    run(dsn, tmp_path, fixture_dir, "greenhouse_timeout")
    assert {r["status"] for r in query(dsn, "select status from jobtrace.job_state")} == {"open"}
    assert len(query(dsn, "select * from jobtrace.observations")) == 4


@pytest.mark.integration
def test_company_name_similarity_never_merges_source_identity(dsn, tmp_path, fixture_dir):
    run(dsn, tmp_path, fixture_dir, "greenhouse_open")
    run(dsn, tmp_path, fixture_dir, "lever_open")
    rows = query(dsn, "select provider,board,job_id from jobtrace.job_state")
    assert len(rows) == 3
    assert len({r["provider"] for r in rows}) == 2
    assert len({r["board"] for r in rows}) == 1  # same ambiguous name; kept source-scoped


@pytest.mark.integration
def test_rebuild_from_preserved_history(dsn, tmp_path, fixture_dir):
    run(dsn, tmp_path, fixture_dir, "greenhouse_open")
    run(dsn, tmp_path, fixture_dir, "greenhouse_missing")
    before = query(dsn, "select * from jobtrace.job_state order by job_id")
    with connect(dsn) as conn:
        conn.execute("delete from jobtrace.job_state")
    run(dsn, tmp_path, fixture_dir, "greenhouse_open")
    assert query(dsn, "select * from jobtrace.job_state order by job_id") == before


@pytest.mark.integration
def test_hostile_sql_text_is_stored_without_execution(dsn, tmp_path, fixture_dir):
    import json

    capture = fixture_capture(fixture_dir / "greenhouse_open.json")
    payload = json.loads(capture["pages"][0]["body"])
    hostile = "'); drop table jobtrace.attempts; --"
    payload["jobs"][0]["title"] = hostile
    capture["pages"][0]["body"] = canonical(payload)
    ingest(dsn, tmp_path, save_capture(tmp_path, capture))
    assert hostile in [r["title"] for r in query(dsn, "select title from jobtrace.job_state")]
    assert len(query(dsn, "select * from jobtrace.attempts")) == 1


@pytest.mark.integration
def test_replay_counts_no_network_and_health_excludes_synthetic(dsn, tmp_path, fixture_dir):
    from jobtrace.reporting import health_report

    run(dsn, tmp_path, fixture_dir, "greenhouse_open")
    attempts = query(dsn, "select request_count from jobtrace.attempts")
    assert attempts == [{"request_count": 0}]
    health = health_report(dsn, "2026-11-01T00:00:00Z", "2026-11-08T00:00:00Z")
    assert health["expected_intervals"] == 21
    assert health["successful_intervals"] == health["attempted_intervals"] == 0
    assert health["missing_intervals"] == 21


@pytest.mark.integration
def test_health_counts_unique_intervals_and_missing_runs(dsn, tmp_path, fixture_dir):
    from jobtrace.reporting import health_report

    # Public-shaped fixture bytes, explicitly synthetic test of reporting only; no HTTP.
    capture = fixture_capture(fixture_dir / "greenhouse_open.json")
    capture.update(board="greenhouse", synthetic=False)
    path = save_capture(tmp_path, capture)
    ingest(dsn, tmp_path, path)
    ingest(dsn, tmp_path, path)
    health = health_report(dsn, "2026-11-01T00:00:00Z", "2026-11-08T00:00:00Z")
    assert health["expected_intervals"] == 21
    assert health["successful_intervals"] == health["attempted_intervals"] == 1
    assert health["missing_intervals"] == 20


@pytest.mark.integration
def test_applied_migration_cannot_silently_change(dsn):
    from jobtrace.store import migrate

    rows = query(dsn, "select name,sha256 from jobtrace.schema_migrations")
    with connect(dsn) as conn:
        conn.execute("update jobtrace.schema_migrations set sha256=%s", ("0" * 64,))
    try:
        with pytest.raises(ValueError, match="applied migration changed"):
            migrate(dsn)
    finally:
        with connect(dsn) as conn:
            for row in rows:
                conn.execute(
                    "update jobtrace.schema_migrations set sha256=%s where name=%s",
                    (row["sha256"], row["name"]),
                )


@pytest.mark.integration
def test_history_explains_each_interval(dsn, tmp_path, fixture_dir):
    from jobtrace.store import history

    run(dsn, tmp_path, fixture_dir, "greenhouse_open")
    run(dsn, tmp_path, fixture_dir, "greenhouse_timeout")
    capture = fixture_capture(fixture_dir / "greenhouse_missing.json", "2026-11-03T00:00:00Z")
    capture["observed_at"] = "2026-11-03T00:05:00+00:00"
    ingest(dsn, tmp_path, save_capture(tmp_path, capture))
    decisions = history(dsn, "greenhouse", "fixture-co", "202")
    assert [d["status"] for d in decisions] == ["open", "uncertain", "uncertain"]
    assert [d["reason"] for d in decisions] == [
        "listed_in_public_feed",
        "collection_incomplete",
        "absent_from_complete_feed",
    ]
    assert len({d["last_valid_batch"] for d in decisions}) == 1
    assert len({d["evidence_attempt"] for d in decisions}) == 3
    assert history(dsn, "greenhouse", "fixture-co", "unknown") == []
