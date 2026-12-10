(* =====================================================================
   MAIN — semiconductor process-chamber vacuum control
   Structure (each scan):
     1. read & scale inputs          4. sequence (state machine)
     2. interlock permissives        5. device FBs (valves) -> outputs
     3. alarm detection & latching   6. signal tower / HMI status
   Interlocks are evaluated independently of the sequence and are active
   in AUTO and MAINTENANCE mode alike (defence in depth). Hard-wired EMO
   chain (safety relay) removes solenoid & pump power in hardware; the PLC
   only monitors it (xi_SafetyOK) — see docs/03_安全联锁矩阵.md.
   ===================================================================== *)
PROGRAM MAIN
VAR
    eState          : E_SeqState := E_SeqState.IDLE;
    fbPG1, fbIG1, fbPG2 : FB_Gauge;
    fbV1, fbV2, fbGV, fbV3 : FB_Valve;
    rtStart, rtVent, rtPumpsOff, rtReset : R_TRIG;

    rChamberPa, rForelinePa : REAL;
    bGaugeFault     : BOOL;

    (* permissives *)
    bPermV1, bPermV2, bPermGV, bPermV3, bPermTurbo, bPermDry, bStartPermit : BOOL;

    (* device requests *)
    bReqV1, bReqV2, bReqGV, bReqV3, bReqTurbo, bReqDry : BOOL;
    bPumpsOn        : BOOL;                 (* latched "pumps in service"     *)
    bStartReq       : BOOL;                 (* START accepted, waiting for door lock *)
    tonStartReq     : TON;
    bTurboCmd       : BOOL;
    tofTurboRunDown : TOF;                  (* keep backing during run-down   *)

    (* timers *)
    tonPrepare, tonRough, tonSpin, tonHighVac, tonVent, tonAtmSettle : TON;
    tonWater, tonForeline, tonBurst, tonDryFb : TON;

    aCond           : ARRAY[1..14] OF BOOL;  (* instantaneous alarm causes *)
    i               : INT;
    bAnyAlarm, bNewAlarm, bBuzzer : BOOL;
END_VAR

(* ---------------- 1. inputs ---------------- *)
fbPG1(iRaw := ai_PG1_Chamber, rOffset := 11.33);   (* Pirani:   1e5 .. 5e-2 Pa *)
fbIG1(iRaw := ai_IG1_Chamber, rOffset := 9.333);   (* cold cathode: 1 .. 1e-7 Pa *)
fbPG2(iRaw := ai_PG2_Foreline, rOffset := 11.33);
bGaugeFault := fbPG1.bFault OR fbIG1.bFault OR fbPG2.bFault;

(* combined chamber reading: Pirani above 1 Pa, cold cathode below *)
IF fbPG1.rPressurePa > 1.0 OR fbIG1.bFault THEN
    rChamberPa := fbPG1.rPressurePa;
ELSE
    rChamberPa := fbIG1.rPressurePa;
END_IF
rForelinePa := fbPG2.rPressurePa;

rtStart(CLK := hmi_Start);   rtVent(CLK := hmi_Vent);
rtPumpsOff(CLK := hmi_PumpsOff); rtReset(CLK := hmi_Reset);

(* ---------------- 2. interlock permissives ---------------- *)
bPermDry   := xi_SafetyOK AND NOT xi_DryPumpFault;
bPermV1    := xi_SafetyOK AND xi_CdaOK AND fbGV.bIsClosed AND fbV3.bIsClosed AND xi_DryPumpRun;
bPermV2    := xi_SafetyOK AND xi_CdaOK AND xi_DryPumpRun;
bPermV3    := xi_SafetyOK AND xi_CdaOK AND fbGV.bIsClosed AND fbV1.bIsClosed;
bPermTurbo := xi_SafetyOK AND xi_WaterFlowOK AND xi_DryPumpRun AND fbV2.bIsOpen
              AND NOT fbPG2.bFault
              AND ( rForelinePa < par_TurboStartPa
                    OR (bTurboCmd AND rForelinePa < par_ForelineTripPa) );
bPermGV    := xi_SafetyOK AND xi_CdaOK AND xi_TurboAtSpeed AND NOT xi_TurboFault
              AND xi_WaterFlowOK AND fbV1.bIsClosed AND fbV3.bIsClosed
              AND NOT bGaugeFault
              AND rChamberPa < par_GvMaxDpPa AND rForelinePa < par_ForelineTripPa;

bStartPermit := xi_SafetyOK AND xi_CdaOK AND xi_WaterFlowOK
                AND xi_DoorClosed AND xi_DoorLocked AND NOT bAnyAlarm
                AND hmi_Mode = E_Mode.AUTO;

