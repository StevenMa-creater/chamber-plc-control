(* =====================================================================
   FB_Gauge — log-linear vacuum gauge scaling with wire-break detection
   p[mbar] = 10 ^ (rSlope * U - rOffset)      (Pfeiffer-style output;
   take rSlope / rOffset from the selected gauge's manual)
   p[Pa]   = 100 * p[mbar]
   ===================================================================== *)
FUNCTION_BLOCK FB_Gauge
VAR_INPUT
    iRaw        : INT;              (* 0..32767 = 0..10 V (EL3064 format)    *)
    rSlope      : REAL := 1.667;
    rOffset     : REAL := 9.333;
    rUmin       : REAL := 0.5;      (* below -> sensor error / wire break    *)
    rUmax       : REAL := 10.2;     (* above -> sensor error                 *)
END_VAR
VAR_OUTPUT
    rVolt       : REAL;
    rPressurePa : REAL;
    bFault      : BOOL;
END_VAR
VAR
    tonFault    : TON;
END_VAR

rVolt := INT_TO_REAL(iRaw) * 10.0 / 32767.0;
tonFault(IN := (rVolt < rUmin) OR (rVolt > rUmax), PT := T#500MS);  (* debounce *)
bFault := tonFault.Q;

IF NOT bFault THEN
    rPressurePa := 100.0 * EXPT(10.0, rSlope * rVolt - rOffset);
ELSE
    rPressurePa := 1.0E5;           (* fault -> assume atmosphere (worst case) *)
END_IF
END_FUNCTION_BLOCK
