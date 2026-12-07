> Historical v14 audit. For the current model and verification entry points, see [the v15 README](../../README.md).

# PIO-plus v14 ISA audit

Scope is the Python behavioral reference and ISA freeze decisions. Run the audit from this directory with Python 3.12.1 on Windows PowerShell:

    python run_audit.py

The command reruns the original regression, prints the issues against the unmodified model, and runs the additional assertions. A zero exit code means those assertions held. It does not mean the campaigns passed. Random JMP seeds are 14, 20261218, and 20270118. Other new tests use deterministic enumeration.

| Campaign | Status | Evidence and reproduction |
|---|---|---|
| A. Area and timing | BLOCKED | Zero of eight synthesis points. No synthesizable engine, host, FIFOs, watchdog or pad fabric in the ZIP. At 60 MHz the period is 16.667 ns; 20% setup slack means at least 3.333 ns slack, equivalent to a 13.333 ns setup budget before accounting for the actual timing constraints. A 70% cap is 22.4 tile-equivalents or about 0.70 mm² nominal area; distinguish cell area and routed floorplan utilization. The estimated 10 ns external pad/mux round trip is separate from internal STA. |
| B. RTL lockstep | BLOCKED | Zero RTL ticks, no RTL DUT. Three bundled Python golden comparisons pass in python run_all.py. Model-only JMP audit exercises 30,000 ticks across three seeds, 45 reachable bank/condition/outcome bins per seed. No full opcode/field/config differential coverage. |
| C. Formal | BLOCKED | Zero RTL proofs. python audit_v14.py Uart.test_side_set_on_stall_and_delay_after_retirement shows the side-set exception to the proposed stall invariant. Watchdog idle exemption is also conditional on transaction_active and the watched-line state. |
| D. Protocols | FAIL | Bundled SPI mode 0 and single-byte I²C read are partial demonstrations. Missing SPI modes 1–3 and variable word-length conformance, I²C writes, multibyte reads, address NACK and recovery, independent I²C/SPI counterpart evidence, and complete Standard/Fast timing measurements. New UART tests pass at the model level. USB-LS and 10BASE-T are unimplemented; neither has an evidenced ISA rejection. Run python run_all.py and python audit_v14.py. |
| E. Pad/reset/timing | BLOCKED | No RTL, netlist, SDF or four-state model. The UART RX tests cover eight digital input phase offsets at clkdiv 8. Python phases cannot establish metastability, X handling or physical timing. |
| F. Fault recovery | FAIL | The bundled harnesses cover stuck SCL, FIFO stall and safe outputs on some faults. W1C reasserts, rejected switches leak pin ownership, and an open-drain reset latch can stay high. Run python audit_v14.py --findings. Full injection and recovery matrix remains open. |
| G. Host interface | BLOCKED | HOST_INTERFACE.md proposes 4 management pins, 20 protocol pins, 24 clocks per transaction, one system domain and explicit FIFO ordering. No implemented register model, collision test, or CDC signoff. |
| H. Negative/robustness | FAIL | Full raw-word sweep: 65,536 single steps at default Cfg, 16,128 exceptions, including 6,144 AssertionError, 6,144 KeyError and 3,840 ValueError. Many reserved fields retire or alias existing behavior. Running program writes and live divider changes have no finalized software contract. Run python audit_v14.py --findings. |
| I. Spec consistency | FAIL | F1, F3 and F5 expose reference/model mismatches. The side/delay round trip checks 320 config/field pairs, 271 bit-exact and 49 disabled-side aliases with identical decoded behavior. An independent operand table decoded and reassembled 27,520 canonical default-Cfg words with zero mismatches (python audit_encoding.py). It excludes reserved words and aliases. Automated Markdown extraction and full operand round trip across non-default configurations remain open. Run python audit_v14.py ModelProperties. |
| J. Completeness | FAIL | Measured/derived program inventory below. The existing opcode allocation has room for the UART demos without any new instruction. No claim of complete protocol coverage or unique wire capability. |

