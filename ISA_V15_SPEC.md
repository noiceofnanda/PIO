# PIO-plus v15 candidate specification

This candidate consolidates the changes since the v14 behavioral reference. Inherit the instruction layouts, machine state and legal instruction semantics from [ISA_REFERENCE.md](ISA_REFERENCE.md) except where specified below. The v15 Python prototype is opt-in. The v14 reference and golden CSVs remain the baseline for compatibility checks.

## Instruction timing and stalls

An instruction enters on an engine tick, applies side-set once, then attempts to retire. On a successful tick, instruction writes take priority over overlapping side-set writes. If the instruction stalls, PC stays at that instruction and the delay does not start. On retry, use the current synchronized input and beginning-of-cycle FIFO occupancy. Delay D consumes the next D engine ticks after retirement.

| Instruction | Stall condition | Retry and retirement |
|---|---|---|
| WAIT PIN | Sampled input differs from polarity | Resample every tick; retire on match |
| OUT with autopull | Refill needed and TX FIFO empty | Refill and shift in one retirement |
| IN with autopush | This IN would trigger a push and RX is full | Do not sample or shift until the FIFO can accept the result |
| Blocking PUSH / PULL | RX full / TX empty | Hold source and destination state until retirement |
| PUSH NOBLOCK | Never stalls on RX full | Preserve queued records, discard incoming ISR word, clear ISR and its count, and signal an overrun on a discard |

For a side-set value of 1 and delay of 2, a two-tick stall yields pin 1 on tick 1, retry on tick 2, retirement on tick 3, delay ticks 4–5, and the next instruction on tick 6. The three directed traces are in audit_v15.py.

## Program execution scope

| Behavior | Banked | Full image |
|---|---|---|
| Capacity visible to one program | Selected 32-word bank | 64 words under one configuration and claim |
| Direct JMP | Five-bit target in current bank | Five-bit target in current bank |
| Computed MOV PC / OUT PC | Decoded target must stay within selected bank | Any six-bit address |
| Ordinary fall-through | Last bank word faults if it is not the configured wrap point | 31 advances to 32 and 63 advances to 0 unless configured wrap applies |
| Pin validation | Optional software lint scans the selected bank | Optional software lint scans all 64 words |

Explicit taken targets have priority over automatic wrap. Banked mode uses that bank's wrap bounds and idle PC. Full-image mode requires 64 physical words and allows bounds across the two banks. For a physical 32-word implementation, computed destinations retain the v14 five-bit address mask.

A bank violation prevents target fetch and discards instruction effects on the faulting tick. Side-set committed on an earlier stalled tick stays in the pre-fault history. The fault disables the engine, clears directions and selects the claim's safe output state. The host sees a synchronized fabric fault event.

A host switch requires a stopped engine. STOP requests a halt at the configured idle PC after pending delay ticks; ABORT stops immediately. Commit validated configuration, scope, idle PC, and pad claim atomically. Clear datapath and FIFOs on success and keep the new engine stopped until RUN. Program memory is edited directly while stopped and must pass APPLY before RUN. Rejection preserves the live engine and pads. Firmware defines a wire-safe idle PC. See the [integration contract](V15_INTEGRATION.md) for reserved pins, dirty memory, and explicit shift and watchdog rules.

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

## Evidence and freeze status

Run python run_audit.py for the v14 suite plus the v15 studies. The scoped prototype covers execution policy, stop/switch/run, reserved operands and the sticky fault register. Separate behavioral tests cover UART and the 42-word I²C target-NACK use case. The [host register map](HOST_INTERFACE.md) is executable at frame boundaries. Physical management SPI, CDC and pad timing in RTL, complete protocol conformance, synthesis and gate-level verification remain open. Retain the existing CRC instruction pending area and complete wire-protocol evidence.
