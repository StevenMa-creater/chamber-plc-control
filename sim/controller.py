"""Python mirror of plc/MAIN.st, FB_Valve.st, FB_Gauge.st (1:1 structure).

Any change to the ST code must be reflected here; tests/ exercise this twin.
"""
from dataclasses import dataclass, field
from enum import IntEnum

from .iec import TON, TOF, R_TRIG


class State(IntEnum):
    IDLE = 0
    PREPARE = 10
    ROUGHING = 20
    CROSSOVER = 30
    HIGH_VAC = 40
    READY = 50
    VENTING = 60
    SAFE_STOP = 90


ALARM_TEXT = {
    1: "A01 急停/安全回路断开 (EMO / safety chain open)",
    2: "A02 运行中门打开 (door opened during cycle)",
    3: "A03 压缩空气压力低 (CDA low)",
    4: "A04 冷却水断流 (cooling water lost)",
    5: "A05 干泵故障/无运行反馈 (dry pump fault)",
    6: "A06 分子泵故障 (turbo pump fault)",
    7: "A07 阀门位置反馈故障 (valve feedback fault)",
    8: "A08 粗抽超时-疑似泄漏 (roughing timeout, leak suspected)",
    9: "A09 高真空时前级压力高 (foreline high in HV)",
    10: "A10 高真空压力突升 (pressure burst in HV)",
    11: "A11 真空规故障/断线 (gauge fault / wire break)",
    12: "A12 分子泵升速超时 (turbo spin-up timeout)",
    13: "A13 放气超时 (vent timeout)",
    14: "A14 本底真空未达到 (base pressure not reached)",
}


@dataclass
class Params:  # GVL_HMI par_*
    CrossoverPa: float = 10.0
    GvMaxDpPa: float = 20.0
    TurboStartPa: float = 100.0
    ForelineTripPa: float = 500.0
    BasePa: float = 5.0e-4
    HvBurstPa: float = 1.0
    tPrepare: float = 30.0
    tRough: float = 600.0
    tTurboSpin: float = 600.0
    tHighVac: float = 1800.0
    tVent: float = 300.0
    tDryRunOn: float = 600.0


@dataclass
class HMI:  # GVL_HMI commands
    Start: bool = False
    Vent: bool = False
    PumpsOff: bool = False
    Reset: bool = False
    Maintenance: bool = False
    ManDryPump: bool = False
    ManTurbo: bool = False
    ManV1: bool = False
    ManV2: bool = False
    ManGV: bool = False
    ManV3: bool = False


class FB_Valve:
    def __init__(self, tTravel):
        self.tTravel = tTravel
        self.bSolenoid = self.bIsOpen = self.bIsClosed = self.bFault = False
        self.tonMismatch, self.tonBothLs = TON(), TON()

    def __call__(self, bCmdOpen, bPermit, bLsOpen, bLsClosed, bReset, dt):
        self.bSolenoid = bCmdOpen and bPermit and not self.bFault
        self.bIsOpen = bLsOpen and not bLsClosed
        self.bIsClosed = bLsClosed and not bLsOpen
        self.tonMismatch((self.bSolenoid and not self.bIsOpen) or
                         (not self.bSolenoid and not self.bIsClosed), self.tTravel, dt)
        self.tonBothLs(bLsOpen and bLsClosed, 0.2, dt)
        if self.tonMismatch.Q or self.tonBothLs.Q:
            self.bFault = True
        elif bReset and not (bLsOpen and bLsClosed):
            self.bFault = False
        if self.bFault:
            self.bSolenoid = False


class FB_Gauge:
    def __init__(self, rOffset, rSlope=1.667, rUmin=0.5, rUmax=10.2):
        self.rOffset, self.rSlope, self.rUmin, self.rUmax = rOffset, rSlope, rUmin, rUmax
        self.rVolt = 0.0
        self.rPressurePa = 1e5
        self.bFault = False
        self.tonFault = TON()

    def __call__(self, iRaw, dt):
        self.rVolt = iRaw * 10.0 / 32767.0
        self.bFault = self.tonFault((self.rVolt < self.rUmin) or (self.rVolt > self.rUmax), 0.5, dt)
        if not self.bFault:
            self.rPressurePa = 100.0 * 10.0 ** (self.rSlope * self.rVolt - self.rOffset)
        else:
            self.rPressurePa = 1.0e5


