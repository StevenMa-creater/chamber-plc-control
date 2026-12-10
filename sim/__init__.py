"""Software-in-the-loop (SIL) twin of the PLC program in ../plc.

controller.py mirrors plc/MAIN.st block by block (same variable names, same
scan order) so the control logic can be regression-tested in CI without a
PLC runtime. plant.py is a lumped-parameter model of the vacuum chamber.
"""
