# PS/2 receive demo

This 22-word program was added after the PIO-plus layout was signed off. It
fits one 32-word bank and uses neither the CRC unit nor bidirectional drivers.
It accepts device-to-host frames on UI0 (data) and UI1 (clock), and returns
valid bytes in the RX FIFO, readable through management SPI.

The program samples a zero start bit, eight LSB-first data bits, odd parity,
and a high stop bit on falling clock edges. It toggles a register for every
one received across the data and parity bits. A parity or stop error discards
the frame. The next valid frame can still be received. A full RX FIFO drops
the new byte and sets the usual overrun flag.

Run `python rtl/run_rtl.py --ps2-only` from the repository root with Icarus
Verilog installed. The bench loads the program via management SPI and sends
four independently generated frames at about 16.7 kHz. It expects `0x1C`,
drops the invalid parity and stop frames, then expects `0xA5`. For routed
simulation, add `--netlist` and the IHP cell model files as described in the
[RTL guide](rtl.md).

The demo passed in all four RTL configurations and in functional simulation
of the signed-off netlist. [Routed test log](../artifacts/wire500-cap370/ps2-gate-regression.log)

This demo covers digital receive behavior in simulation. It does not implement
host-to-device transmission, clock inhibition, or physical interface circuitry.
See the [PS/2 framing reference](https://digilent.com/reference/_media/pmod:pmod:pmodPS2_rm.pdf)
and the [assembly program](../model/asm/ps2_rx.asm).
