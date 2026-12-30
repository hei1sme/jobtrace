import copy
import json

import pytest

from jobtrace import jobicy
from jobtrace.evidence import canonical, digest, fixture_capture, load_capture, save_capture
from jobtrace.parsers import parse_capture
from jobtrace.pipeline import ingest
from jobtrace.store import connect, history


@pytest.mark.integration
def test_explicit_closure_and_reopening_preserve_source_evidence(dsn, tmp_path, fixture_dir):
    for name in ("open", "closed", "reopened"):
        capture = fixture_capture(fixture_dir / f"jobicy_{name}.json")
        assert ingest(dsn, tmp_path, save_capture(tmp_path, capture))["health"] == "complete"
    decisions = history(dsn, "jobicy", "fixture-co", "123456")
    assert [d["status"] for d in decisions] == ["open", "closed", "open"]
    assert decisions[1]["reason"] == "jobicy_explicit_closed"
    assert len({d["evidence_attempt"] for d in decisions}) == 3
    with connect(dsn) as conn:
        records = conn.execute("select * from jobtrace.observations order by batch_id").fetchall()
    assert len(records) == 3
    assert records[1]["status"] == "closed"
    assert all((tmp_path / "raw" / f"{r['raw_hash']}.bin").exists() for r in records)
    assert records[1]["source_time"].isoformat() == "2026-11-02T00:03:00+00:00"


@pytest.mark.integration
@pytest.mark.parametrize("change", ["unknown", "missing_id", "duplicate", "timeout", "malformed"])
def test_unresolved_status_never_becomes_closure(dsn, tmp_path, fixture_dir, change):
    first = fixture_capture(fixture_dir / "jobicy_open.json")
    ingest(dsn, tmp_path, save_capture(tmp_path, first))
    capture = fixture_capture(fixture_dir / "jobicy_closed.json")
    payload = json.loads(capture["pages"][1]["body"])
    if change == "unknown":
        payload["jobs"][0]["status"] = "unknown"
    if change == "missing_id":
        payload.update(jobs=[], count=0)
    if change == "duplicate":
        payload["jobs"] *= 2
        payload["count"] = 2
    capture["pages"][1]["body"] = canonical(payload)
    if change == "timeout":
        capture["pages"][1].update(status=None, error="timeout")
    if change == "malformed":
        capture["pages"][1]["body"] = b"not JSON"
    result = ingest(dsn, tmp_path, save_capture(tmp_path, capture))
    assert result["health"] == "incomplete"
    state = history(dsn, "jobicy", "fixture-co", "123456")[-1]
    assert state["status"] == "uncertain" and state["last_valid_status"] == "open"


@pytest.mark.integration
def test_closure_replay_is_idempotent_and_does_not_undo_reopening(dsn, tmp_path, fixture_dir):
    captures = []
    for name in ("open", "closed", "reopened"):
        path = save_capture(tmp_path, fixture_capture(fixture_dir / f"jobicy_{name}.json"))
        captures.append(path)
        ingest(dsn, tmp_path, path)
    ingest(dsn, tmp_path, captures[1])
    assert history(dsn, "jobicy", "fixture-co", "123456")[-1]["status"] == "open"
    with connect(dsn) as conn:
        assert conn.execute("select count(*) n from jobtrace.observations").fetchone()["n"] == 3


def test_jobicy_cache_and_hourly_poll_guard(tmp_path, fixture_dir, monkeypatch):
    fixture = fixture_capture(fixture_dir / "jobicy_open.json")
    calls = []

    def request(url):
        calls.append(url)
        page = copy.deepcopy(fixture["pages"][1 if "/status?" in url else 0])
        return {**page, "url": url, "observed_at": "2026-11-01T00:05:00+00:00"}

    monkeypatch.setattr(jobicy, "get_page", request)
    initial = jobicy.collect_jobicy(tmp_path, "2026-11-01T00:00:00Z")
    assert parse_capture(load_capture(tmp_path, initial))[2]
    assert len(calls) == 2
    repeated = jobicy.collect_jobicy(tmp_path, "2026-11-01T00:00:00Z")
    assert load_capture(tmp_path, repeated)["request_count"] == 0
    blocked = jobicy.collect_jobicy(tmp_path, "2026-11-02T00:00:00Z")
    assert not parse_capture(load_capture(tmp_path, blocked))[2]
    assert len(calls) == 2


@pytest.mark.parametrize("legacy_pin", [False, True])
@pytest.mark.parametrize("failure", [(None, "transport_failure"), (503, "http_error")])
def test_transient_jobicy_failure_recovers_after_shared_cooldown(
    tmp_path, fixture_dir, monkeypatch, legacy_pin, failure
):
    fixture = fixture_capture(fixture_dir / "jobicy_open.json")
    interval = "2026-11-01T00:00:00+00:00"
    observed = "2026-11-01T00:05:00+00:00"
    clock = 10_000
    calls = []
    status, error = failure

    def request(url):
        calls.append(url)
        if len(calls) == 2:
            return dict(url=url, status=status, error=error, body=b"", observed_at=observed)
        page = fixture["pages"][1 if "/status?" in url else 0]
        return {**page, "url": url, "observed_at": observed}

    monkeypatch.setattr(jobicy.time, "time", lambda: clock)
    monkeypatch.setattr(jobicy, "get_page", request)
    failed_path = jobicy.collect_jobicy(tmp_path, interval)
    failed_bytes = failed_path.read_bytes()
    failed = load_capture(tmp_path, failed_path)
    assert not parse_capture(failed)[2]
    assert failed["request_count"] == 2
    assert failed["pages"][1]["error"] == error

    if legacy_pin:
        key = digest(canonical(["jobicy", "tracked-sample", interval]))
        legacy_path = tmp_path / "pins" / f"jobicy-{key}.json"
        jobicy.pin_page(tmp_path, legacy_path, failed["pages"][1])
        legacy_bytes = legacy_path.read_bytes()

    clock += jobicy.POLL_SECONDS - 1
    for blocked_interval in (interval, "2026-11-02T00:00:00Z"):
        blocked = load_capture(tmp_path, jobicy.collect_jobicy(tmp_path, blocked_interval))
        assert blocked["request_count"] == 0
        assert blocked["pages"][0]["error"] == "hourly_poll_limit"
    assert len(calls) == 2

    clock += 1
    recovered = load_capture(tmp_path, jobicy.collect_jobicy(tmp_path, interval))
    assert parse_capture(recovered)[2]
    assert recovered["request_count"] == 1
    assert calls[-1] == calls[-2]
    repeated = load_capture(tmp_path, jobicy.collect_jobicy(tmp_path, interval))
    assert repeated["request_count"] == 0
    assert repeated["pages"] == recovered["pages"]
    assert failed_path.read_bytes() == failed_bytes
    if legacy_pin:
        assert legacy_path.read_bytes() == legacy_bytes
