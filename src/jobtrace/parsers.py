"""Strict source adapters. One invalid record prevents publication of the whole batch."""

import json
from urllib.parse import urlsplit

from jobtrace.evidence import canonical, digest, timestamp


def text(value, field):
    if not isinstance(value, str) or not value.strip() or len(value) > 10000:
        raise ValueError(f"invalid {field}")
    return value


def web_url(value):
    value = text(value, "source_url")
    parts = urlsplit(value)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise ValueError("source_url must be an absolute HTTPS URL without credentials")
    return value


def greenhouse(record):
    job_id = record.get("id")
    if isinstance(job_id, bool) or not isinstance(job_id, int) or job_id <= 0:
        raise ValueError("invalid id")
    return {
        "job_id": str(job_id),
        "title": text(record.get("title"), "title"),
        "source_url": web_url(record.get("absolute_url")),
        "source_time": timestamp(text(record.get("updated_at"), "updated_at")),
        "location": text(record.get("location", {}).get("name"), "location"),
        "status": "open",
        "reason": "listed_in_public_feed",
    }


def lever(record):
    # Public postings do not promise a modification timestamp. Do not synthesize one.
    return {
        "job_id": text(record.get("id"), "id"),
        "title": text(record.get("text"), "text"),
        "source_url": web_url(record.get("hostedUrl")),
        "source_time": None,
        "location": text(record.get("categories", {}).get("location"), "location"),
        "status": "open",
        "reason": "listed_in_public_feed",
    }


def parse_capture(capture):
    if capture["provider"] == "jobicy":
        from jobtrace.jobicy import parse_jobicy

        return parse_jobicy(capture)
    valid, rejected, seen = [], [], set()
    complete = capture.get("complete") is True and bool(capture["pages"])
    observed = 0
    provider = capture["provider"]
    if provider not in ("greenhouse", "lever"):
        raise ValueError("unsupported provider")
    for page_index, page in enumerate(capture["pages"]):
        raw_hash = digest(page["body"])
        if page.get("status") != 200 or page.get("error"):
            complete = False
            rejected.append((page_index, -1, "page_unavailable", raw_hash))
            continue
        try:
            payload = json.loads(page["body"])
            if provider == "greenhouse":
                records = payload["jobs"]
                total = payload["meta"]["total"]
                if not isinstance(records, list) or type(total) is not int or total != len(records):
                    raise ValueError("count mismatch")
                if len(capture["pages"]) != 1:
                    raise ValueError("unexpected Greenhouse pagination")
            else:
                records = payload
                limit = page.get("limit")
                if (
                    not isinstance(records, list)
                    or type(limit) is not int
                    or limit < 1
                    or len(records) > limit
                    or page.get("offset") != page_index * limit
                ):
                    raise ValueError("invalid Lever pagination")
                is_last = page_index == len(capture["pages"]) - 1
                if len(records) < limit and not is_last:
                    raise ValueError("page after terminal page")
                if is_last and len(records) == limit:
                    complete = False  # cap reached; terminal page has not been observed
        except (ValueError, TypeError, KeyError):
            complete = False
            rejected.append((page_index, -1, "malformed_envelope_or_count", raw_hash))
            continue
        observed += len(records)
        for record_index, record in enumerate(records):
            try:
                if not isinstance(record, dict):
                    raise ValueError("record must be an object")
                parsed = greenhouse(record) if provider == "greenhouse" else lever(record)
                if parsed["job_id"] in seen:
                    raise ValueError("duplicate source id")
                seen.add(parsed["job_id"])
                parsed.update(
                    record_hash=digest(canonical(record)),
                    raw_hash=raw_hash,
                    page_index=page_index,
                    record_index=record_index,
                )
                valid.append(parsed)
            except (ValueError, TypeError, AttributeError) as exc:
                complete = False
                rejected.append((page_index, record_index, str(exc), raw_hash))
    return valid, rejected, complete, observed
