"""The README example must keep showing the state rules it describes."""

import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "synthetic_week", Path(__file__).resolve().parents[1] / "examples/synthetic_week.py"
)
example = importlib.util.module_from_spec(spec)
spec.loader.exec_module(example)


@pytest.mark.integration
def test_synthetic_week_shows_each_state_rule(dsn, tmp_path):
    log, timeline, counts = example.run(dsn, tmp_path)
    assert [health for *_, health in log].count("incomplete") == 1
    statuses = {
        job: [s for (_, job_id, _), (s, _) in timeline.items() if job_id == job]
        for job in ("101", "202", "123456")
    }
    assert statuses == {
        "101": ["open", "uncertain", "open", "open"],
        "202": ["open", "uncertain", "uncertain", "open"],
        "123456": ["open", "closed", "open"],
    }
    assert timeline["greenhouse", "202", 2][1] == "collection_incomplete"
    assert timeline["greenhouse", "202", 3][1] == "absent_from_complete_feed"
    assert counts == {"attempts": 8, "batches": 6, "observations": 8}
