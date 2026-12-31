# PIO-plus Optimized | Jane Street Protocol Emulator ASIC Competition

[Live website](https://noiceofnanda.github.io/PIO/) · [Overview](../README.md) · [Hosted results](https://github.com/noiceofnanda/PIO/actions/runs/52938427550) · [Design files](../eco10/) · [Original single-engine write-up](submission-original.md)

## Can one protocol keep time while another is busy?

A UART must hold each bit for a fixed interval. An SPI transaction may already be in progress when the UART byte becomes ready. Sharing one instruction stream would require a combined schedule for both protocols. We gave each program its own execution engine instead.

In the routed simulation, engine 0 transmits SPI word **0x8F00**. Engine 1 sends **0xA5** as an 8N1 UART frame. The host starts them with separate SPI commands. Measure time from the falling edge of chip select. UART starts at **49.298 µs** and ends at **113.295 µs**, before chip select rises at **166.660 µs**. The SPI fixture holds MISO high and checks for **0xFFFF** on receive.

![UART frame entirely inside the SPI transaction](../eco10/waves/concurrent.svg)

[Pin trace](../eco10/waves/icarus.vcd) · [Testbench](../rtl/tb_tt.v) · [Register settings and assembly](eco10.md#example-programs)

## Programming the same chip for different wire timings

Each engine has 64 writable 16-bit instructions, a divider, scratch and shift registers, four TX words, eight RX words and a programmable reflected CRC unit. The engines share the system clock, host SPI and physical pins. The host selects a register bank through address `0x0B`. Switching banks leaves both instruction streams running.

| Program | Pins in this fixture | Divider | Timing mechanism |
|---|---|---:|---|
| [SPI mode 0](../model/asm/spi_read.asm) | UO0–2 and UI0 | 100 | Side-set places clock edges alongside shift instructions |
| [UART TX](../model/asm/uart_tx.asm) | UO3 | 32 | Delay fields and a counted loop set the bit period |

The UART loop makes the timing calculation visible.

~~~asm
bits:   out pins, 1 [10]
        jmp x--, bits
~~~

The output instruction takes one tick plus ten ticks of delay. The branch takes one more. At 60 MHz with divider 32, each bit lasts 12 × 32 / 60 MHz = **6.4 µs**. Ten bits take **64 µs**, matching the trace to clock rounding. Changing the divider changes the rate without editing the loop.

To add a protocol, start with an [assembly example](../model/asm/), budget ticks between edges and encode the program with [assemble](../model/isa.py). Stop the selected lane, load its image and shadow settings, then issue APPLY. Check ACCESS_ERROR before RUN. A rejected configuration-only edit can leave the previous settings runnable. The [ISA](isa.md), [host map](host.md) and [dual-engine guide](dual.md) cover the programming sequence.

## What happens under contention?

Three design choices extend the PIO-style instruction model.

* **Pin ownership.** A conflicting APPLY is rejected before the active mapping changes. STOP, a fault or a lane reset retains the claims. Release them with a successful APPLY or a chip reset. Shared open-drain permits multiple low drivers. Software still coordinates bus access.
* **Sampling under backpressure.** If an IN would automatically push into a full RX FIFO, it stalls before sampling. The eventual sample belongs to the retry cycle. An external sender can keep advancing, so receive programs still need a service budget.
* **Independent failure handling.** Each lane has a watchdog. In the [stress test](../eco10/icarus/stress.log), an illegal instruction faults lane 1 while lane 0 continues FIFO service and returns `0xCAFE`.

The management link limits sustained streaming. At the tested 1 MHz, a 24-bit transaction takes at least 24 µs to move up to 16 payload bits. Both lanes share that budget. Locally timed edges can be much faster than host replenishment. The programmable [CRC step](timing-crc.md) lets a program update a running checksum on chip. The two USB low-speed examples are fixed TX-only packets with host-supplied CRC.

## Adding JTAG after routing

We reused the SPI pins for a [22-instruction JTAG program](../model/asm/jtag_dr.asm) without changing the RTL or routed layout. The loop shifts 15 bits with TMS low. On the final shift, side-set raises TMS so the same rising edge transfers bit 16 and leaves Shift-DR.

The hosted [gate log](https://github.com/noiceofnanda/PIO/actions/runs/52938427550/job/163899303436) records 27 rising TCK edges, 16 shifts and a return to idle. The simulated target received `0x96B3` and the host read `0xA53D`. This [demonstration](../README.md#jtag-data-register-scan) covers a custom data register selected at reset. Instruction scans, device discovery and multi-device chains remain untested.

## What the evidence establishes

[Hosted run 52938427550](https://github.com/noiceofnanda/PIO/actions/runs/52938427550) passed all three jobs on [commit aa54c27](https://github.com/noiceofnanda/PIO/commit/aa54c27cb8cf9430af54ac99b2c10b1cad170dcd).

| Check | Result and scope |
|---|---|
| [Custom GDS packaging](https://github.com/noiceofnanda/PIO/actions/runs/52938427550/job/163898299125) | Checked SHA-256 digests and compared the packaged GDS, LEF and Verilog byte for byte with the routed files. |
| [Tiny Tapeout precheck](https://github.com/noiceofnanda/PIO/actions/runs/52938427550/job/163899303417) | Passed on the packaged layout. The separate [local report](../eco10/precheck/results.md) lists the KLayout DRC and integration checks. |
| [Functional gate regression](https://github.com/noiceofnanda/PIO/actions/runs/52938427550/job/163899303436) | Icarus 13 passed 16/16 cases, including JTAG, from clean logs. All 19 expected PASS messages appeared. The dual case reports three checks and stress reports two. |

The custom packaging action supplied the PDK name without the version needed by the stock gate installer. Our [workflow](../.github/workflows/local-gds.yaml) compares the downloaded netlist with the repository copy, checks the archived IHP cell model hashes and simulates the matching copy. No SDF delays are loaded. See the [protocol coverage table](../README.md#what-we-tested) and [replay instructions](eco10.md#icarus-four-state-regression).

Separate checks target different failure modes. The [Python model](../model/) supplies protocol expectations. [Seeded RTL comparison](../rtl/lockstep.py) checks 12,000 single-lane cycles. The [ownership proof](../formal/README.md) abstracts the host, uses 32 words per lane and disables CRC. Removing a peer check breaks the proof as expected. Its scope is reduced RTL.

## Physical trade-offs and reproducibility

The original single engine used 0.274 mm² of standard cells. Two engines use 0.585 mm² within the same 8×4 IHP CMOS5L allocation. Utilization rose from 22.64% to 48.4%. The extra area buys a second writable program and independent scheduling. Pin count and management bandwidth stay fixed.

The submitted layout candidate is the locally hardened and repaired optimized checkpoint. Packaging preserves that checkpoint. A fresh RTL build can produce a different layout. [Extracted timing reports](../README.md#implementation-evidence) show positive slack at three corners at 60 MHz. Slow setup is +2.73 ns and fast hold is +0.04 ns. A layout change warrants fresh extraction and timing checks. [Reproduction notes](eco10.md) document source recovery and local LVS checks. These results cover simulation and physical verification before fabrication.

## AI assistance

AI assisted with RTL revisions, CRC and timing optimization, test generation, physical-design scripts, log analysis, source recovery, workflow debugging and documentation. The linked programs, checksums, traces, proof harness and job logs let reviewers inspect the evidence behind the claims.
