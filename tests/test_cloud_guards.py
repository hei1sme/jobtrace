import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "oci_host", Path(__file__).resolve().parents[1] / "scripts/cloud/oci-host.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_empty_tenancy_fits_free_envelope():
    module.check_free_budget([], 0)


@pytest.mark.parametrize(
    "instances,disks,cpu,memory",
    [
        ([{"shape": module.SHAPE, "ocpus": 1, "memory": 6}], 0, 2, 12),
        ([], 151, 2, 12),
        ([], 0, 4, 12),
        ([], 0, 2, 24),
        ([], 0, 0.5, 6),
    ],
)
def test_excess_allocations_cannot_be_launched(instances, disks, cpu, memory):
    with pytest.raises(ValueError):
        module.check_free_budget(instances, disks, cpu, memory)
