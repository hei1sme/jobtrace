import os
from pathlib import Path

import pytest

from jobtrace.store import connect, migrate


@pytest.fixture
def dsn():
    value = os.environ.get("JOBTRACE_TEST_DATABASE_URL")
    if not value:
        pytest.skip("set JOBTRACE_TEST_DATABASE_URL to a disposable test database")
    # Refuse to clear application data accidentally.
    with connect(value) as conn:
        name = conn.execute("select current_database() name").fetchone()["name"]
        if not name.endswith("_test"):
            pytest.fail("integration database name must end in _test")
    migrate(value)
    with connect(value) as conn:
        conn.execute(
            "truncate jobtrace.attempts,jobtrace.batches,jobtrace.observations,"
            "jobtrace.job_state,jobtrace.quarantine restart identity cascade"
        )
    return value


@pytest.fixture
def fixture_dir():
    return Path(__file__).parent / "fixtures"
