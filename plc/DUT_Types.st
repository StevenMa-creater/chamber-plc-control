(* =====================================================================
   Data types — chamber-plc-control
   IEC 61131-3 Structured Text (CODESYS / TwinCAT 3 / Siemens SCL-style)
   ===================================================================== *)
TYPE E_SeqState :
(
    IDLE        := 0,    (* chamber at atmosphere, all valves closed      *)
    PREPARE     := 10,   (* start dry pump, wait for run feedback         *)
    ROUGHING    := 20,   (* rough valve open, turbo backed & spinning up  *)
    CROSSOVER   := 30,   (* close rough valve -> open gate valve          *)
    HIGH_VAC    := 40,   (* turbo pumping chamber, wait for base pressure *)
    READY       := 50,   (* base pressure reached, process permitted      *)
    VENTING     := 60,   (* gate closed, N2 vent to atmosphere            *)
    SAFE_STOP   := 90    (* fault reaction: isolate turbo, hold, latch    *)
) INT;
END_TYPE

TYPE E_Mode :
(
    AUTO        := 0,
    MAINTENANCE := 1     (* single-device commands; interlocks STILL active *)
) INT;
END_TYPE
