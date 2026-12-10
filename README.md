# chamber-plc-control

**PLC control of a semiconductor process-chamber vacuum system — IEC 61131-3 Structured Text, interlock & safety design, and a closed-loop software-in-the-loop (SIL) FAT.**

[中文说明](README.zh-CN.md)

![cycle](docs/figures/cycle.png)

## What it is
A complete electrical-control package for the vacuum subsystem of a 300 mm process chamber (dry roughing pump + turbo pump, rough / foreline / gate / vent valves, three vacuum gauges), written the way an equipment electrical engineer delivers it:

| Deliverable | Where |
|---|---|
| PLC program (TwinCAT 3 / CODESYS-style ST): sequence state machine, interlock permissives, latched alarms, valve & gauge function blocks | [`plc/`](plc) |
| Control architecture & design rules | [`docs/01_电气设计说明.md`](docs/01_电气设计说明.md) |
| I/O assignment to EtherCAT terminals (EL1809 ×2, EL2809, EL3064) | [`docs/02_IO分配表.md`](docs/02_IO分配表.md) |
| Cause & effect interlock matrix (14 alarms) | [`docs/03_安全联锁矩阵.md`](docs/03_安全联锁矩阵.md) |
| Electrical BOM, 24 V power budget, motor-protection sizing | [`docs/04_电气BOM与选型计算.md`](docs/04_电气BOM与选型计算.md) |
| Commissioning procedure (I/O check, safety circuit, LOTO) | [`docs/05_调试作业指导书.md`](docs/05_调试作业指导书.md) |
| FAT report, auto-generated, **17/17 passed** | [`docs/06_FAT测试验收报告.md`](docs/06_FAT测试验收报告.md) |

## Design highlights
- **Fail-safe by construction** – normally-closed spring-return valves; gauge wire-break is read as atmosphere; any latched alarm drives the sequence to `SAFE_STOP`.
- **Interlocks independent of the sequence** – permissives are computed outside the state machine and also gate maintenance-mode manual commands, so they cannot be bypassed (FAT T13).
- **Break-before-make** switching rough → high vacuum and high vacuum → vent (FAT T02).
- **Hard-wired EMO** – two-channel safety relay with EDM removes solenoid and pump power; the PLC only monitors it ([safety circuit](docs/figures/safety_circuit.png)).
- **Turbo protection** – a silent dry-pump stop is caught by the foreline-pressure trip in 1.3 s; the gate valve isolates the turbo and the chamber keeps its vacuum:

![T10](docs/figures/fault_T10.png)

## How it is verified
The ST code cannot run without a PLC runtime, so `sim/controller.py` mirrors `plc/MAIN.st` block by block (same variable names, same scan order) and runs in closed loop with a lumped-parameter chamber model (`sim/plant.py`, 100 ms scan). Fault injection covers EMO, CDA loss, cooling-water loss, large leak, stuck gate valve, silent dry-pump stop, pressure burst, gauge wire break, door-switch loss and alarm-reset logic.

`tests/test_st_consistency.py` parses the `.st` sources and fails if the state enum, parameter defaults, alarm numbering or output assignments drift from the Python twin.

```bash
pip install numpy matplotlib schemdraw pytest
python -m pytest -q          # 31 tests: function blocks, FAT cases, ST <-> twin consistency
python run_fat.py            # regenerates docs/06 report + figures
```

## Scope and limits
- Logic verification, not hardware: wiring is verified on site with the commissioning procedure.
- Plant parameters are typical values used to exercise every logic branch, not to predict real pump-down times.
- Part numbers in the BOM are an example selection; safety integrity (ISO 13849-1 PL) is not claimed.

## Layout
```
plc/    DUT_Types.st  GVL_IO.st  GVL_HMI.st  FB_Valve.st  FB_Gauge.st  MAIN.st
sim/    iec.py (TON/TOF/R_TRIG)  controller.py  plant.py  harness.py  scenarios.py
tests/  test_blocks.py  test_fat.py  test_st_consistency.py
docs/   01–06 engineering documents + figures
tools/  draw_diagrams.py
```

MIT License.
