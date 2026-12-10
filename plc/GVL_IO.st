(* =====================================================================
   Global I/O map — TwinCAT 3 (AT %I* / %Q* linked to EtherCAT terminals)
   Terminal / channel assignment: docs/02_IO分配表.md
   ===================================================================== *)
VAR_GLOBAL
    (* ---------- Digital inputs ---------- *)
    xi_SafetyOK        AT %I*    : BOOL;  (* safety relay K0 feedback: EMO chain closed *)
    xi_DoorClosed      AT %I*    : BOOL;  (* door closed switch                         *)
    xi_DoorLocked      AT %I*    : BOOL;  (* door lock solenoid feedback                *)
    xi_CdaOK           AT %I*    : BOOL;  (* compressed dry air >= 0.45 MPa (valve air)  *)
    xi_WaterFlowOK     AT %I*    : BOOL;  (* turbo cooling water flow switch            *)
    xi_DryPumpRun      AT %I*    : BOOL;  (* dry pump running feedback                  *)
    xi_DryPumpFault    AT %I*    : BOOL;  (* dry pump fault (NC contact, TRUE = fault)   *)
    xi_TurboAtSpeed    AT %I*    : BOOL;  (* turbo controller "normal operation" relay   *)
    xi_TurboFault      AT %I*    : BOOL;  (* turbo controller error relay               *)
    xi_V1_Open         AT %I*    : BOOL;  (* rough valve V1 limit switches              *)
    xi_V1_Closed       AT %I*    : BOOL;
    xi_V2_Open         AT %I*    : BOOL;  (* foreline valve V2                          *)
    xi_V2_Closed       AT %I*    : BOOL;
    xi_GV_Open         AT %I*    : BOOL;  (* gate valve GV                              *)
    xi_GV_Closed       AT %I*    : BOOL;
    xi_V3_Open         AT %I*    : BOOL;  (* N2 vent valve V3                           *)
    xi_V3_Closed       AT %I*    : BOOL;
    xi_AtmSwitch       AT %I*    : BOOL;  (* chamber atmosphere switch (>= ~95 kPa)     *)

    (* ---------- Analog inputs EL3064 (0-10 V -> 0..32767, scaled in FB_Gauge) ---------- *)
    ai_PG1_Chamber     AT %I*    : INT;   (* Pirani/capacitance gauge, chamber        *)
    ai_IG1_Chamber     AT %I*    : INT;   (* cold-cathode gauge, chamber (high vac)   *)
    ai_PG2_Foreline    AT %I*    : INT;   (* Pirani gauge, foreline                   *)

    (* ---------- Digital outputs ---------- *)
    xq_DryPumpStart    AT %Q*    : BOOL;
    xq_TurboStart      AT %Q*    : BOOL;
    xq_V1_Sol          AT %Q*    : BOOL;  (* solenoids are powered from safety-relay  *)
    xq_V2_Sol          AT %Q*    : BOOL;  (* output -> EMO de-energises them in HW    *)
    xq_GV_Sol          AT %Q*    : BOOL;
    xq_V3_Sol          AT %Q*    : BOOL;
    xq_DoorLock        AT %Q*    : BOOL;
    xq_LampGreen       AT %Q*    : BOOL;  (* signal tower                             *)
    xq_LampAmber       AT %Q*    : BOOL;
    xq_LampRed         AT %Q*    : BOOL;
    xq_Buzzer          AT %Q*    : BOOL;
    xq_ProcessPermit   AT %Q*    : BOOL;  (* to process controller / host            *)
END_VAR