class Controller:
    """PROGRAM MAIN."""

    def __init__(self, par: Params | None = None, scan=0.1):
        self.par = par or Params()
        self.dt = scan
        self.eState = State.IDLE
        self.fbPG1, self.fbIG1, self.fbPG2 = FB_Gauge(11.33), FB_Gauge(9.333), FB_Gauge(11.33)
        self.fbV1, self.fbV2, self.fbGV, self.fbV3 = FB_Valve(5), FB_Valve(5), FB_Valve(10), FB_Valve(5)
        self.rtStart, self.rtVent, self.rtPumpsOff, self.rtReset = R_TRIG(), R_TRIG(), R_TRIG(), R_TRIG()
        self.tofTurboRunDown = TOF()
        for n in ("Prepare", "Rough", "Spin", "HighVac", "Vent", "AtmSettle",
                  "Water", "Foreline", "Burst", "DryFb"):
            setattr(self, "ton" + n, TON())
        self.bPumpsOn = self.bTurboCmd = self.bReqDry = self.bStartReq = False
        self.tonStartReq = TON()
        self.alarm = {i: False for i in range(1, 15)}
        self.cond = {i: False for i in range(1, 15)}
        self.bAnyAlarm = self.bBuzzer = False
        self.rChamberPa = self.rForelinePa = 1e5
        self.perm = {}
        self.q = {}

    # ------------------------------------------------------------------ scan
    def scan(self, xi: dict, hmi: HMI) -> dict:
        p, dt = self.par, self.dt
        S = State
        # 1. inputs
        self.fbPG1(xi["ai_PG1"], dt); self.fbIG1(xi["ai_IG1"], dt); self.fbPG2(xi["ai_PG2"], dt)
        bGaugeFault = self.fbPG1.bFault or self.fbIG1.bFault or self.fbPG2.bFault
        if self.fbPG1.rPressurePa > 1.0 or self.fbIG1.bFault:
            self.rChamberPa = self.fbPG1.rPressurePa
        else:
            self.rChamberPa = self.fbIG1.rPressurePa
        self.rForelinePa = self.fbPG2.rPressurePa
        Pc, Pf = self.rChamberPa, self.rForelinePa
        self.rtStart(hmi.Start); self.rtVent(hmi.Vent)
        self.rtPumpsOff(hmi.PumpsOff); self.rtReset(hmi.Reset)
        V1, V2, GV, V3 = self.fbV1, self.fbV2, self.fbGV, self.fbV3

        # 2. permissives
        ok, cda = xi["SafetyOK"], xi["CdaOK"]
        bPermDry = ok and not xi["DryPumpFault"]
        bPermV1 = ok and cda and GV.bIsClosed and V3.bIsClosed and xi["DryPumpRun"]
        bPermV2 = ok and cda and xi["DryPumpRun"]
        bPermV3 = ok and cda and GV.bIsClosed and V1.bIsClosed
        bPermTurbo = (ok and xi["WaterFlowOK"] and xi["DryPumpRun"] and V2.bIsOpen
                      and not self.fbPG2.bFault
                      and (Pf < p.TurboStartPa or (self.bTurboCmd and Pf < p.ForelineTripPa)))
        bPermGV = (ok and cda and xi["TurboAtSpeed"] and not xi["TurboFault"]
                   and xi["WaterFlowOK"] and V1.bIsClosed and V3.bIsClosed
                   and not bGaugeFault and Pc < p.GvMaxDpPa and Pf < p.ForelineTripPa)
        bStartPermit = (ok and cda and xi["WaterFlowOK"] and xi["DoorClosed"]
                        and xi["DoorLocked"] and not self.bAnyAlarm and not hmi.Maintenance)
        self.perm = dict(V1=bPermV1, V2=bPermV2, GV=bPermGV, V3=bPermV3,
                         Turbo=bPermTurbo, Dry=bPermDry, Start=bStartPermit)

        # 3. alarms
        hv = self.eState in (S.HIGH_VAC, S.READY)
        self.tonWater(not xi["WaterFlowOK"] and (self.bTurboCmd or xi["TurboAtSpeed"]), 2.0, dt)
        self.tonForeline(hv and Pf > p.ForelineTripPa, 1.0, dt)
        self.tonBurst(hv and Pc > p.HvBurstPa, 0.5, dt)
        self.tonDryFb(self.bReqDry and not xi["DryPumpRun"], p.tPrepare, dt)
        c = self.cond
        c[1] = not ok
        c[2] = not xi["DoorClosed"] and self.eState != S.IDLE
        c[3] = not cda and self.eState != S.IDLE
        c[4] = self.tonWater.Q
        c[5] = xi["DryPumpFault"] or self.tonDryFb.Q
        c[6] = xi["TurboFault"]
        c[7] = (V1.bFault or V2.bFault or GV.bFault or V3.bFault) and not self.rtReset.Q
        c[8] = self.tonRough.Q
        c[9] = self.tonForeline.Q
        c[10] = self.tonBurst.Q
        c[11] = bGaugeFault
        c[12] = self.tonSpin.Q
        c[13] = self.tonVent.Q
        c[14] = self.tonHighVac.Q
        bNew = False
        for i in range(1, 15):
            if c[i] and not self.alarm[i]:
                bNew = True
            self.alarm[i] = c[i] if self.rtReset.Q else (self.alarm[i] or c[i])
        self.bAnyAlarm = any(self.alarm.values())
        if bNew:
            self.bBuzzer = True
        elif self.rtReset.Q:
            self.bBuzzer = False
        if self.bAnyAlarm and self.eState != S.SAFE_STOP:
            self.eState = S.SAFE_STOP

        # 4. sequence
        bReqV1 = bReqGV = bReqV3 = False
        st = self.eState
        self.tonPrepare(st == S.PREPARE, p.tPrepare, dt)
        self.tonRough(st == S.ROUGHING and Pc > p.CrossoverPa, p.tRough, dt)
        self.tonSpin(self.bTurboCmd and not xi["TurboAtSpeed"], p.tTurboSpin, dt)
        self.tonHighVac(st == S.HIGH_VAC, p.tHighVac, dt)
        self.tonVent(st == S.VENTING, p.tVent, dt)
        self.tonAtmSettle(st == S.VENTING and xi["AtmSwitch"], 3.0, dt)

        if not hmi.Maintenance:
            if st == S.IDLE:
                if self.rtPumpsOff.Q:
                    self.bPumpsOn = False
                if self.rtStart.Q and xi["DoorClosed"]:
                    self.bStartReq = True
                self.tonStartReq(self.bStartReq, 5.0, dt)
                if self.bStartReq and bStartPermit:
                    self.bPumpsOn, self.bStartReq = True, False
                    self.eState = S.PREPARE
                elif self.tonStartReq.Q or not xi["DoorClosed"]:
                    self.bStartReq = False
                elif self.rtVent.Q and not xi["AtmSwitch"]:
                    self.eState = S.VENTING
            elif st == S.PREPARE:
                if xi["DryPumpRun"]:
                    self.eState = S.ROUGHING
            elif st == S.ROUGHING:
                bReqV1 = True
                if Pc <= p.CrossoverPa and xi["TurboAtSpeed"]:
                    self.eState = S.CROSSOVER
            elif st == S.CROSSOVER:
                bReqV1 = False
                bReqGV = V1.bIsClosed
                if GV.bIsOpen:
                    self.eState = S.HIGH_VAC
            elif st == S.HIGH_VAC:
                bReqGV = True
                if Pc <= p.BasePa:
                    self.eState = S.READY
                if self.rtVent.Q:
                    self.eState = S.VENTING
            elif st == S.READY:
                bReqGV = True
                if self.rtVent.Q:
                    self.eState = S.VENTING
            elif st == S.VENTING:
                bReqV3 = GV.bIsClosed and V1.bIsClosed and not self.tonAtmSettle.Q
                if self.tonAtmSettle.Q and V3.bIsClosed:
                    self.eState = S.IDLE
            elif st == S.SAFE_STOP:
                self.bPumpsOn = False
                if not self.bAnyAlarm:
                    self.eState = S.IDLE
            self.bTurboCmd = self.bPumpsOn and self.eState not in (S.PREPARE, S.SAFE_STOP)
            self.bReqDry = self.bPumpsOn or self.tofTurboRunDown.Q
        else:
            if self.eState not in (S.IDLE, S.SAFE_STOP):
                self.eState = S.IDLE
            self.bPumpsOn = False
            self.bReqDry = hmi.ManDryPump or self.tofTurboRunDown.Q
            self.bTurboCmd = hmi.ManTurbo and self.eState != S.SAFE_STOP
            bReqV1, bReqGV, bReqV3 = hmi.ManV1, hmi.ManGV, hmi.ManV3
            if self.eState == S.SAFE_STOP and not self.bAnyAlarm:
                self.eState = S.IDLE

        self.tofTurboRunDown(self.bTurboCmd, p.tDryRunOn, dt)
        bReqV2 = xi["DryPumpRun"] and (self.bTurboCmd or self.tofTurboRunDown.Q or hmi.ManV2)

        # 5. devices
        r = self.rtReset.Q
        V1(bReqV1, bPermV1, xi["V1_Open"], xi["V1_Closed"], r, dt)
        V2(bReqV2, bPermV2, xi["V2_Open"], xi["V2_Closed"], r, dt)
        GV(bReqGV, bPermGV, xi["GV_Open"], xi["GV_Closed"], r, dt)
        V3(bReqV3, bPermV3, xi["V3_Open"], xi["V3_Closed"], r, dt)
        es = self.eState
        self.q = dict(
            V1_Sol=V1.bSolenoid, V2_Sol=V2.bSolenoid, GV_Sol=GV.bSolenoid, V3_Sol=V3.bSolenoid,
            TurboStart=self.bTurboCmd and bPermTurbo,
            DryPumpStart=self.bReqDry and bPermDry,
            DoorLock=(not (es == S.IDLE and xi["AtmSwitch"])) or self.bStartReq,
            ProcessPermit=es == S.READY and not self.bAnyAlarm,
            LampRed=self.bAnyAlarm, LampGreen=es == S.READY,
            LampAmber=(not self.bAnyAlarm) and es not in (S.IDLE, S.READY),
            Buzzer=self.bBuzzer,
        )
        return self.q

    def active_alarms(self):
        return [i for i, a in self.alarm.items() if a]
