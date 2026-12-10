"""IEC 61131-3 standard function blocks (TON, TOF, R_TRIG) for a fixed scan time."""


class TON:
    """On-delay timer: Q goes TRUE after IN has been TRUE for PT seconds."""

    def __init__(self):
        self.et = 0.0
        self.Q = False

    def __call__(self, IN: bool, PT: float, dt: float):
        self.et = min(self.et + dt, PT) if IN else 0.0
        self.Q = IN and self.et >= PT - 1e-9
        return self.Q


class TOF:
    """Off-delay timer: Q stays TRUE for PT seconds after IN falls."""

    def __init__(self):
        self.et = 0.0
        self.Q = False
        self._was = False

    def __call__(self, IN: bool, PT: float, dt: float):
        if IN:
            self.Q, self.et = True, 0.0
        elif self.Q:
            self.et += dt
            if self.et >= PT - 1e-9:
                self.Q = False
        self._was = IN
        return self.Q


class R_TRIG:
    def __init__(self):
        self._m = False
        self.Q = False

    def __call__(self, CLK: bool):
        self.Q = CLK and not self._m
        self._m = CLK
        return self.Q
