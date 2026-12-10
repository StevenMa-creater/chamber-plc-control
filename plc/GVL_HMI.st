(* HMI / host interface and tunable parameters *)
VAR_GLOBAL
    (* commands (rising edge evaluated in MAIN) *)
    hmi_Start          : BOOL;     (* pump down                         *)
    hmi_Vent           : BOOL;     (* vent to atmosphere                *)
    hmi_PumpsOff       : BOOL;     (* stop turbo + dry pump (standby)   *)
    hmi_Reset          : BOOL;     (* alarm reset (cause must be gone)  *)
    hmi_Mode           : E_Mode := E_Mode.AUTO;
    (* maintenance-mode single-device requests — interlocks still apply *)
    hmi_ManDryPump, hmi_ManTurbo                     : BOOL;
    hmi_ManV1, hmi_ManV2, hmi_ManGV, hmi_ManV3       : BOOL;

    (* status *)
    hmi_State          : E_SeqState;
    hmi_ChamberPa      : REAL;
    hmi_ForelinePa     : REAL;
    hmi_Alarm          : ARRAY[1..14] OF BOOL;   (* latched alarm list, see docs *)
    hmi_AnyAlarm       : BOOL;

    (* parameters (recipe / engineering level) *)
    par_CrossoverPa    : REAL := 10.0;     (* rough -> turbo switch-over        *)
    par_GvMaxDpPa      : REAL := 20.0;     (* max chamber p to open gate valve  *)
    par_TurboStartPa   : REAL := 100.0;    (* foreline p to allow turbo start   *)
    par_ForelineTripPa : REAL := 500.0;    (* foreline p trip while turbo runs  *)
    par_BasePa         : REAL := 5.0E-4;   (* base pressure -> READY            *)
    par_HvBurstPa      : REAL := 1.0;      (* pressure burst in high vacuum     *)
    par_tPrepare       : TIME := T#30S;
    par_tRough         : TIME := T#600S;   (* exceed -> leak suspected          *)
    par_tTurboSpin     : TIME := T#600S;
    par_tHighVac       : TIME := T#1800S;
    par_tVent          : TIME := T#300S;
    par_tDryRunOn      : TIME := T#600S;   (* dry pump keeps backing turbo run-down *)
END_VAR
