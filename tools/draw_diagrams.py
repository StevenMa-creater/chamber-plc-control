"""Draw docs/figures/safety_circuit.png (hard-wired EMO chain) and system_architecture.png."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
import schemdraw
import schemdraw.elements as elm

FIG = Path(__file__).resolve().parents[1] / "docs" / "figures"


def safety_circuit():
    with schemdraw.Drawing(show=False) as d:
        d.config(fontsize=10, unit=2.2)
        d += elm.Line().right(0.6).at((0, 0)).label("+24 V DC", loc="left")
        d += elm.Fuse().right().label("F1 2A")
        d += elm.Button(nc=True).right().label("S1 EMO\nfront")
        d += elm.Button(nc=True).right().label("S2 EMO\nrear")
        d += elm.Label().label("(2-channel EMO chain drawn as one line)", loc="bottom").at((5, -1.2))
        d += elm.Line().right(1)
        d += (k0 := elm.Ic(pins=[elm.IcPin(name="S11", side="left", anchorname="S11"),
                                 elm.IcPin(name="13", side="right", anchorname="O13"), elm.IcPin(name="23", side="right", anchorname="O23"),
                                 elm.IcPin(name="Y1", side="bottom"), elm.IcPin(name="41", side="top", anchorname="A41")],
                           size=(4.2, 3.2), edgepadW=.8).anchor("S11").label("K0\nsafety relay", "center", fontsize=9))
        # output 13 -> solenoid supply bus
        d += elm.Line().at(k0.O13).right(1.2)
        d += elm.Dot()
        d += elm.Line().right(3).label("+24 V_SV  → solenoid valves\n Y1 V1, Y2 V2, Y3 GV, Y4 V3\n(switched by PLC EL2809)", loc="right")
        # output 23 -> contactor coils via PLC enables
        d += elm.Line().at(k0.O23).right(1.2)
        d += elm.Switch().right().label("PLC DO\nDryPumpStart")
        d += elm.Inductor2(loops=2).right().label("K1 coil dry pump\n(K2 turbo: same)")
        d += elm.Ground().right()
        # EDM feedback loop
        d += elm.Line().at(k0.Y1).down(1.2)
        d += elm.Button(nc=True).right().label("K1, K2 NC\n(EDM feedback)", loc="bottom")
        d += elm.Line().right(1)
        d += elm.Label().label("Y2 (reset input)", loc="right")
        # aux to PLC
        d += elm.Line().at(k0.A41).up(1)
        d += elm.Label().label("aux 41-42 → PLC xi_SafetyOK", loc="top")
        d.save(str(FIG / "safety_circuit.png"), dpi=170)


def architecture():
    fig, ax = plt.subplots(figsize=(10, 5.2))
    ax.set_xlim(0, 100); ax.set_ylim(0, 54); ax.axis("off")

    def box(x, y, w, h, txt, fc="#ebf4ff", ec="#2c5282", fs=8.5):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4", fc=fc, ec=ec, lw=1.2))
        ax.text(x + w / 2, y + h / 2, txt, ha="center", va="center", fontsize=fs)

    def arrow(x1, y1, x2, y2, txt="", c="#4a5568", ls="-"):
        ax.annotate("", (x2, y2), (x1, y1), arrowprops=dict(arrowstyle="->", color=c, lw=1.2, ls=ls))
        if txt:
            ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 0.8, txt, fontsize=7, ha="center", color=c)

    box(2, 42, 20, 9, "HMI / Host\n(SECS/GEM via EAP)", "#f7fafc")
    box(30, 40, 26, 12, "IPC  TwinCAT 3 PLC\nMAIN: sequence\ninterlocks · alarms", "#e6fffa", "#2c7a7b")
    box(64, 42, 33, 9, "Safety relay K0 (hard-wired)\nEMO chain · EDM · cat.3", "#fff5f5", "#c53030")
    arrow(22, 46.5, 30, 46.5, "ADS / OPC UA")
    arrow(64, 46.5, 56, 46.5, "aux contact", "#c53030")
    box(30, 24, 26, 9, "EtherCAT: EK1100\nEL1809 ×2 · EL2809 · EL3064", "#ebf8ff")
    arrow(43, 40, 43, 33, "EtherCAT")
    box(2, 4, 18, 12, "Gauges\nPG1 Pirani (chamber)\nIG1 cold cathode\nPG2 Pirani (foreline)")
    box(23, 4, 20, 12, "Valves (pneumatic, NC)\nV1 rough · V2 foreline\nGV gate · V3 N2 vent\n+ open/closed limit sw.")
    box(46, 4, 22, 12, "Pumps\ndry pump (K1, 400 V 3~)\nturbo + controller (K2)\nrun / at-speed / fault")
    box(71, 4, 26, 12, "Utilities & safety I/O\nCDA switch · water flow\ndoor closed / lock · ATM sw.\nsignal tower · buzzer")
    for x in (11, 33, 57, 84):
        arrow(43, 24, x, 16, c="#2b6cb0")
    arrow(80, 42, 57, 16.3, "power removal", "#c53030", ls="--")
    arrow(80, 42, 36, 16.3, "", "#c53030", ls="--")
    ax.text(50, 0.5, "chamber-plc-control — control architecture (example selection; verify part numbers against vendor catalogues)",
            ha="center", fontsize=7.5, color="grey")
    fig.tight_layout()
    fig.savefig(FIG / "system_architecture.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    architecture()
    safety_circuit()
    print("ok")