## Protocol evidence

| Program | Words | Engine ticks per bit | Fits in 64 | CRC | Main instructions |
|---|---:|---|---|---|---|
| SPI mode 0 register read | 7 | 6 in the transfer loop | Yes | No | PULL, OUT, IN, JMP, PUSH, side-set |
| I²C single-byte register read | 29 | Varies by bit phase and WAIT stalls | Yes | No | WAIT, SET, OUT, IN, JMP, side-set |
| UART TX 8N1 | 6 | 12; extra idle between words allowed | Yes | No | PULL, SET, OUT, JMP |
| UART RX 8N1 | 15 | 12 | Yes | No | WAIT, JMP, IN, MOV, OUT, PUSH |
| CRC-16 demo | 12 | No wire bit timing | Yes | Yes | CRC STEP, MOV, PULL, JMP, PUSH |
| USB low speed | No program | 40 clocks per bit at 60 MHz and divider 1 | Unmeasured | CRC-5 and CRC-16 needed for complete packets | NRZI, stuffing and EOP remain to schedule and test |
| 10BASE-T TX | No program | 6 clocks per bit, 3 per half-bit at 60 MHz and divider 1 | Unmeasured | Frame FCS needs CRC-32 or precomputed data | Manchester scheduling and the physical interface remain open |

UART RX checked 6,144 single-frame vectors (256 byte values × eight input phases × three integer bit periods), 128 nominal back-to-back frames, and 24 glitch/framing/break scenarios with recovery. The nominal system-clock period per wire bit was 96 clocks; 92 and 100 tested about +4.35% and −4.00% baud offset. At 60 MHz the nominal baud is 625 kb/s. The tested short start glitch lasts 32 clocks. Break produces one framing-error word then waits for the line to recover. TX compared every clock of all 256 complete frames. FIFO saturation, low baud configurations and broader start-glitch envelopes are outside the UART result.

The bundled SPI clock-to-output sweep reports clkdiv 1 misses even zero delay, and dividers 2/3/4 accept 2/5/8 system cycles. That matches 3*clkdiv-4 over the three successful divider points. No physical timing was measured. For I²C Standard/Fast limits use [NXP UM10204](https://community.nxp.com/pwmxy87654/attachments/pwmxy87654/other/25158/1/UM10204%20Rev.7.pdf) and separately model pull-up rise time.

## ISA trade-offs

- UART RX uses MOV/OUT/OUT to realign the right-shifted received byte before PUSH. Measure the gain of any assist against the area and opcode budget. A firmware-visible byte can also be returned in a documented lane.
- CRC STEP provides programmable reflected CRC inside the instruction stream. RP2040 PIO has side-set and its platform has a DMA sniffer. That comparison establishes a placement difference for CRC, not a protocol advantage. See the [Raspberry Pi hardware documentation](https://www.raspberrypi.com/documentation/pico-sdk/hardware.html).
- TI PRU exposes deterministic instruction execution and direct I/O through R30/R31. The v14 model packages explicit delays and side-set in its pin instructions. This audit provides no protocol or throughput advantage over PRU. See the [TI PRU guide](https://software-dl.ti.com/mcu-plus-sdk/esd/AM64X/11_00_00_15/exports/docs/api_guide_am64x/COMPONENT_PRU_GUIDE_INTRO.html).
- CRC operations, far jumps and MOV STATUS serve different cases. The wire programs do not use CRC STEP, MOV PC, OUT PC or MOV STATUS. The CRC demonstration uses CRC STEP, and the audit uses OUT PC to expose the bank issue. Treat these as review candidates, not proof that removing them saves useful area.
- Current program memory analysis is payload only. A 64-word image adds 512 program bits over 32 and holds SPI plus I²C (36 words). The CRC feature adds two 16-bit state registers and combinational work whose implementation and timing have not been measured. The baseline ISA recommendation is therefore provisional for both.

