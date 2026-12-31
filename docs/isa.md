# PIO-plus instruction set

This reference describes the signed-off RTL and its Python assembler. See the [host register map](host.md) for loading and configuration.

## 1. Machine state
| Item | Width | Notes |
|---|---|---|
| X, Y | 16 | scratch; `jmp x--` / `jmp y--` loop counters |
| ISR, OSR | 16 | shift registers; `isr_cnt` and `osr_shifted` track fill/consumption |
| CRC, CRCPOLY | 16 | CRC unit (see below); both 0 at (re)start |
| PC | 5 (32-word) / 6 (64-word) | wraps from `wrap_top` to `wrap_bottom` |
| out_lat, dirs | 16 | output latch / direction, reset from `Cfg.out_reset` / `Cfg.dirs_reset` |
| TX / RX FIFO | 16-bit words | Four TX words and eight RX words per optimized engine |
| Program memory | 32 or 64 x 16 | `Cfg.mem_words`; 64 = two 32-word banks |

## 2. Instruction word
```
15      13 12        8 7            0
+--------+-----------+--------------+
| opcode | delay/side|   operand    |
+--------+-----------+--------------+
```
Bits 12:8 hold side-set (upper `sideset_count` bits, plus an enable bit when `sideset_opt`) and
the delay (remaining low bits: `5 - sideset_count - sideset_opt`). Side-set is applied on the first tick of
the instruction; the delay (extra idle ticks) follows its completion. `nop` = `mov y, y`.

## 3. Instructions
| Op | Mnemonic | Operand [7:0] | Semantics |
|---|---|---|---|
| 0 | `jmp [cond,] target` | `cond[7:5] target[4:0]` | cond: 0 always, 1 `!x`, 2 `x--` (taken if x!=0; x decrements either way), 3 `!y`, 4 `y--`, 5 `x!=y`, 6 `pin` (input `jmp_pin`), 7 `!osre` (`osr_shifted < pull_threshold`). **Target is bank-local:** `(pc & 32) \| target` in a 64-word memory. |
| 1 | `wait pol pin idx` | `pol[7] src[6:5] idx[4:0]` | Stalls until input `idx` (absolute logical index) equals `pol`. Only `src=0` (pin) is implemented; the `flag` encoding is reserved. |
| 2 | `in src, n` | `src[7:5] n[4:0]` | src: 0 pins (from `in_base`), 1 x, 2 y, 3 null, 5 osr. n=0 means 16. Shift direction `in_shift_right`. With autopush, an IN that would reach the threshold while the RX FIFO is full **stalls before sampling** (atomic; differs from RP2040 PIO). |
| 3 | `out dst, n` | `dst[7:5] n[4:0]` | dst: 0 pins (`out_base`/`out_count`), 1 x, 2 y, 3 null, 4 pindirs, 5 pc (absolute), 7 isr. Autopull refills OSR when exhausted, stalling if TX is empty. |
| 4 | `push`/`pull [block\|noblock]` | `pull[7] block[5]` | `pull noblock` on empty TX copies X to OSR. `push noblock` on a full RX FIFO drops the word and clears ISR. |
| 5 | `mov dst, [op]src` | `dst[7:5] op[4:3] src[2:0]` | dst: 0 pins, 1 x, 2 y, 3 pc (absolute), 4 isr, 5 osr, **6 crc, 7 crcpoly**. op: none, `!`/`~` invert, `::` bit-reverse. src: 0 pins, 1 x, 2 y, 3 null, 4 status (**reads 0, reserved**), 5 isr, 6 osr, **7 crc**. |
| 6 | `set dst, v` | `dst[7:5] v[4:0]` | dst: 0 pins (`set_base`/`set_count`), 1 x, 2 y, 4 pindirs. |
| 7 | `crc step src, n` | `src[7:5] n[4:0]` | See CRC below. src: 0 pins, 1 x, 2 y, 3 null (feeds zeros), 4 isr. n=0 means 16. |

Assembler: labels `name:`; `[d]` delay; `side v`; directives `.org N` (once, before the first
label/instruction), `.wrap_target`, `.wrap` (after the last instruction of the loop). `assemble()` returns
`(words, labels, items)` with absolute label addresses and the special keys `.org`, `.end`, `.wrap_target`,
`.wrap`; `apply_wrap(cfg, labels)` sets `wrap_bottom/top`; `build_image()` merges programs into one memory.

## Instruction timing and stalls

An instruction enters on an engine tick, applies side-set once, then attempts to retire. On a successful tick, instruction writes take priority over overlapping side-set writes. If the instruction stalls, PC stays at that instruction and the delay does not start. On retry, use the current synchronized input and beginning-of-cycle FIFO occupancy. Delay D consumes the next D engine ticks after retirement.

| Instruction | Stall condition | Retry and retirement |
|---|---|---|
| WAIT PIN | Sampled input differs from polarity | Resample every tick; retire on match |
| OUT with autopull | Refill needed and TX FIFO empty | Refill and shift in one retirement |
| IN with autopush | This IN would trigger a push and RX is full | Do not sample or shift until the FIFO can accept the result |
| Blocking PUSH / PULL | RX full / TX empty | Hold source and destination state until retirement |
| PUSH NOBLOCK | Never stalls on RX full | Preserve queued records, discard incoming ISR word, clear ISR and its count, and signal an overrun on a discard |

For a side-set value of 1 and delay of 2, a two-tick stall yields pin 1 on tick 1, retry on tick 2, retirement on tick 3, delay ticks 4–5, and the next instruction on tick 6. The three directed traces are in [model/audit_engine.py](../model/audit_engine.py).

## Program execution scope

Explicit branches are bank-local; computed PC writes can reach either bank in full-image mode. The assembler rejects direct cross-bank jumps. On a 32-word build, computed PC writes use five bits.

