"""Transfer boundaries: exclude credentials/data and reject symlink escapes."""

import importlib.util
import json
import tarfile
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "bundle", Path(__file__).resolve().parents[1] / "scripts/cloud/package.py"
)
bundle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bundle)


@pytest.fixture
def source_tree(tmp_path):
    root = tmp_path / "source"
    for name in (
        "pyproject.toml",
        "requirements.lock",
        "requirements-airflow.lock",
        "compose.yaml",
        "scripts/cloud/server-bootstrap.sh",
        "scripts/cloud/oci-host.py",
        "scripts/cloud/package.py",
        "src/jobtrace/cli.py",
        "tests/fixtures/open.json",
    ):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}\n")
    return root


def test_transfer_excludes_credentials_collected_data_and_build_outputs(source_tree):
    for name in (
        ".env",
        "data/raw/private.json",
        ".venv/credentials.py",
        "dbt/target/manifest.json",
        "tests/__pycache__/cached.py",
    ):
        path = source_tree / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("DO NOT TRANSFER")
    manifest = bundle.build_bundle(source_tree)
    archive = source_tree / "artifacts/cloud" / manifest["archive"]
    with tarfile.open(archive) as tar:
        names = tar.getnames()
        assert "tests/fixtures/open.json" in names
        assert all(b"DO NOT TRANSFER" not in tar.extractfile(m).read() for m in tar)
    assert set(names) == set(manifest["files"])
    assert json.loads((archive.parent / "bundle-manifest.json").read_text())["target"] == "cloud"


@pytest.mark.parametrize("parent_link", [False, True])
def test_transfer_rejects_symlink_escape(source_tree, tmp_path, parent_link):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.py").write_text("secret")
    if parent_link:
        (source_tree / "src/jobtrace/escape").symlink_to(outside, target_is_directory=True)
        # Recursive enumeration may not traverse directory links; required members
        # must still refuse a symlinked parent, even if it points at a valid file.
        original = source_tree / "scripts/cloud/oci-host.py"
        original.unlink()
        (source_tree / "scripts/cloud").rename(source_tree / "scripts/original-cloud")
        (outside / "oci-host.py").write_text("secret")
        (outside / "server-bootstrap.sh").write_text("secret")
        (outside / "package.py").write_text("secret")
        (source_tree / "scripts/cloud").symlink_to(outside, target_is_directory=True)
    else:
        (source_tree / "src/jobtrace/secret.py").symlink_to(outside / "secret.py")
    with pytest.raises(ValueError, match="refusing symlink"):
        bundle.build_bundle(source_tree)
    assert not (source_tree / "artifacts/cloud/jobtrace-source.tar.gz").exists()
