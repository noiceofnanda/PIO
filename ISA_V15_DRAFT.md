# PIO-plus v15 draft

This is a proposal against the frozen v14 Python reference. No encoding values have changed. The bank containment rule and software-visible loss behavior require review before they become architectural contracts.

## Tick and stall contract

On the first execution tick, apply side-set exactly once even if the instruction cannot retire. If side-set and the successful instruction body target the same bits, the instruction body wins on that tick, as in v14. A stalled instruction keeps its PC and remains in progress. It neither reapplies side-set nor advances its delay. When the condition clears, it completes using that tick's synchronized inputs and beginning-of-tick FIFO state. The next D engine ticks execute no instruction for delay D.

- WAIT samples the synchronized input each retry and retires when it matches the polarity.
- OUT with autopull stalls when a refill is required and TX is empty. A successful refill and shift are one retirement. OUT does not shift until it can retire.
- An IN that would trigger autopush stalls before sampling or shifting when RX is full. The retired IN samples the current inputs, not the value at stall entry.
- Blocking PUSH/PULL hold their payload or destination until they can retire. Flag and safe pad handling after a watchdog timeout are separate fabric behavior.

Example with side-set value 1, delay 2 and two stalled ticks. PC shown after tick.

| Engine tick | Event | PC | Pin | Delay remaining |
|---:|---|---:|---:|---:|
| 1 | Side-set applied; stall | 0 | 1 | 0 |
| 2 | Retry stalls | 0 | 1 | 0 |
| 3 | Condition clears; retire | 1 | 1 | 2 |
| 4 | Delay | 1 | 1 | 1 |
| 5 | Delay | 1 | 1 | 0 |
| 6 | Next instruction executes with side-set 0 | 2 | 0 | 0 |

The model test runs this sequence separately for WAIT, OUT/autopull and IN/autopush. RX input is deliberately changed before retry.

## Active-bank execution proposal (ECR-02 refinement)

The active bank is chosen by the host at run/reset, or a stopped-engine switch. A 32-word implementation has bank 0 only. The 64-word image may contain one program per bank. Both wrap bounds and the idle PC must lie within the active bank.

| Event | Proposed result |
|---|---|
| Taken direct JMP | Branch within the current bank; encoding unchanged |
| Ordinary retirement at wrap_top | PC becomes wrap_bottom, including if wrap_top is the bank's last word |
| Ordinary retirement at bank end outside the wrap point | Raise a bank-boundary execution fault; also applies to physical address 63 |
| Taken MOV PC or OUT PC, target in active bank | Branch. An explicit target takes precedence over automatic wrap |
| Taken MOV PC or OUT PC, target outside active bank | Raise a bank-boundary execution fault; no target instruction fetch |
| Valid stopped-engine host switch | Commit configuration, claim and new bank atomically, reset datapath/FIFOs and start at wrap_bottom when run |
| Any rejected switch, including running engine | Preserve all existing engine and pad state |

Check the faulting instruction before committing its datapath/FIFO effects. A fault disables execution and selects fabric safe levels. Precise interaction with entry side-set in the faulting tick and the software-visible fault code are open. Program-aware validation then conservatively scans the whole executable bank. Verify both banks at their last address, wrap precedence, both computed PC forms, validation before commit, and restart while checking the pad state. The v14 repro shows that the current model can execute in the other bank and can commit a replacement claim on a rejected switch. This proposed behavior has not been implemented in v14.

## UART overflow study

In a depth-2 FIFO with watchdog timeouts unset, five back-to-back frames put 0x31 and 0x32 in the FIFO. 0x33 waits at PUSH. 0x34 and 0x35 are not sampled. After 253–254 stalled engine ticks across eight input phases, draining one slot allows 0x33 to commit. Draining and sending 0xA5 after an idle interval gives 0xA5. Host status can observe FIFO full and stall age, but there is no fault or dropped frame counter.

For UART, prefer a buffered receive service with a defined overrun indication and explicit resynchronization. Evaluate a firmware solution using PUSH NOBLOCK plus a way to observe queue pressure, or a host-visible loss event. Simply changing to PUSH NOBLOCK in v14 discards the frame silently. Keep the existing PUSH encodings while investigating the smallest observable-loss mechanism.

## I²C sizing

The 32-word fixed experiment stores both received bytes in one ISR word and returns 0xC35A. The bundled bus/slave model observed START, address A0, register 2A, repeated START, address A1, ACK, NACK, STOP. At clock divider 1 and 3 with 0 and 25 system-cycle stretch, re-entry to the idle PC after the STOP instruction was at system cycles 1074, 1153, 2940 and 2955 respectively. These are behavioral results including startup execution. The experiment omits target NACK handling to fit. Restoring the v14 target-NACK branch and error path directly adds three words.

The host-selected-length version also fits in 32 words. The first attempt used PULL followed by MOV Y, OSR and needed 33 words. After the read address has shifted out eight bits, OUT Y, 16 with autopull threshold 8 refills the OSR and moves the host-supplied length minus one into Y in one instruction. The firmware pushes one word per byte before clocking the master ACK/NACK, so a full RX FIFO can hold SCL low. The host must queue all four input words and service RX during longer reads. This experiment uses the bundled slave model and omits target NACK handling.

| Host-selected length | Divider 1, no stretch | Divider 3, 25-cycle stretch |
|---:|---:|---:|
| 1 | 866 | 2391 |
| 2 | 1078 | 2973 |
| 3 | 1290 | 3555 |
| 8 | 2350 | 6465 |

Entries are system cycles to re-enter the idle PC after STOP. The tested lengths returned the expected bytes, one ACK per non-final byte and a final NACK. While this establishes that variable length alone does not require an ISA change, it leaves zero memory headroom for target-NACK handling. Try sharing the error and normal STOP paths before deciding whether a larger executable bank is needed. Keep CRC provisional.

Run the new evidence with python audit_v15.py and the original package with python run_all.py.

Follow-up: the [target-NACK experiment](I2C_NACK_EXPERIMENT.md) shares STOP and uses 42 occupied words. It provides a concrete use case for keeping a full-image execution mode under consideration.

Follow-up: [UART overrun experiment](UART_OVERRUN_EXPERIMENT.md) verifies continued reception using PUSH NOBLOCK and proposes a sticky host overrun event.

Follow-up: the [execution scope prototype](EXECUTION_SCOPE_PROTOTYPE.md) tests both execution modes and stopped-engine atomic switching. The earlier scope draft remains the specification proposal.

The [consolidated v15 candidate specification](ISA_V15_SPEC.md) incorporates the experiment results and supersedes this earlier draft for rule review.
