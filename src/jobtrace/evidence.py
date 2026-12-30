"""Immutable, hash-verified evidence. Local hashes detect damage, not hostile owners."""

import hashlib
import json
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path

MAX_BYTES = 2_000_000


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def digest(body):
    return hashlib.sha256(body).hexdigest()


def timestamp(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp must have a timezone")
    return parsed.astimezone(UTC).isoformat()


def utcnow():
    return datetime.now(UTC).isoformat()


def software_hash():
    root = Path(__file__).parent
    hasher = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.suffix in (".py", ".sql"):
            hasher.update(path.relative_to(root).as_posix().encode() + b"\0" + path.read_bytes())
    return hasher.hexdigest()


def immutable(path: Path, body: bytes):
    """Publish complete bytes atomically; competing writers must agree."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.parent / f".{uuid.uuid4()}.tmp"
    try:
        with temp.open("xb") as stream:
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temp, path)
            path.chmod(0o444)
        except FileExistsError:
            if path.read_bytes() != body:
                raise ValueError("immutable evidence collision or corruption") from None
    finally:
        temp.unlink(missing_ok=True)


def save_capture(root: Path, capture: dict):
    """Raw bytes precede their manifest; secrets/HTTP authorization headers are excluded."""
    manifest = {k: v for k, v in capture.items() if k != "pages"}
    manifest["pages"] = []
    for page in capture["pages"]:
        body = page["body"]
        raw_hash = digest(body)
        immutable(root / "raw" / f"{raw_hash}.bin", body)
        manifest["pages"].append(
            {**{k: v for k, v in page.items() if k != "body"}, "raw_hash": raw_hash}
        )
    body = canonical(manifest)
    path = root / "captures" / f"{digest(body)}.json"
    immutable(path, body)
    return path.resolve()


def load_capture(root: Path, path: Path):
    body = path.read_bytes()
    if path.stem != digest(body):
        raise ValueError("capture hash mismatch")
    capture = json.loads(body)
    for page in capture["pages"]:
        key = page["raw_hash"]
        if len(key) != 64 or any(c not in "0123456789abcdef" for c in key):
            raise ValueError("invalid raw hash")
        raw = (root / "raw" / f"{key}.bin").read_bytes()
        if digest(raw) != key:
            raise ValueError("raw evidence hash mismatch")
        page["body"] = raw
    timestamp(capture["interval_start"])
    timestamp(capture["observed_at"])
    return capture


def fixture_capture(path: Path, interval: str | None = None):
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("fixture exceeds size limit")
    capture = json.loads(path.read_bytes())
    capture["synthetic"] = True
    if not capture["board"].startswith("fixture-"):
        capture["board"] = "fixture-" + capture["board"]
    capture["interval_start"] = timestamp(interval or capture["interval_start"])
    capture["observed_at"] = timestamp(capture["observed_at"])
    for page in capture["pages"]:
        page["body"] = (
            page.pop("body_text").encode()
            if "body_text" in page
            else canonical(page.pop("payload"))
        )
    return capture
