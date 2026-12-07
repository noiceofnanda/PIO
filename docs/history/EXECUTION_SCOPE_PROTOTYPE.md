# Execution scope and program switching prototype

The opt-in scoped_v15.py Python model exercises ECR-02 without changing v14 encodings, the reference implementation, or the golden traces.

| Behavior | Banked | Full image |
|---|---|---|
| Executable region | Selected 32-word bank, determined by wrap_bottom | All 64 physical words under one configuration and claim |
| Direct JMP | Five-bit target in the current bank | Five-bit target in the current bank |
| MOV PC / OUT PC | Current bank only | All 64 words |
| Ordinary sequential flow | Fault at the bank end unless configured wrap applies | 31 to 32 and 63 to 0 unless configured wrap applies |
| Pin-write validation | Scan the selected bank | Scan the complete image |

An explicit branch takes priority over automatic wrap. A bank violation prevents the target fetch and discards instruction effects on the faulting tick, including side-set and an OUT autopull dequeue. Side-set applied on an earlier stalled tick remains part of the pre-fault history. The engine disables, direction bits clear, and the fabric selects the claim's safe pad state. The cycle adapter publishes the fault at the end of the cycle. BANK_BOUNDARY uses provisional sticky fault mask 0x10 in this prototype, and its event is latched only once.

## Host switch contract

The host stops the engine before replacing its program configuration. The activity guard uses the existing host-qualified transaction flag. The model does not infer wire activity. Use STOP after the active protocol transaction has ended.

The switch checks the memory size, execution mode, ordered wrap bounds, idle PC, static claim conflicts and pin-write masks against detached candidate state. A rejected switch preserves the active program, configuration, FIFO entries, PC, claim, and pad levels. A successful switch installs the validated candidate, clears the datapath and FIFOs, and stays stopped. RUN begins execution at the configured wrap_bottom. Physical program memory is preserved.

The trial state used to validate retirement models behavior in Python. Its implementation cost gives no estimate of RTL area or timing. Register address assignment and the wider host fault and reset implementation are outside this prototype.

## Acceptance results

- The 64-word resident image completed a bank-0 I²C read (0xC3), then switched while stopped to bank-1 SPI and returned 0xA7. SPI CS was high at the new program's initial pad sample.
- In full mode, the 42-word program returned all three target-NACK error markers and successfully retried each read. In banked mode, the same program faulted at address 31 on its first attempted crossing into the ACK continuation.
- Directed tests covered both bank edges, sequential and computed crossings, rollback of side-set and OUT autopull, configured wrap, explicit branch precedence, full-image pin validation, and atomic rejection of a running switch, wrong memory size, wrong idle PC, cross-bank wrap bounds, or a conflicting pad claim.

Run python audit_execution_scope.py or the combined python run_audit.py.
