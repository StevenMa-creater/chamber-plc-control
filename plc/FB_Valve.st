(* =====================================================================
   FB_Valve — pneumatic valve with dual limit-switch feedback supervision
   - output only energised when the external permissive is TRUE
     (interlock is evaluated OUTSIDE the sequence: defence in depth)
   - position mismatch longer than tTravel -> latched fault
   - both limit switches active at once     -> latched fault (sensor fault)
   ===================================================================== *)
FUNCTION_BLOCK FB_Valve
VAR_INPUT
    bCmdOpen    : BOOL;          (* request from sequence or maintenance HMI *)
    bPermit     : BOOL;          (* interlock permissive                     *)
    bLsOpen     : BOOL;          (* limit switch: fully open                 *)
    bLsClosed   : BOOL;          (* limit switch: fully closed               *)
    tTravel     : TIME := T#5S;  (* max allowed travel time                  *)
    bReset      : BOOL;          (* operator alarm reset                     *)
END_VAR
VAR_OUTPUT
    bSolenoid   : BOOL;
    bIsOpen     : BOOL;
    bIsClosed   : BOOL;
    bFault      : BOOL;          (* latched *)
END_VAR
VAR
    tonMismatch : TON;
    tonBothLs   : TON;
END_VAR

bSolenoid := bCmdOpen AND bPermit AND NOT bFault;

bIsOpen   := bLsOpen   AND NOT bLsClosed;
bIsClosed := bLsClosed AND NOT bLsOpen;

(* commanded position not confirmed within travel time *)
tonMismatch(IN := (bSolenoid AND NOT bIsOpen) OR (NOT bSolenoid AND NOT bIsClosed),
            PT := tTravel);
tonBothLs(IN := bLsOpen AND bLsClosed, PT := T#200MS);

IF tonMismatch.Q OR tonBothLs.Q THEN
    bFault := TRUE;
ELSIF bReset AND NOT (bLsOpen AND bLsClosed) THEN
    bFault := FALSE;
END_IF

IF bFault THEN
    bSolenoid := FALSE;           (* fail-safe: spring-return to closed *)
END_IF
END_FUNCTION_BLOCK