| Behavior | Banked | Full image |
|---|---|---|
| Capacity visible to one program | Selected 32-word bank | 64 words under one configuration and claim |
| Direct JMP | Five-bit target in current bank | Five-bit target in current bank |
| Computed MOV PC / OUT PC | Decoded target must stay within selected bank | Any six-bit address |
| Ordinary fall-through | Last bank word faults if it is not the configured wrap point | 31 advances to 32 and 63 advances to 0 unless configured wrap applies |
| Pin validation | Optional software lint scans the selected bank | Optional software lint scans all 64 words |

Explicit taken targets have priority over automatic wrap. Banked mode uses that bank's wrap bounds and idle PC. Full-image mode requires 64 physical words and allows bounds across the two banks. For a physical 32-word implementation, computed destinations retain the v14 five-bit address mask.

A bank violation prevents target fetch and discards instruction effects on the faulting tick. Side-set committed on an earlier stalled tick stays in the pre-fault history. The fault disables the engine, clears directions and selects the claim's safe output state. The host sees a synchronized fabric fault event.

A host switch requires a stopped engine. STOP requests a halt at the configured idle PC after pending delay ticks; ABORT stops immediately. Commit validated configuration, scope, idle PC, and pad claim atomically. Clear datapath and FIFOs on success and keep the new engine stopped until RUN. Program memory is edited directly while stopped and must pass APPLY before RUN. Rejection preserves the live engine and pads. Firmware defines a wire-safe idle PC. See the [integration contract](integration.md) for reserved pins, dirty memory, and explicit shift and watchdog rules.

## Reserved words

Apply this table before executing side-set or touching datapath/FIFOs. An illegal word raises ILLEGAL_INSTRUCTION with the same safe transition as a bank fault. Every opcode value exists. The restrictions apply to operand fields.

| Opcode | Illegal operand values |
|---|---|
| JMP | None |
| WAIT | Any source other than pin, or pin index 16–31 |
| IN | Source 4, 6 or 7, or count field 16–31 |
| OUT | Destination 6, or count field 16–31 |
| PUSH/PULL | Any bits outside pull and block |
| MOV | Modifier 3 |
| SET | Destination 3, 5, 6 or 7 |
| CRC STEP | Source 5–7, or count field 16–31 |

For IN, OUT and CRC STEP, count field 0 means 16 bits. MOV source STATUS supplies zero before the modifier. Disabled optional side-set ignores its value bits, preserving existing aliases. The prototype assembler rejects malformed WAIT polarity, unsupported sources and invalid pin indices before legacy assembly. Raw image validation still occurs at execution. The independent decode sweep checks 28,288 accepted and 37,248 illegal words across the 65,536 possible words.

## Faults and receive overrun

| Fault event | Mask |
|---|---:|
| WAIT_TIMEOUT | 0x01 |
| STALL_TIMEOUT | 0x02 |
| HOST_ABORT | 0x04 |
| PIN_CONFLICT | 0x08 |
| BANK_BOUNDARY | 0x10 |
| ILLEGAL_INSTRUCTION | 0x20 |

Latch occurrence events once for the host. A new event wins against a simultaneous W1C. Clearing a sticky bit does not reenable the engine, change safe pad state, or erase the adapter's stored stop reason. Sticky fault bits survive engine reset. IRQ pending is the intersection of enabled and latched fault bits. Fault reset and program-switch controls remain distinct from fault reporting.

RX_OVERRUN is a separate status event. Set it on a dropped PUSH NOBLOCK record at a full RX FIFO. It neither disables the engine nor changes pad state. Keep it sticky until W1C or engine reset. A new drop wins against a simultaneous clear. It reports one or more lost records, with no count or location. For UART RX, use nonblocking pushes so decoding can continue with the next frame. Blocking PUSH and autopush retain stall behavior. The transaction-level host model exposes RX_OVERRUN at register 0x07 bit 0. Fault IRQ does not include RX_OVERRUN.

## CRC unit
`crc step src, n` consumes the n least-significant bits of `src`, LSB first. For each bit `b`:
`fb = (crc ^ b) & 1; crc >>= 1; if fb: crc ^= crcpoly`. This is the *reflected* bitwise CRC, valid for any
width up to 16 (the register simply stays narrow). Load `crcpoly` (reflected form) and the initial value with
`mov crcpoly, ...` / `mov crc, ...`; read with `mov x, crc` / `mov isr, ~crc` (final XOR).

| CRC | reflected poly | init | xorout | check ("123456789") | verified |
|---|---|---|---|---|---|
| CRC-16/USB | 0xA001 | 0xFFFF | 0xFFFF | 0xB4C8 | yes, + 25 random messages |
| CRC-16/MODBUS | 0xA001 | 0xFFFF | 0 | 0x4B37 | reference only |
| CRC-5/USB | 0x14 | 0x1F | 0x1F | 0x19 | yes, + 25 random messages |

Not supported: CRC-32 (16-bit registers), non-reflected (MSB-first) CRCs, hardware bit-stuffing/NRZI.
`model/asm/crc16.asm` is a demo, not a USB or Ethernet implementation.

## Worked example

The [PS/2 receiver](../model/asm/ps2_rx.asm) uses `wait 1 pin 1` then
`wait 0 pin 1` to wait for a falling clock edge, `in pins, 1` to sample data,
and `jmp x--, bits` to loop. With UI0 as the input base, this samples UI0
while waiting on UI1. See the [replay guide](ps2.md) for the SPI loader and
expected readback.

## Verification

Run `python model/verify.py` and `python rtl/run_rtl.py`. See the
[submission write-up](submission.md) for the distinction between simulated
protocol coverage and physical verification.
