import json
from urllib.error import URLError

import pytest

from jobtrace import collector
from jobtrace.evidence import canonical, load_capture
from jobtrace.parsers import parse_capture


def test_transport_failure_records_exception_type_without_message(monkeypatch):
    def fail(*args, **kwargs):
        raise URLError(TimeoutError("private diagnostic"))

    monkeypatch.setattr(collector.urllib.request.OpenerDirector, "open", fail)
    page = collector.get_page("https://example.invalid")
    assert page["error"] == "transport_failure"
    assert page["transport_error_type"] == "TimeoutError"
    assert "private diagnostic" not in str(page)


def lever_job(job_id):
    return {
        "id": job_id,
        "text": "Synthetic job",
        "categories": {"location": "Test city"},
        "hostedUrl": f"https://example.invalid/{job_id}",
    }


def test_failed_page_retry_reuses_successful_bytes(tmp_path, monkeypatch):
    monkeypatch.setattr(collector, "LEVER_LIMIT", 1)
    monkeypatch.setattr(collector.time, "sleep", lambda _: None)
    calls = []

    def fetch(url):
        calls.append(url)
        body = canonical([lever_job("1")]) if "skip=0" in url else canonical([])
        error = len(calls) == 2
        return {
            "url": url,
            "status": None if error else 200,
            "body": b"" if error else body,
            "error": "timeout" if error else None,
            "observed_at": "2026-11-01T00:00:00Z",
        }

    monkeypatch.setattr(collector, "get_page", fetch)
    interval = "2026-11-01T00:00:00Z"
    failed = load_capture(tmp_path, collector.collect(tmp_path, "lever", "leverdemo", interval))
    assert not parse_capture(failed)[2]
    success = load_capture(tmp_path, collector.collect(tmp_path, "lever", "leverdemo", interval))
    assert parse_capture(success)[2]
    assert success["request_count"] == 1
    assert sum("skip=0" in call for call in calls) == 1
    assert failed["pages"][0]["body"] == success["pages"][0]["body"]
    again = load_capture(tmp_path, collector.collect(tmp_path, "lever", "leverdemo", interval))
    assert again["request_count"] == 0


def test_page_cap_is_incomplete(tmp_path, monkeypatch):
    monkeypatch.setattr(collector, "LEVER_LIMIT", 1)
    monkeypatch.setattr(collector, "MAX_PAGES", 2)
    monkeypatch.setattr(collector.time, "sleep", lambda _: None)
    monkeypatch.setattr(
        collector,
        "get_page",
        lambda url: {
            "url": url,
            "status": 200,
            "error": None,
            "observed_at": "2026-11-01T00:00:00Z",
            "body": canonical([lever_job(url)]),
        },
    )
    capture = load_capture(
        tmp_path, collector.collect(tmp_path, "lever", "leverdemo", "2026-11-01T00:00:00Z")
    )
    assert len(capture["pages"]) == 2 and not capture["complete"]
    assert not parse_capture(capture)[2]


def test_allowlist_blocks_arbitrary_hosts(tmp_path):
    with pytest.raises(ValueError, match="allowlisted"):
        collector.collect(tmp_path, "lever", "../../localhost", "2026-11-01T00:00:00Z")


@pytest.mark.parametrize("change", ["duplicate", "bad_url", "bad_offset"])
def test_invalid_lever_page_is_quarantined(change):
    jobs = [lever_job("1")]
    page = {"status": 200, "error": None, "limit": 3, "offset": 0}
    if change == "duplicate":
        jobs.append(lever_job("1"))
    if change == "bad_url":
        jobs[0]["hostedUrl"] = "javascript:alert(1)"
    if change == "bad_offset":
        page["offset"] = 20
    page["body"] = json.dumps(jobs).encode()
    capture = {"provider": "lever", "complete": True, "pages": [page]}
    _, rejected, complete, _ = parse_capture(capture)
    assert rejected and not complete
