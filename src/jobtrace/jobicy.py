"""Small, fixed Jobicy cohort. Discovery is not a complete inventory or closure signal."""

import fcntl
import json
import time
from pathlib import Path

from jobtrace.collector import get_page
from jobtrace.evidence import canonical, digest, immutable, save_capture, timestamp, utcnow

SAMPLE_SIZE = 3
POLL_SECONDS = 3600
RETRYABLE_HTTP_STATUSES = {408, 500, 502, 503, 504}


def retryable_status(page):
    return page["error"] == "transport_failure" or page["status"] in RETRYABLE_HTTP_STATUSES


def saved_page(root, path):
    page = json.loads(path.read_bytes())
    body = (root / "raw" / f"{page['raw_hash']}.bin").read_bytes()
    if digest(body) != page["raw_hash"]:
        raise ValueError("Jobicy pinned raw hash mismatch")
    return {**page, "body": body}


def pin_page(root, path, page):
    raw_hash = digest(page["body"])
    immutable(root / "raw" / f"{raw_hash}.bin", page["body"])
    immutable(
        path, canonical({**{k: v for k, v in page.items() if k != "body"}, "raw_hash": raw_hash})
    )


def collect_jobicy(root: Path, interval: str):
    started = time.monotonic()
    interval = timestamp(interval)
    pins = root / "pins"
    pins.mkdir(parents=True, exist_ok=True)
    key = digest(canonical(["jobicy", "tracked-sample", interval]))
    seed_path = pins / "jobicy-catalog.json"
    status_path = pins / f"jobicy-status-{key}.json"
    legacy_path = pins / f"jobicy-{key}.json"
    requests, pages = 0, []
    with (pins / "jobicy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        cached_path = status_path if status_path.exists() else legacy_path
        cached = saved_page(root, cached_path) if cached_path.exists() else None
        if cached is not None and not retryable_status(cached):
            pages = [saved_page(root, seed_path), cached]
        else:
            marker = pins / "jobicy-last-poll.txt"
            previous = float(marker.read_text()) if marker.exists() else 0
            if time.time() - previous < POLL_SECONDS:
                pages = [
                    {
                        "url": "https://jobicy.com/api/jobs/status",
                        "status": None,
                        "error": "hourly_poll_limit",
                        "body": b"",
                        "observed_at": utcnow(),
                    }
                ]
            else:
                # Persist BEFORE network I/O, including failed passes and process crashes.
                marker.write_text(str(time.time()))
                if seed_path.exists():
                    catalog = saved_page(root, seed_path)
                else:
                    catalog = get_page(f"https://jobicy.com/api/jobs?count={SAMPLE_SIZE}")
                    requests += 1
                pages.append(catalog)
                if catalog["status"] == 200 and not catalog["error"]:
                    try:
                        jobs = json.loads(catalog["body"])["jobs"]
                        ids = [job["id"] for job in jobs]
                        if (
                            not ids
                            or len(ids) > SAMPLE_SIZE
                            or len(set(ids)) != len(ids)
                            or any(type(i) is not int or not 0 < i <= 9007199254740991 for i in ids)
                        ):
                            raise ValueError("invalid discovery IDs")
                    except (ValueError, KeyError, TypeError):
                        catalog["error"] = "invalid_discovery_contract"
                    else:
                        if not seed_path.exists():
                            pin_page(root, seed_path, catalog)
                        status = get_page(
                            "https://jobicy.com/api/jobs/status?ids=" + ",".join(map(str, ids))
                        )
                        requests += 1
                        pages.append(status)
                        # Transient failures remain in captures and can be polled again
                        # after the shared cooldown. Retain other responses for this interval.
                        if not retryable_status(status):
                            pin_page(root, status_path, status)
        return save_capture(
            root,
            {
                "provider": "jobicy",
                "board": "tracked-sample",
                "interval_start": interval,
                "observed_at": pages[-1]["observed_at"],
                "synthetic": False,
                "scope": "fixed_tracked_ids",
                "complete": len(pages) == 2,
                "request_count": requests,
                "collection_seconds": time.monotonic() - started,
                "pages": pages,
            },
        )


def parse_jobicy(capture):
    """Only explicit known statuses can publish; unknown withholds the atomic cohort."""
    from jobtrace.parsers import text, web_url

    valid, rejected = [], []
    pages = capture["pages"]
    observed = 0
    try:
        if len(pages) != 2 or not capture.get("complete"):
            raise ValueError("incomplete_status_pass")
        if any(p.get("status") != 200 or p.get("error") for p in pages):
            raise ValueError("status_page_unavailable")
        catalog, status = (json.loads(p["body"]) for p in pages)
        seeds, records = catalog["jobs"], status["jobs"]
        if not isinstance(seeds, list) or not isinstance(records, list):
            raise ValueError("invalid_status_envelope")
        if not 0 < len(seeds) <= SAMPLE_SIZE or status.get("success") is not True:
            raise ValueError("invalid_status_envelope")
        expected = [r["id"] for r in seeds]
        actual = [r["id"] for r in records]
        if (
            any(type(i) is not int or not 0 < i <= 9007199254740991 for i in expected + actual)
            or len(set(expected)) != len(expected)
            or set(actual) != set(expected)
            or len(actual) != len(expected)
            or type(status.get("count")) is not int
            or status["count"] != len(records)
        ):
            raise ValueError("status_ids_or_count_mismatch")
        source_time = timestamp(text(status.get("checkedAt"), "checkedAt"))
        metadata = {r["id"]: r for r in seeds}
        observed = len(records)
        for index, record in enumerate(records):
            source_status = record.get("status")
            if source_status not in ("active", "closed"):
                raise ValueError(
                    "source_status_unknown"
                    if source_status == "unknown"
                    else "unsupported_source_status"
                )
            seed = metadata[record["id"]]
            valid.append(
                {
                    "job_id": str(record["id"]),
                    "title": text(seed.get("jobTitle"), "jobTitle"),
                    "source_url": web_url(seed.get("url")),
                    "source_time": source_time,
                    "location": text(seed.get("jobGeo"), "jobGeo"),
                    "status": "open" if source_status == "active" else "closed",
                    "reason": "jobicy_explicit_active"
                    if source_status == "active"
                    else "jobicy_explicit_closed",
                    "record_hash": digest(canonical({"catalog": seed, "status": record})),
                    "raw_hash": digest(pages[1]["body"]),
                    "page_index": 1,
                    "record_index": index,
                }
            )
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        rejected.append(
            (
                max(0, len(pages) - 1),
                -1,
                str(exc),
                digest(pages[-1]["body"]) if pages else digest(b""),
            )
        )
    complete = bool(valid) and not rejected
    return valid, rejected, complete, observed
