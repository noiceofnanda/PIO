# PIO-plus

PIO-plus is a programmable 16-bit protocol engine for the Jane Street Tiny Tapeout competition. The executable specification includes banked and full-image execution, deterministic stalls and side-set, finite host FIFOs, sticky faults and UART overrun, and a register-level host model.

- [Competition write-up and bring-up](SUBMISSION.md)
- [ISA specification](ISA_V15_SPEC.md) and [integration rules](V15_INTEGRATION.md)
- [Host register map](HOST_INTERFACE.md)
- [RTL bring-up](rtl/README.md)
- [Independent USB low-speed TX review](usb_review/README.md)
- [Historical v14 README](README_V14.md), [instruction layout reference](ISA_REFERENCE.md), and [historical audit](REPORT.md)

Run the behavioral regression with Python 3:

    python run_audit.py

The suite exercises the v14 baseline and v15 host-driven SPI, I²C NACK/retry, UART overrun, WS2812, and fixed-length USB low-speed TX. Use the independent USB checker from the usb_review directory with python verify.py. For USB, preload both packet words while stopped and check TX occupancy before RUN. Request graceful STOP and wait for the engine to return to idle before submitting another packet.

The verified IHP layout passes extracted timing, local Tiny Tapeout precheck,
LVS and functional gate regression. See [physical results](rtl/PHYSICAL_RESULTS.md)
for the build provenance and test scope.
