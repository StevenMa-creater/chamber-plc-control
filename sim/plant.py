"""Lumped-parameter plant model: 300 mm process chamber + dry pump + turbo pump.

Pressure ODEs are integrated with the exact solution of the linear step
    V dp/dt = Q_in - S_tot * p   ->   p(t+dt) = p_eq + (p - p_eq) exp(-S_tot dt / V)
which stays stable over the 10 decades between atmosphere and base pressure.
Simplifications (documented in README): conductance of rough / foreline lines
lumped into the pump speeds; turbo compression ratio assumed infinite; the dry
pump serves the rough line and the foreline in parallel at full speed.
"""
import math
from dataclasses import dataclass, field

P_ATM = 1.013e5


@dataclass
class PlantParams:
    V: float = 0.10            # chamber volume, m^3
    Vf: float = 0.005          # foreline + turbo exhaust volume, m^3
    S_dry: float = 0.010       # dry pump speed, m^3/s (36 m^3/h)
    p_ult_dry: float = 0.5     # dry pump ultimate pressure, Pa
    S_turbo: float = 0.50      # effective turbo speed at chamber (incl. GV), m^3/s
    t_spinup: float = 120.0    # turbo 0 -> 100 % speed, s
    t_spindown: float = 300.0
    q_out0: float = 1.5e-4     # outgassing at t0, Pa m^3/s
    t_out0: float = 600.0
    C_vent: float = 0.002      # N2 vent conductance-equivalent, m^3/s
    C_back: float = 1.0e-4     # back-flow through a STOPPED dry pump (exhaust at atm), m^3/s
    t_valve: float = 1.0       # V1/V2/V3 stroke time, s
    t_gate: float = 3.0        # gate valve stroke time, s
    t_dry_start: float = 3.0


@dataclass
class Faults:
    leak: float = 0.0              # real leak into chamber, Pa m^3/s
    emo: bool = False
    cda_low: bool = False
    water_lost: bool = False
    door_switch_lost: bool = False
    dry_trip: bool = False
    dry_silent_stop: bool = False   # pump stops but fault contact NOT signalled
    turbo_fault: bool = False
    stuck: set = field(default_factory=set)     # valve names that do not move
    gauge_break: set = field(default_factory=set)  # 'PG1','IG1','PG2'


class Plant:
    VALVES = ("V1", "V2", "GV", "V3")

    def __init__(self, par: PlantParams | None = None):
        self.par = par or PlantParams()
        self.f = Faults()
        self.p = P_ATM
        self.pf = P_ATM
        self.turbo = 0.0            # speed fraction
        self.dry_run = False
        self._dry_t = 0.0
        self.pos = {v: 0.0 for v in self.VALVES}
        self.t_pump = 0.0           # time since chamber first evacuated (outgassing clock)
        self.door_closed = True
        self.door_locked = False

    # ----------------------------------------------------------- sensors
    @staticmethod
    def _volt(p_pa, offset, lo, hi):
        p = min(max(p_pa, lo), hi)
        return (math.log10(p / 100.0) + offset) / 1.667

    def inputs(self) -> dict:
        f, ls = self.f, {}
        for v in self.VALVES:
            ls[v + "_Open"] = self.pos[v] >= 1.0
            ls[v + "_Closed"] = self.pos[v] <= 0.0
        u = {"PG1": self._volt(self.p, 11.33, 5e-2, P_ATM),
             "IG1": self._volt(self.p, 9.333, 1e-7, 1.0),
             "PG2": self._volt(self.pf, 11.33, 5e-2, P_ATM)}
        raw = {k: 0 if k in f.gauge_break else int(round(min(u[k], 10.0) / 10.0 * 32767)) for k in u}
        return dict(
            SafetyOK=not f.emo, DoorClosed=self.door_closed and not f.door_switch_lost,
            DoorLocked=self.door_locked, CdaOK=not f.cda_low, WaterFlowOK=not f.water_lost,
            DryPumpRun=self.dry_run, DryPumpFault=f.dry_trip,
            TurboAtSpeed=self.turbo >= 0.9 and not f.turbo_fault, TurboFault=f.turbo_fault,
            AtmSwitch=self.p >= 9.5e4,
            ai_PG1=raw["PG1"], ai_IG1=raw["IG1"], ai_PG2=raw["PG2"], **ls)

    # ----------------------------------------------------------- dynamics
    def step(self, q: dict, dt: float):
        P, f = self.par, self.f
        power = not f.emo                     # safety relay removes actuator power
        air = power and not f.cda_low
        # valves (spring-return, normally closed)
        for v in self.VALVES:
            if v in f.stuck:
                continue
            tgt = 1.0 if (air and q.get(v + "_Sol", False)) else 0.0
            rate = dt / (P.t_gate if v == "GV" else P.t_valve)
            if tgt > 0.5:
                self.pos[v] = min(1.0, self.pos[v] + rate)
            else:
                self.pos[v] = max(0.0, self.pos[v] - rate)
        # door lock
        self.door_locked = power and q.get("DoorLock", False)
        # dry pump
        want = power and q.get("DryPumpStart", False) and not f.dry_trip and not f.dry_silent_stop
        if want:
            self._dry_t += dt
            self.dry_run = self._dry_t >= P.t_dry_start
        else:
            self._dry_t, self.dry_run = 0.0, False
        # turbo (needs backing; trips internally in practice — here it just coasts)
        drive = power and q.get("TurboStart", False) and self.dry_run and not f.turbo_fault
        if drive and self.pf < 1000.0:
            self.turbo = min(1.0, self.turbo + dt / P.t_spinup)
        else:
            self.turbo = max(0.0, self.turbo - dt / P.t_spindown)

        o = {v: self.pos[v] > 0.0 for v in self.VALVES}   # partially open valves conduct
        # chamber
        if self.p < 1e3 or self.t_pump > 0:
            self.t_pump += dt
        q_out = P.q_out0 * P.t_out0 / (P.t_out0 + self.t_pump) if self.p < 1e3 else 0.0
        q_in, s_tot = q_out + f.leak, 0.0
        if o["V1"] and self.dry_run:
            s_tot += P.S_dry
            q_in += P.S_dry * P.p_ult_dry
        q_turbo_gas = 0.0
        if o["GV"]:
            s_t = P.S_turbo * self.turbo
            s_tot += s_t
            q_turbo_gas = s_t * self.p
        if o["V3"]:
            s_tot += P.C_vent
            q_in += P.C_vent * 1.05e5
        self.p = self._advance(self.p, q_in, s_tot, P.V, dt)
        self.p = min(self.p, 1.03e5)          # over-pressure relief / check valve
        if self.p >= 9.5e4 and not o["GV"]:
            self.t_pump = 0.0                  # vented: outgassing clock restarts
        # foreline (turbo exhaust) — pumped by dry pump through V2
        qf, sf = q_turbo_gas + 1e-6, 0.0
        if o["V2"] and self.dry_run:
            sf = P.S_dry
            qf += P.S_dry * P.p_ult_dry
        elif o["V2"]:
            sf = P.C_back                      # stopped pump: air leaks back from exhaust
            qf += P.C_back * P_ATM
        self.pf = self._advance(self.pf, qf, sf, P.Vf, dt)
        self.pf = min(self.pf, P_ATM)

    @staticmethod
    def _advance(p, q_in, s, v, dt):
        if s <= 0.0:
            return p + q_in * dt / v
        p_eq = q_in / s
        return p_eq + (p - p_eq) * math.exp(-s * dt / v)
