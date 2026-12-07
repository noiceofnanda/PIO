# PIO-plus ISA v1.0 — reference (package v14)

Behavioural reference model: `pioplus_v14.py` (engine + assembler), `cycle_v14.py` (system clock,
synchronizer, watchdog), `host_fabric.py` (pads, claims, faults). This document describes what the
model does; where RTL later differs, one of them is wrong and should be fixed.

## 1. Machine state
| Item | Width | Notes |
|---|---|---|
| X, Y | 16 | scratch; `jmp x--` / `jmp y--` loop counters |
| ISR, OSR | 16 | shift registers; `isr_cnt` and `osr_shifted` track fill/consumption |
| CRC, CRCPOLY | 16 | CRC unit (section 5); both 0 at (re)start |
| PC | 5 (32-word) / 6 (64-word) | wraps from `wrap_top` to `wrap_bottom` |
| out_lat, dirs | 16 | output latch / direction, reset from `Cfg.out_reset` / `Cfg.dirs_reset` |
| TX / RX FIFO | 16-bit words | RX depth = `fifo_depth`; the model's TX FIFO is unbounded (hardware depth undecided) |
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
| 7 | `crc step src, n` | `src[7:5] n[4:0]` | Section 5. src: 0 pins, 1 x, 2 y, 3 null (feeds zeros), 4 isr. n=0 means 16. |

Assembler: labels `name:`; `[d]` delay; `side v`; directives `.org N` (once, before the first
label/instruction), `.wrap_target`, `.wrap` (after the last instruction of the loop). `assemble()` returns
`(words, labels, items)` with absolute label addresses and the special keys `.org`, `.end`, `.wrap_target`,
`.wrap`; `apply_wrap(cfg, labels)` sets `wrap_bottom/top`; `build_image()` merges programs into one memory.

## 4. Program memory banking
* `mem_words=32`: classic PIO-sized memory.
* `mem_words=64`: bank 0 = 0..31, bank 1 = 32..63. `jmp` keeps the current bank; the assembler rejects a
  cross-bank `jmp`. `mov pc` / `out pc` load a full 6-bit address (far jump); sequential flow runs straight
  through the bank boundary.
* Several programs can be resident at once (SPI 7 words + I2C 29 words = 36). Each needs its own `Cfg`
  (side-set width, pin bases); `CycleAdapter.switch_program` / `HostFabric.switch_program` swap the `Cfg`
  and restart at the new `wrap_bottom` without rewriting memory.
* Area cost of 64 vs 32 words has **not** been synthesized.

## 5. CRC unit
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

## 6. Configuration (`Cfg`)
`sideset_count, sideset_opt, side_pindir, sideset_base`, `in_base`, `out_base/out_count`, `set_base/set_count`,
`jmp_pin`, `wrap_bottom/wrap_top`, `in_shift_right`, `out_shift_right`, `autopush/autopull`,
`push_threshold/pull_threshold`, `out_reset`, `dirs_reset`, `mem_words`.

## 7. Pins and the host fabric
Logical outputs 0..7 = `uo[7:0]` (always driven, no output enable), 8..15 = `uio[7:0]`.
Logical inputs 0..7 = `ui[7:0]`, 8..15 = `uio[7:0]`; they are separate buses, and only `uio` loops driven
values back. Each engine has a static `PadClaim`:

| Field | Meaning |
|---|---|
| `exclusive` | pins this engine may drive push-pull |
| `open_drain` | `uio` pins driven low via `dirs`; `out_lat` must stay 0 (high is a `PIN_CONFLICT`) |
| `idle_value` | level of claimed `uo` pins at reset, abort, fault |
| `uio_safe_oe`, `uio_safe_value` | `uio` pins actively driven (and their level) while the engine is disabled |
| `uio_oe_reset` | output enables of exclusive `uio` pins at every (re)start (default `uio_safe_oe`) |

The claim is the single source of truth: at construction it is propagated into `Cfg.out_reset` and
`Cfg.dirs_reset`, so `CycleAdapter.reset()` and `HostFabric.reset_engine()` restart in the same pad state.
`validate_cfg=True` checks that every pin the loaded program can actually write is claimed;
`'declared'` checks every configured range.

## 8. Watchdog and faults
Timeouts count **engine ticks**. Policy `idle_pc` (default): a stall is exempt only at `idle_pc`
(default `wrap_bottom`, the instruction where the program legitimately waits for the host). It is armed
elsewhere, or when the host sets `transaction_active`, or when a watched open-drain line is held low.
`WAIT_TIMEOUT` (a `wait` stall) and `STALL_TIMEOUT` (any stall) both count a `wait` stall; if
`stall_timeout < wait_timeout` the stall fault fires first. Thresholds must exceed
synchronizer latency + rise time + longest legal clock stretch + host latency; at clkdiv=1 a healthy I2C
read already stalls ~4 ticks.
Faults: `WAIT_TIMEOUT`(1) `STALL_TIMEOUT`(2) `HOST_ABORT`(4) `PIN_CONFLICT`(8), sticky in the host
register until write-1-to-clear; the engine is disabled, `dirs` cleared, claimed pads go to their safe state.

## 9. Not implemented
`wait irq/flag`, IRQ flags between engines, `mov ... status` (reads 0), FIFO join, CRC-32, hardware
bit-stuffing/NRZI, bus recovery (9 SCL pulses), multi-byte or write I2C transactions, 10-bit addressing,
a host register map/CDC, and any RTL.
