import time
import uuid
from pathlib import Path

from jobtrace import RULE_VERSION
from jobtrace.evidence import canonical, digest, immutable, load_capture, software_hash, utcnow
from jobtrace.parsers import parse_capture
from jobtrace.store import publish


def ingest(dsn, root: Path, capture_path: Path, *, fail_after=None, collecting=False):
    started = time.monotonic()
    capture = load_capture(root, capture_path)
    valid, rejected, complete, observed = parse_capture(capture)
    attempt_id = str(uuid.uuid4())
    snapshot_hash = digest(
        canonical(
            {
                "pages": [
                    {k: p.get(k) for k in ("raw_hash", "status", "url", "error")}
                    for p in capture["pages"]
                ],
                "complete": capture["complete"],
                "synthetic": capture["synthetic"],
            }
        )
    )
    manifest = {
        "attempt_id": attempt_id,
        "provider": capture["provider"],
        "board": capture["board"],
        "interval_start": capture["interval_start"],
        "observed_at": capture["observed_at"],
        "finished_at": utcnow(),
        "health": "complete" if complete else "incomplete",
        "reason": "validated_snapshot" if complete else "collection_or_validation_incomplete",
        "capture_path": str(capture_path.resolve()),
        "capture_hash": capture_path.stem,
        "snapshot_hash": snapshot_hash,
        "rule_version": RULE_VERSION,
        "software_hash": software_hash(),
        "request_count": capture.get("request_count", 0) if collecting else 0,
        "observed": observed,
        "accepted": len(valid) if complete else 0,
        "quarantined": len(rejected),
        "duration_seconds": time.monotonic()
        - started
        + (capture.get("collection_seconds", 0) if collecting else 0),
        "synthetic": capture["synthetic"],
    }
    manifest_body = canonical(manifest)
    manifest_path = root / "attempts" / f"{attempt_id}.json"
    immutable(manifest_path, manifest_body)
    attempt = {
        k: v
        for k, v in manifest.items()
        if k not in ("capture_path", "capture_hash", "software_hash")
    }
    attempt.update(manifest_path=str(manifest_path.resolve()), manifest_hash=digest(manifest_body))
    try:
        result = publish(dsn, attempt, valid, rejected, fail_after)
    except Exception:
        immutable(
            root / "receipts" / f"{attempt_id}.json",
            canonical(
                {
                    "attempt_id": attempt_id,
                    "publication": "failed_or_pending",
                    "finished_at": utcnow(),
                }
            ),
        )
        raise
    # Manifest describes collection; the separate receipt records publication.
    immutable(
        root / "receipts" / f"{attempt_id}.json",
        canonical(
            {
                "attempt_id": attempt_id,
                "publication": result,
                "finished_at": utcnow(),
            }
        ),
    )
    return {
        "attempt_id": attempt_id,
        "health": result,
        "accepted": attempt["accepted"] if result == "complete" else 0,
        "quarantined": len(rejected),
        "capture": str(capture_path),
        "snapshot_hash": snapshot_hash,
    }
