# PS/2 receive demo

## Replay a protocol switch

From the repository root, run:

```sh
python rtl/run_rtl.py --switch-demo --waveform ../pio-plus-switch.vcd
```

The test powers on once, loads the SPI program over management SPI, checks
the SPI transaction and received `0xA7`, and requests a graceful stop. It
then writes and applies the PS/2 program through the same management port
without asserting reset. The final success line is
`PASS SPI to PS/2 reload without reset`. Add `--netlist` and the cell model
arguments from the [RTL guide](rtl.md) to replay it on the routed netlist.

Open the optional VCD in a waveform viewer. `rst_n` stays high after the
initial reset. `ui[5]`, `ui[6]` and `ui[7]` carry management SPI
chip select, clock and MOSI. The protocol SPI outputs are `uo[0]` (CS),
`uo[1]` (SCK) and `uo[2]` (MOSI). In the second part, `ui[0]` is PS/2 data
and `ui[1]` is PS/2 clock. `uo[7]` carries management SPI readback.

These two views are cropped from the same RTL simulation. Each has its own
time origin. The interval between them includes the management SPI reload.

![SPI transaction before the program reload](switch-spi.png)

![PS/2 frames after the reload with reset held high](switch-ps2.png)

## Receiver program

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
of the signed-off netlist. [Routed test log](https://github.com/noiceofnanda/PIO/blob/43742e49aab3e62d85e146d6682f194c0f13c365/artifacts/wire500-cap370/ps2-gate-regression.log)

This demo covers digital receive behavior in simulation. It does not implement
host-to-device transmission, clock inhibition, or physical interface circuitry.
See the [PS/2 framing reference](https://digilent.com/reference/_media/pmod:pmod:pmodPS2_rm.pdf)
and the [assembly program](../model/asm/ps2_rx.asm).
