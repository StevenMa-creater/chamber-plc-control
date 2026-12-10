"""Unit tests of the function blocks (FB_Valve, FB_Gauge, TON/TOF)."""
import math

import pytest

from sim.controller import FB_Gauge, FB_Valve
from sim.iec import TOF, TON
from sim.plant import Plant

DT = 0.1


def test_ton_tof():
    t = TON()
    for _ in range(9):
        assert not t(True, 1.0, DT)
    assert t(True, 1.0, DT)
    assert not t(False, 1.0, DT)
    f = TOF()
    f(True, 1.0, DT)
    for _ in range(9):
        assert f(False, 1.0, DT)
    assert not f(False, 1.0, DT)


@pytest.mark.parametrize("p", [1e5, 1e3, 10.0, 0.1])
def test_pirani_scaling_roundtrip(p):
    u = (math.log10(p / 100) + 11.33) / 1.667
    g = FB_Gauge(11.33)
    g(int(round(u / 10 * 32767)), DT)
    assert g.rPressurePa == pytest.approx(p, rel=0.01)   # 12-bit quantisation < 1 %


def test_gauge_wire_break_debounced():
    g = FB_Gauge(9.333)
    for _ in range(4):
        g(0, DT)
        assert not g.bFault
    g(0, DT)
    assert g.bFault and g.rPressurePa == 1e5          # fault -> worst case (atmosphere)


def test_valve_permit_and_failsafe():
    v = FB_Valve(5)
    v(True, False, False, True, False, DT)
    assert not v.bSolenoid                              # no permit -> no output
    v(True, True, False, True, False, DT)
    assert v.bSolenoid


def test_valve_feedback_timeout_latches_and_resets():
    v = FB_Valve(1.0)
    for _ in range(11):                                 # commanded open, never arrives
        v(True, True, False, True, False, DT)
    assert v.bFault and not v.bSolenoid
    v(False, True, False, True, True, DT)               # reset with cause gone
    assert not v.bFault


def test_valve_both_limit_switches():
    v = FB_Valve(5)
    for _ in range(3):
        v(False, True, True, True, False, DT)
    assert v.bFault


def test_plant_rough_pumpdown_matches_analytic():
    """Rough pump-down with V1 open: p(t) = p_ult + (p0-p_ult) exp(-S t / V)."""
    pl = Plant()
    pl.dry_run = True
    pl._dry_t = 10
    pl.pos["V1"] = 1.0
    pl.par.q_out0 = 0.0
    q = {"V1_Sol": True, "DryPumpStart": True}
    for _ in range(300):
        pl.step(q, DT)
    P = pl.par
    exact = P.p_ult_dry + (1.013e5 - P.p_ult_dry) * math.exp(-P.S_dry * 30.0 / P.V)
    assert pl.p == pytest.approx(exact, rel=1e-6)
