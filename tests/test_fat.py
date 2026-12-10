"""FAT cases T01-T17 (closed loop: PLC twin <-> plant model)."""
import pytest

from sim.scenarios import ALL


@pytest.mark.parametrize("case", ALL, ids=lambda f: f.__name__)
def test_fat(case):
    r = case()
    assert r.passed, f"{r.id} {r.title}: {r.measured}"
