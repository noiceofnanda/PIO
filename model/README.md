# Python model and tests

`isa.py` contains the assembler and shared instruction encoding. `engine.py`
models execution, `host.py` models the management registers and transaction
boundaries, and `protocols.py` assembles and configures example programs.

`asm/` holds protocol examples and `golden/` holds reference traces. `test_*.py`
and `audit_*.py` cover the ISA, host and protocol behavior. Some regression
modules retain revision names so earlier ISA behavior can still be tested
alongside the current assembler and engine.

From the repository root, run `python model/verify.py` for the full regression
and `python model/usb_review/verify.py` for the independent USB transmitter
model check. The [RTL test runner](../rtl/run_rtl.py) uses this model to generate
its pin-level fixtures.
