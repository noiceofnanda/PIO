# PIO-plus Optimized

[Live website](https://noiceofnanda.github.io/PIO/) · [Competition write-up](docs/submission.md) · [Hosted verification passed](https://github.com/noiceofnanda/PIO/actions/runs/52938427550) · [Assembler](model/isa.py) · [Example programs](model/asm/)

PIO-plus Optimized is a dual-engine programmable I/O processor for Tiny Tapeout. Each engine has its own program memory, clock divider, FIFOs and CRC unit. A host loads assembly programs over SPI to add serial protocols within the chip's timing, memory and pin limits.

**Two protocols on one clock.** Engine 0 clocks out SPI word **0x8F00** while engine 1 transmits **0xA5** as an 8N1 UART frame. The UART frame starts and finishes while SPI chip select is low. The host sends two sequential RUN commands. The engines handle the wire timing.

![Concurrent SPI and UART TX](eco10/waves/concurrent.svg)

[Waveform source](eco10/waves/concurrent.vcd) · [Testbench](rtl/tb_tt.v) · [Assembly and reproduction](docs/eco10.md) · [Precheck results](eco10/precheck/results.md)

## How it works

~~~mermaid
flowchart TD
    H[Host SPI] --> R[Engine select 0x0B]
    R --> E0[Engine 0 · SPI in demo]
    R --> E1[Engine 1 · UART TX in demo]
    E0 --> P[Pin claims and output enables]
    E1 --> P
    P --> O[7 outputs and 8 bidirectional pins]
    I[5 inputs and 8 bidirectional inputs] --> E0
    I --> E1
~~~

Each engine has 64 writable 16-bit instructions, four TX words, eight RX words and a 16-bit datapath. On a 60 MHz system clock, dividers 100 and 32 let the two demo programs advance at different rates. UI0 supplies fixed-high MISO. UO0, UO1 and UO2 carry CS, SCLK and MOSI. UO3 carries UART TX. UI5–7 and UO7 serve management SPI.

The design draws on RP2040 PIO concepts. PIO-plus adds a programmable reflected CRC step, per-engine watchdogs and hardware checks on pin claims. An IN that would autopush into a full RX FIFO stalls before sampling. A conflicting APPLY leaves the live configuration intact. Both lanes can share compatible open-drain outputs. A stopped engine retains its claims, and external electrical contention is outside the detector's scope.

[ISA](docs/isa.md) · [Host interface](docs/host.md) · [Two-engine configuration](docs/dual.md) · [CRC design](docs/timing-crc.md)

## What we tested

| Demonstration | Original evidence | Optimized evidence |
|---|---|---|
| [JTAG 16-bit data-register scan](#jtag-data-register-scan) | No replay | Dual RTL + hosted routed gates |
| SPI mode 0 and UART TX | RTL + archived gates | Dual RTL + routed gates |
| UART RX and overrun recovery | RTL + archived gates | Dual RTL + routed gates |
| I²C read, write and NACK fixtures | RTL + archived gates | Dual RTL + routed gates |
| PS/2 RX and parity/stop rejection | RTL + archived gates | Dual RTL + routed gates |
| USB low-speed TX, two fixed raw packets with host CRC | RTL + archived gates | Dual RTL + routed gates |
| CRC-16/USB check word | RTL + archived gates | Dual RTL + routed gates |
| WS2812 | Model only | No dual-engine replay |
| Concurrent SPI + UART TX | Single engine | Dual RTL + routed gates |
| Interleaved two-engine FIFO traffic and fault isolation | Single engine | Dual RTL + routed gates |

**Hosted verification passed 16/16 on December 31, 2026.** [Run 52938427550](https://github.com/noiceofnanda/PIO/actions/runs/52938427550) packaged the existing optimized layout, passed Tiny Tapeout precheck and ran all 16 functional gate cases from scratch, including JTAG, with 19 expected PASS messages. [Review the gate log](https://github.com/noiceofnanda/PIO/actions/runs/52938427550/job/163899303436) or check the archived logs locally with `python3 scripts/check_icarus.py`.

The separate [local summary](eco10/icarus/summary.txt) combines the original 15 cases with the [local JTAG replay](eco10/icarus/jtag.log). Icarus 13 used the complete routed netlist and original IHP models at a nominal 60 MHz with no SDF annotation. See the [replay instructions](docs/eco10.md#icarus-four-state-regression) and [concurrent pin trace](eco10/waves/icarus.vcd). Timing evidence comes from separate extracted STA reports.

The [pin ownership proof](formal/README.md) passed reset, induction and mutation checks for dual RTL with 32 words per lane and CRC disabled. It abstracts management SPI and does not prove the routed netlist.

The archived Verilator results use the [Verilator functional replay](docs/eco10.md#routed-functional-simulation) with binary cell models. Single-protocol fixtures exercise lane 0 with both engines instantiated. The [original gate log](layout/routed-gates.log) predates this reconstruction.

In the routed trace, SPI CS stays low for **166.660 µs**. Relative to assertion, UART TX starts at **49.298 µs** and finishes at **113.295 µs**. The host clocks each register transaction separately.

The Python model checks instruction and protocol behavior. The seeded RTL comparison checks 12,000 single-lane cycles. The CRC test covers 65,536 input combinations. The next-PC sweep covers 122,880 cases. The dual test exercises conflicting claims, shared open-drain release and a STOP coincident with a pin fault. The separate stress test interleaves writes and reads on both FIFOs, injects an illegal instruction on lane 1, and checks that lane 0 still returns 0xCAFE.

## JTAG data-register scan

The [22-instruction program](model/asm/jtag_dr.asm) turns engine 0 into a JTAG controller by reusing the SPI demo's pins. UO0 becomes TMS, UO1 becomes TCK, UO2 drives TDI and UI0 samples TDO. The host loads the program over management SPI with divider 8, then supplies one TX word. No RTL or layout changes are needed.

The low two side-set bits drive TMS and TCK together. Five rising clocks with TMS high reset the target. The program enters Run-Test/Idle, selects the data-register path and clocks through Capture-DR into Shift-DR. It shifts the first 15 bits in a loop. The final bit needs a separate instruction pair so TMS is high **on the sixteenth rising edge**. This shifts the last bit and enters Exit1-DR on the same edge.

~~~asm
        out pins, 1      side 1
        in pins, 1       side 3
~~~

The [testbench target](rtl/tb_tt.v) drives TDO after falling TCK edges and samples TDI on rising edges, least significant bit first. It captures **0xA53D**, receives **0x96B3** at Update-DR and returns to idle. The host reads **0xA53D** and checks that the RX FIFO is then empty. Both runs checked 27 rising TCK edges and 16 shifts.

| Reproduce from the repository root with Python 3 and Icarus 13 | Evidence |
|---|---|
| `bash scripts/jtag.sh rtl` | [Dual-engine RTL](eco10/logs/jtag-rtl.log) |
| `bash scripts/jtag.sh gates` | [Routed netlist and IHP model checksums](eco10/logs/jtag-gates.log) |

This simulated target selects a custom 16-bit register on reset. The example covers that DR path only. It does not exercise an instruction scan, IDCODE discovery, a multi-device chain or physical hardware. The hosted regression repeats the same scan and requires the exact edge count, both data words and the final idle state. The gate simulation uses functional models without SDF.

## Implementation evidence

| Metric | Original fallback | Optimized |
|---|---:|---:|
| Engines | 1 | 2 |
| Instruction words | 64 | 128 |
| Standard-cell area | 0.274 mm² | 0.585 mm² |
| Utilization | 22.64% | 48.4% |
| Allocation | 8×4 | 8×4 |
| Target clock | 60 MHz | 60 MHz |

| Optimized extracted STA | Setup slack | Hold slack |
|---|---:|---:|
| [Slow](eco10/logs/sta-slow.log) | +2.73 ns | +0.47 ns |
| [Typical](eco10/logs/sta-typ.log) | +7.31 ns | +0.20 ns |
| [Fast](eco10/logs/sta-fast.log) | +8.25 ns | +0.04 ns |

KLayout DRC (Tiny Tapeout precheck) passed locally, with zero reported markers. All ten local checks passed. The routed functional tests use zero-delay models. Timing comes from the archived extracted STA. These are pre-silicon results. The smallest reported hold margin is 40 ps at the fast corner.

## Which files to review

Use [optimized physical files](eco10/) for the optimized GDS, LEF, netlist and checksums. The historical [layout/](layout/) directory and [previous README](README-legacy.md) describe the original single-engine design. The [packaging workflow](.github/workflows/local-gds.yaml) checks the existing routed files. The separate experimental hardening workflow produces a new layout.

AI assistance was used to develop and revise RTL, explore CRC and timing optimizations, prepare verification and physical-design scripts, analyze failures, reconstruct this source snapshot and write documentation. [Reproduction notes](docs/eco10.md) describe what was exercised and the limits of that evidence.
