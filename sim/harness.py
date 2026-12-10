"""Closed-loop SIL harness: PLC scan (100 ms) <-> plant model."""
from dataclasses import dataclass, field

from .controller import Controller, HMI, Params, State
from .plant import Plant, PlantParams


@dataclass
class Trace:
    t: list = field(default_factory=list)
    p: list = field(default_factory=list)
    pf: list = field(default_factory=list)
    turbo: list = field(default_factory=list)
    state: list = field(default_factory=list)
    pos: list = field(default_factory=list)


class Rig:
    def __init__(self, par: Params | None = None, ppar: PlantParams | None = None):
        self.plc = Controller(par)
        self.plant = Plant(ppar)
        self.hmi = HMI()
        self.t = 0.0
        self.tr = Trace()
        self.q = {}

    @property
    def state(self):
        return self.plc.eState

    def step(self):
        xi = self.plant.inputs()
        self.q = self.plc.scan(xi, self.hmi)
        self.plant.step(self.q, self.plc.dt)
        self.t += self.plc.dt
        tr = self.tr
        tr.t.append(self.t); tr.p.append(self.plant.p); tr.pf.append(self.plant.pf)
        tr.turbo.append(self.plant.turbo); tr.state.append(int(self.plc.eState))
        tr.pos.append(dict(self.plant.pos))

    def run(self, seconds):
        for _ in range(int(round(seconds / self.plc.dt))):
            self.step()

    def run_until(self, cond, timeout):
        n = int(round(timeout / self.plc.dt))
        for _ in range(n):
            self.step()
            if cond(self):
                return self.t
        return None

    def pulse(self, name, seconds=0.3):
        setattr(self.hmi, name, True)
        self.run(seconds)
        setattr(self.hmi, name, False)
        self.run(0.2)

    def pump_down_to_ready(self, timeout=3600):
        self.run(1.0)
        self.pulse("Start")
        return self.run_until(lambda r: r.state == State.READY, timeout)
