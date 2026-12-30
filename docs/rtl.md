# PIO-plus RTL

The Tiny Tapeout top is `tt_um_pio_plus_v15` in `src/pio_plus_top.v`. By default this RTL has two lanes. Each contains one
16-bit engine, 64 writable instruction words, a four-word TX FIFO, an
eight-word RX FIFO, and the programmable CRC unit. `ADDR_WIDTH=5` selects
32 words. The archived `wire500-cap370` layout has a two-word RX FIFO.
Pass `--rx-depth 8` to `rtl/run_rtl.py` when testing a new netlist.
`ENABLE_CRC=0` removes CRC state and logic and makes CRC instructions and
MOV accesses to the CRC registers illegal.

## ASIC implementation

- All sequential logic uses the system clock. A divider enables execution,
  and two-stage synchronizers sample management SPI and protocol inputs.
- FIFO reset clears pointers and occupancy. A power-on scrub initializes one
  program word per cycle without a reset on each program bit. Wait at least
  64 system clocks after reset before asserting management CS.
- APPLY validates shadow configuration and registers the pin masks and
  claim violations. Instruction retirement gates register and FIFO updates.
  Pad output enable is masked by the active claim.
- Management SPI uses mode 0 and a 24-clock frame. Hold CS low through
  sampling of the final rising edge. The baseline targets 1 MHz with a
  60 MHz system clock.
- The register interface uses idle PC to qualify watchdogs. The optional
  build parameter `WATCH_OPEN_DRAIN=1` also qualifies stalls when any
  claimed open-drain pin is held low.
- Hardware samples the external pad inputs. Electrical contention and
  actual pad delay require board or physical-timing verification.

## Verification

From the project root, run `python rtl/run_rtl.py` with Icarus Verilog on
PATH. This runs the next-PC sweep and loads firmware over the wrapper's SPI
pins. It compares SPI and I2C output values, output enables, and RX words
against Python fixtures, including I2C address NACK. It also checks CRC-16/USB,
cancelled reads and writes, dirty-image rejection, and fault/reset behavior.
The regression exercises both program depths with CRC enabled and disabled.
The extended I2C program runs on the 64-word builds.

Run `python model/verify.py` for the Python reference suite.

| Program words | CRC | Generic Yosys cells |
| --- | --- | ---: |
| 32 | Off | 7,464 |
| 32 | On | 8,698 |
| 64 | Off | 9,090 |
| 64 | On | 10,334 |

These counts use `synth -flatten -noabc` and `check -assert`. Moving
count selection out of the CRC recurrence reduced the 64-word CRC-enabled
build's longest generic logic path from 79 to 65 levels and added 232
generic cells. These results do not measure physical area or delay.

The pin regression passed on a generic synthesized 64-word CRC-enabled
netlist using eight system clocks per management SPI half-period to speed
up simulation. The RTL and IHP workflow use 30 clocks per half-period.

The SPI regression includes a divider-1 RUN startup check. It compares 400
consecutive pin samples against the Python reference, starting at management
SPI RUN commit. The divider-1 firmware increases the low-phase delay so the
target's returned MISO can propagate through the input synchronizer. This is
a directed test, separate from the reported random-program mismatches.

The Tiny Tapeout workflow targets 8x4 IHP CMOS5L tiles at a 16.666 ns period.
The verified candidate in `layout/` passes full local Tiny Tapeout
precheck, LVS, extracted timing, and functional gate simulation with IHP cell
models. Functional simulation does not annotate routed delays. The manual
`Package verified local GDS` workflow packages the saved files and runs
precheck. See [Physical results](physical.md) for measured results
and the distinction between the local artifact and a standard source build.

For a delay-annotated functional run, use Icarus Verilog 13 and the SDF from
the same routed checkpoint as the netlist. Run once per extracted corner,
setting `SDF` to that corner's file and `CELL_MODELS` to the IHP standard-cell
Verilog directory:

```sh
python rtl/run_rtl.py --rx-depth 8 --netlist layout/pio_plus_netlist.v \
  --sdf "$SDF" "$CELL_MODELS/sg13cmos5l_stdcell.v" "$CELL_MODELS/sg13cmos5l_udp.v"
```

The runner enables specify paths and interconnect delays. The archived two-entry layout's fast and slow
routed SDF trials completed the UART, SPI, I2C, USB TX and management functional
regression. Each run reported two missing typical values in SDF header fields
(voltage and temperature), 17,785 unsupported conditional arcs and 1,880
unsupported timing-check blocks. These are partial annotation results.
Extracted STA remains the setup and hold evidence.



