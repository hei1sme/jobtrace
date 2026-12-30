"""Bounded GET-only collector; successful pages are pinned for interval retries."""

import fcntl
import http.client
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

from jobtrace.evidence import (
    MAX_BYTES,
    canonical,
    digest,
    immutable,
    save_capture,
    timestamp,
    utcnow,
)

# Vendor-owned public board; policy and collection limits are in docs/SOURCE_POLICY.md.
ALLOWLIST = {("greenhouse", "greenhouse"), ("lever", "leverdemo"), ("jobicy", "tracked-sample")}
USER_AGENT = "JobTrace-local-learning/0.1 (public job list; no application requests)"
LEVER_LIMIT = 50
MAX_PAGES = 3


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def get_page(url):
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    opener = urllib.request.build_opener(NoRedirect())
    try:
        with opener.open(request, timeout=15) as response:
            body = response.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                return {
                    "url": url,
                    "status": response.status,
                    "body": body[:MAX_BYTES],
                    "error": "response_too_large",
                    "observed_at": utcnow(),
                }
            return {
                "url": url,
                "status": response.status,
                "body": body,
                "error": None,
                "observed_at": utcnow(),
            }
    except urllib.error.HTTPError as exc:
        return {
            "url": url,
            "status": exc.code,
            "body": exc.read(MAX_BYTES),
            "error": "http_error",
            "observed_at": utcnow(),
        }
    except (OSError, http.client.HTTPException) as exc:
        cause = exc.reason if isinstance(exc, urllib.error.URLError) else exc
        return {
            "url": url,
            "status": None,
            "body": b"",
            "error": "transport_failure",
            "transport_error_type": type(cause).__name__,
            "observed_at": utcnow(),
        }


def collect(root: Path, provider: str, board: str, interval: str):
    started = time.monotonic()
    if (provider, board) not in ALLOWLIST:
        raise ValueError("source is not allowlisted; review source policy before expanding")
    if provider == "jobicy":
        from jobtrace.jobicy import collect_jobicy

        return collect_jobicy(root, interval)
    interval = timestamp(interval)
    key = digest(canonical([provider, board, interval]))
    pin_dir = root / "pins" / key
    pin_dir.mkdir(parents=True, exist_ok=True)
    with (pin_dir / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        requests = 0
        pages, complete = [], False
        for index in range(1 if provider == "greenhouse" else MAX_PAGES):
            page_file = pin_dir / f"{index}.json"
            if page_file.exists():
                saved = json.loads(page_file.read_bytes())
                raw = (root / "raw" / f"{saved['raw_hash']}.bin").read_bytes()
                if digest(raw) != saved["raw_hash"]:
                    raise ValueError("pinned raw hash mismatch")
                page = {**saved, "body": raw}
            else:
                url = (
                    f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs"
                    if provider == "greenhouse"
                    else f"https://api.lever.co/v0/postings/{board}?mode=json"
                    f"&limit={LEVER_LIMIT}&skip={index * LEVER_LIMIT}"
                )
                # Shared source throttle covers different intervals and processes.
                throttle = root / "pins" / f"{provider}-{board}.throttle"
                with throttle.open("a+") as rate_lock:
                    fcntl.flock(rate_lock, fcntl.LOCK_EX)
                    rate_lock.seek(0)
                    previous = float(rate_lock.read() or 0)
                    time.sleep(max(0, 1.1 - (time.time() - previous)))
                    page = get_page(url)
                    rate_lock.seek(0)
                    rate_lock.truncate()
                    rate_lock.write(str(time.time()))
                    rate_lock.flush()
                requests += 1
                if provider == "lever":
                    page.update(limit=LEVER_LIMIT, offset=index * LEVER_LIMIT)
                if page["status"] == 200 and not page["error"]:
                    raw_hash = digest(page["body"])
                    immutable(root / "raw" / f"{raw_hash}.bin", page["body"])
                    immutable(
                        page_file,
                        canonical(
                            {
                                **{k: v for k, v in page.items() if k != "body"},
                                "raw_hash": raw_hash,
                            }
                        ),
                    )
            pages.append(page)
            if page["status"] != 200 or page["error"]:
                break
            if provider == "greenhouse":
                complete = True
                break
            try:
                payload = json.loads(page["body"])
                if not isinstance(payload, list):
                    break
                if len(payload) < LEVER_LIMIT:
                    complete = True
                    break
            except ValueError:
                break
        return save_capture(
            root,
            {
                "provider": provider,
                "board": board,
                "interval_start": interval,
                "observed_at": max(p["observed_at"] for p in pages),
                "synthetic": False,
                "complete": complete,
                "request_count": requests,
                "collection_seconds": time.monotonic() - started,
                "pages": pages,
            },
        )