(* ---------------- 3. alarms ---------------- *)
tonWater   (IN := NOT xi_WaterFlowOK AND (bTurboCmd OR xi_TurboAtSpeed), PT := T#2S);
tonForeline(IN := (eState = E_SeqState.HIGH_VAC OR eState = E_SeqState.READY)
                  AND rForelinePa > par_ForelineTripPa, PT := T#1S);
tonBurst   (IN := (eState = E_SeqState.HIGH_VAC OR eState = E_SeqState.READY)
                  AND rChamberPa > par_HvBurstPa, PT := T#500MS);
tonDryFb   (IN := bReqDry AND NOT xi_DryPumpRun, PT := par_tPrepare);

aCond[1]  := NOT xi_SafetyOK;                                   (* EMO / safety chain   *)
aCond[2]  := NOT xi_DoorClosed AND eState <> E_SeqState.IDLE;   (* door open in cycle   *)
aCond[3]  := NOT xi_CdaOK AND eState <> E_SeqState.IDLE;        (* CDA low              *)
aCond[4]  := tonWater.Q;                                        (* cooling water lost   *)
aCond[5]  := xi_DryPumpFault OR tonDryFb.Q;                     (* dry pump fault       *)
aCond[6]  := xi_TurboFault;                                     (* turbo fault          *)
aCond[7]  := (fbV1.bFault OR fbV2.bFault OR fbGV.bFault OR fbV3.bFault)  (* valve feedback; *)
             AND NOT rtReset.Q;   (* FB re-latches this scan if the cause persists *)
aCond[8]  := tonRough.Q;                                        (* rough timeout: leak? *)
aCond[9]  := tonForeline.Q;                                     (* foreline high in HV  *)
aCond[10] := tonBurst.Q;                                        (* pressure burst in HV *)
aCond[11] := bGaugeFault;                                       (* gauge / wire break   *)
aCond[12] := tonSpin.Q;                                         (* turbo spin-up timeout*)
aCond[13] := tonVent.Q;                                         (* vent timeout         *)
aCond[14] := tonHighVac.Q;                                      (* base not reached     *)

bNewAlarm := FALSE;
FOR i := 1 TO 14 DO
    IF aCond[i] AND NOT hmi_Alarm[i] THEN bNewAlarm := TRUE; END_IF
    IF rtReset.Q THEN
        hmi_Alarm[i] := aCond[i];                 (* reset only clears if cause gone *)
    ELSE
        hmi_Alarm[i] := hmi_Alarm[i] OR aCond[i]; (* latch *)
    END_IF
END_FOR
bAnyAlarm := FALSE;
FOR i := 1 TO 14 DO bAnyAlarm := bAnyAlarm OR hmi_Alarm[i]; END_FOR
IF bNewAlarm THEN bBuzzer := TRUE; ELSIF rtReset.Q THEN bBuzzer := FALSE; END_IF

IF bAnyAlarm AND eState <> E_SeqState.SAFE_STOP THEN
    eState := E_SeqState.SAFE_STOP;             (* any latched alarm -> safe state *)
END_IF

(* ---------------- 4. sequence ---------------- *)
bReqV1 := FALSE; bReqGV := FALSE; bReqV3 := FALSE;
tonPrepare(IN := eState = E_SeqState.PREPARE,  PT := par_tPrepare);
tonRough  (IN := eState = E_SeqState.ROUGHING AND rChamberPa > par_CrossoverPa, PT := par_tRough);
tonSpin   (IN := bTurboCmd AND NOT xi_TurboAtSpeed, PT := par_tTurboSpin);
tonHighVac(IN := eState = E_SeqState.HIGH_VAC, PT := par_tHighVac);
tonVent   (IN := eState = E_SeqState.VENTING,  PT := par_tVent);
tonAtmSettle(IN := eState = E_SeqState.VENTING AND xi_AtmSwitch, PT := T#3S);

IF hmi_Mode = E_Mode.AUTO THEN
    CASE eState OF
    E_SeqState.IDLE:
        IF rtPumpsOff.Q THEN bPumpsOn := FALSE; END_IF
        IF rtStart.Q AND xi_DoorClosed THEN bStartReq := TRUE; END_IF   (* lock door first *)
        tonStartReq(IN := bStartReq, PT := T#5S);
        IF bStartReq AND bStartPermit THEN
            bPumpsOn := TRUE;  bStartReq := FALSE;  eState := E_SeqState.PREPARE;
        ELSIF tonStartReq.Q OR NOT xi_DoorClosed THEN
            bStartReq := FALSE;                                        (* start refused *)
        ELSIF rtVent.Q AND NOT xi_AtmSwitch THEN
            eState := E_SeqState.VENTING;
        END_IF

    E_SeqState.PREPARE:
        IF xi_DryPumpRun THEN eState := E_SeqState.ROUGHING; END_IF

    E_SeqState.ROUGHING:
        bReqV1 := TRUE;
        IF rChamberPa <= par_CrossoverPa AND xi_TurboAtSpeed THEN
            eState := E_SeqState.CROSSOVER;
        END_IF

    E_SeqState.CROSSOVER:                    (* break-before-make *)
        bReqV1 := FALSE;
        bReqGV := fbV1.bIsClosed;
        IF fbGV.bIsOpen THEN eState := E_SeqState.HIGH_VAC; END_IF

    E_SeqState.HIGH_VAC:
        bReqGV := TRUE;
        IF rChamberPa <= par_BasePa THEN eState := E_SeqState.READY; END_IF
        IF rtVent.Q THEN eState := E_SeqState.VENTING; END_IF

    E_SeqState.READY:
        bReqGV := TRUE;
        IF rtVent.Q THEN eState := E_SeqState.VENTING; END_IF

    E_SeqState.VENTING:                      (* turbo stays at speed behind closed GV *)
        bReqV3 := fbGV.bIsClosed AND fbV1.bIsClosed AND NOT tonAtmSettle.Q;
        IF tonAtmSettle.Q AND fbV3.bIsClosed THEN eState := E_SeqState.IDLE; END_IF

    E_SeqState.SAFE_STOP:                    (* isolate turbo, stop pumping, hold *)
        bPumpsOn := FALSE;
        IF NOT bAnyAlarm THEN eState := E_SeqState.IDLE; END_IF
    END_CASE

    bTurboCmd := bPumpsOn AND eState <> E_SeqState.PREPARE AND eState <> E_SeqState.SAFE_STOP;
    bReqDry   := bPumpsOn OR tofTurboRunDown.Q;
ELSE  (* MAINTENANCE: only from IDLE; interlocks below still gate every output *)
    IF eState <> E_SeqState.IDLE AND eState <> E_SeqState.SAFE_STOP THEN
        eState := E_SeqState.IDLE;
    END_IF
    bPumpsOn  := FALSE;
    bReqDry   := hmi_ManDryPump OR tofTurboRunDown.Q;
    bTurboCmd := hmi_ManTurbo AND eState <> E_SeqState.SAFE_STOP;
    bReqV1 := hmi_ManV1;  bReqGV := hmi_ManGV;  bReqV3 := hmi_ManV3;
    IF eState = E_SeqState.SAFE_STOP AND NOT bAnyAlarm THEN eState := E_SeqState.IDLE; END_IF
END_IF

tofTurboRunDown(IN := bTurboCmd, PT := par_tDryRunOn);
bReqV2 := xi_DryPumpRun AND (bTurboCmd OR tofTurboRunDown.Q OR hmi_ManV2);

(* ---------------- 5. devices -> outputs ---------------- *)
fbV1(bCmdOpen := bReqV1, bPermit := bPermV1, bLsOpen := xi_V1_Open, bLsClosed := xi_V1_Closed, tTravel := T#5S,  bReset := rtReset.Q);
fbV2(bCmdOpen := bReqV2, bPermit := bPermV2, bLsOpen := xi_V2_Open, bLsClosed := xi_V2_Closed, tTravel := T#5S,  bReset := rtReset.Q);
fbGV(bCmdOpen := bReqGV, bPermit := bPermGV, bLsOpen := xi_GV_Open, bLsClosed := xi_GV_Closed, tTravel := T#10S, bReset := rtReset.Q);
fbV3(bCmdOpen := bReqV3, bPermit := bPermV3, bLsOpen := xi_V3_Open, bLsClosed := xi_V3_Closed, tTravel := T#5S,  bReset := rtReset.Q);

xq_V1_Sol       := fbV1.bSolenoid;
xq_V2_Sol       := fbV2.bSolenoid;
xq_GV_Sol       := fbGV.bSolenoid;
xq_V3_Sol       := fbV3.bSolenoid;
xq_TurboStart   := bTurboCmd AND bPermTurbo;
xq_DryPumpStart := bReqDry AND bPermDry;
xq_DoorLock     := NOT (eState = E_SeqState.IDLE AND xi_AtmSwitch) OR bStartReq;
xq_ProcessPermit:= eState = E_SeqState.READY AND NOT bAnyAlarm;

(* ---------------- 6. signal tower / HMI ---------------- *)
xq_LampRed   := bAnyAlarm;
xq_LampGreen := eState = E_SeqState.READY;
xq_LampAmber := NOT bAnyAlarm AND eState <> E_SeqState.IDLE AND eState <> E_SeqState.READY;
xq_Buzzer    := bBuzzer;
hmi_State    := eState;
hmi_ChamberPa:= rChamberPa;
hmi_ForelinePa := rForelinePa;
hmi_AnyAlarm := bAnyAlarm;
END_PROGRAM
