# UART receive overrun proposal

Use the existing PUSH NOBLOCK encoding in UART RX and expose a per-engine sticky RX_OVERRUN status bit. The UART receive program remains 15 words. This proposal adds a host status event and leaves the instruction encodings untouched.

## Host contract

- A retiring PUSH NOBLOCK with RX full drops the incoming record, preserves queued records, and raises RX_OVERRUN. This includes dropped framing-error records. Measure full using beginning-of-cycle occupancy, consistent with the draft host FIFO ordering.
- The engine keeps receiving. The bit stays set until write-one-to-clear or engine reset. A new drop wins against a concurrent clear. An unread bit can represent multiple losses and does not identify where they occurred in the stream.
- Read the sticky bit through the host status map. A bit number and IRQ routing can be assigned with the rest of the host register map. This event does not disable the engine, alter its pads, or clear its queues. Blocking PUSH and autopush keep their existing stall semantics.
- Treat a detected overrun as a stream discontinuity. Retain already queued records and let the host application decide how to recover its message framing. With nonblocking PUSH, the UART engine continues frame decoding and needs no special recovery delay beyond the ordinary stop bit.

## Model evidence

At 12 engine ticks per bit, divider 8, FIFO depth 2, and all eight input phase offsets, the host sent five back-to-back valid frames with values 31 through 35 (hex). The comparison used the same instruction sequence with only the existing PUSH mode changed.

| Mode | While FIFO full | After draining both old words | Next frame A5 |
|---|---|---|---|
| Blocking | 31 and 32 queued, 33 stalls at PUSH, 34 and 35 missed | 33 commits | A5 queues behind 33 |
| Nonblocking + experimental status | 31 and 32 queued, three records dropped, RX_OVERRUN set | Queue stays empty | A5 queues normally |

A second test drained one FIFO slot after 33 was dropped and before 34 completed. It received 34 without an added idle interval in all eight phase offsets. Further checks verify a simultaneous clear/drop, clearing without a new event, rearming after clear, and loss of a framing-error record.

The overrun bit is modeled by a test observer. The original v14 model, host fabric, and golden traces were preserved. An actual register, reset wiring, engine/host FIFO collision handling, and IRQ integration remain to be verified in the host implementation. The observer's drop count is test instrumentation.

Run python audit_uart_overrun.py or the combined python run_audit.py.
