"""Build an allowlisted source bundle; never transfer secrets or collected evidence."""

import argparse
import hashlib
import json
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def build_bundle(root, target="cloud"):
    if target not in ("cloud", "homelab"):
        raise ValueError("unsupported bundle target")
    names = ["pyproject.toml", "requirements.lock", "requirements-airflow.lock", "compose.yaml"]
    if target == "homelab":
        names += [
            "compose.homelab.yaml",
            "README.md",
            ".gitignore",
            "docs/HOMELAB.md",
            "docs/ACCEPTANCE.md",
            "docs/SOURCE_POLICY.md",
            "docs/ARCHITECTURE.md",
            "docs/STATUS.md",
            "locks/airflow-3.4.0-python3.12-constraints.txt",
        ]
    files = [root / name for name in names]
    blocked = {"target", "dbt_packages", "logs", "__pycache__", ".venv", "data"}
    for folder, suffixes in (
        ("src/jobtrace", {".py", ".sql"}),
        ("dags", {".py"}),
        ("tests", {".py", ".json"}),
        ("dbt", {".sql", ".yml"}),
    ):
        files += [
            p
            for p in (root / folder).rglob("*")
            if p.is_file()
            and p.suffix in suffixes
            and not blocked.intersection(p.relative_to(root / folder).parts)
        ]
    files += [p for p in (root / "scripts").glob("*") if p.suffix in (".sh", ".py")]
    files += [
        root / "scripts/cloud/server-bootstrap.sh",
        root / "scripts/cloud/oci-host.py",
        root / "scripts/cloud/package.py",
    ]
    if target == "homelab":
        files += list((root / "scripts/homelab").glob("*.sh"))
    files = sorted(set(files))
    # Check every member before writing; a symlinked parent must also be refused.
    for path in files:
        relative = path.relative_to(root)
        if any(
            (root / Path(*relative.parts[:n])).is_symlink()
            for n in range(1, len(relative.parts) + 1)
        ):
            raise ValueError(f"refusing symlink in runtime bundle: {relative}")
        if not path.is_file():
            raise ValueError(f"required bundle member missing: {relative}")
    output = root / "artifacts" / target
    output.mkdir(parents=True, exist_ok=True)
    archive = output / "jobtrace-source.tar.gz"
    with tarfile.open(archive, "w:gz", dereference=False) as tar:
        for path in files:
            tar.add(path, arcname=path.relative_to(root), recursive=False)
    manifest = {
        "archive": archive.name,
        "target": target,
        "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "files": [str(p.relative_to(root)) for p in files],
        "excludes": ["credentials", "data", ".env", "local environments", "private records"],
    }
    (output / "bundle-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=("cloud", "homelab"), default="cloud")
    args = parser.parse_args()
    result = build_bundle(ROOT, args.target)
    print(
        json.dumps(
            {
                "archive": str(ROOT / "artifacts" / args.target / result["archive"]),
                "sha256": result["sha256"],
                "files": len(result["files"]),
            }
        )
    )
