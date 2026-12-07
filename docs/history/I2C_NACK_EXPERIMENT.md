# Variable-length I²C target-NACK experiment

The 32-word happy-path version fits one bank. The smallest variant built and tested in this experiment occupies **42 instruction words** in a 64-word image. It uses existing v14 encodings and shares one STOP path between successful reads and all target NACKs.

## Program size

| Cost relative to the 32-word version | Words |
|---|---:|
| Check the target ACK before decrementing the transmit phase | 1 |
| Encode the phase, drain the rest of this request in a loop, push the marker, and branch to STOP | 5 |
| Cross-bank entry and return overhead | 4 |
| Total occupied | 42 |

Bank 0 contains 32 words, the continuation occupies addresses 32–40, and address 63 contains the error-entry jump. The bank-0 ACK path falls through to address 32. The target-NACK path takes MOV PC to address 63 using X=0xffff, the result of the bit loop. The extension returns to bank 0 with MOV PC. These paths use v14 cross-bank behavior and would fault under the proposed strict bank mode. This is a working sizing point, with no proof that 32 words are impossible. The source and goldens of the existing v14 behaviors are unchanged.

## Host and wire behavior

Submit exactly four TX words per request. The first three carry the addresses and register byte in the high lane, and the fourth carries length minus one. On a target NACK, the program drains the unconsumed words for that request and emits one error marker. The bus then returns through the common STOP path. Supply the full request and service RX to avoid stalling before STOP. Queue the next transaction only after completion in this test; an error marker can become visible before STOP. The happy path returns one low-aligned data byte per RX word.

| Target phase | Host error word | System cycles to observed STOP, divider 1 / stretch 0 | Divider 3 / stretch 25 |
|---|---|---:|---:|
| Write address | 0xFFFD | 255 | 703 |
| Register byte | 0xFFFE | 459 | 1261 |
| Read address | 0xFFFF | 686 | 1882 |

All six cases verified the exact START, transmit phase, and STOP events, no remaining request words in TX, and an immediate successful two-byte retry (0xC3, 0x5A) with no engine or fabric reset. Successful retries took 1092 or 3000 system cycles at the respective configurations. This uses a subclass of the bundled slave and verifies behavioral sequencing.

## Bank decision

Keep a 32-word bank as a sizing target. Leave strict bank containment provisional until choosing between 64-word execution, further program compression, and moving some work to the host. A mode that deliberately gives one program the full 64 words can run this test with a single configuration and pad claim, provided validation scans the full executable region. The test uses declared pin-range validation. Independent programs with different pin claims still benefit from strict banks and stopped-engine atomic selection.

A host-mediated split using the proposed stop/reset/switch operation cannot preserve this transaction while the bus is active. A split at a bus-idle boundary would replace or restructure the repeated START. Any proposed host-assisted version should preserve the transaction and avoid making STOP depend on host latency or RX space. Compare those requirements against the 64-word mode before freezing the ISA.

Run python audit_i2c_nack.py or the combined python run_audit.py.
