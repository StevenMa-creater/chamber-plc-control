"""Guard against drift between the IEC 61131-3 source (plc/*.st) and the Python twin."""
import re
from dataclasses import fields
from pathlib import Path

from sim.controller import ALARM_TEXT, Params, State

PLC = Path(__file__).resolve().parents[1] / "plc"


def _st(name):
    return (PLC / name).read_text(encoding="utf-8")


def test_state_enum_identical():
    st = dict((k, int(v)) for k, v in re.findall(r"^\s*(\w+)\s*:=\s*(\d+)", _st("DUT_Types.st"), re.M)
              if k in State.__members__)
    assert st == {s.name: int(s) for s in State}


def test_parameter_defaults_identical():
    src = _st("GVL_HMI.st")
    for f in fields(Params):
        m = re.search(rf"par_{f.name}\s*:\s*(REAL|TIME)\s*:=\s*([^;]+);", src)
        assert m, f"par_{f.name} missing in GVL_HMI.st"
        typ, raw = m.groups()
        val = float(raw.replace("T#", "").replace("S", "")) if typ == "TIME" else float(raw)
        assert val == f.default, f.name


def test_alarm_count_identical():
    main = _st("MAIN.st")
    conds = set(int(i) for i in re.findall(r"aCond\[(\d+)\]\s*:=", main))
    assert conds == set(ALARM_TEXT) and "ARRAY[1..14]" in _st("GVL_HMI.st")


def test_all_outputs_written():
    """Every %Q output declared in GVL_IO must be assigned in MAIN (no dead outputs)."""
    outs = re.findall(r"(xq_\w+)\s+AT %Q", _st("GVL_IO.st"))
    main = _st("MAIN.st")
    missing = [o for o in outs if not re.search(rf"^\s*{o}\s*:=", main, re.M)]
    assert not missing, missing
