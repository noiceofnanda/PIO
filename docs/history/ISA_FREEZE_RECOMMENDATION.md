# ISA freeze recommendation

**Do not seal.** The behavioral results support continuing with the v14 core. They do not satisfy the seal criteria.

1. Keep one-shot side-set on instruction entry and delay after retirement as the current contract. Document the first-tick stall exception, FIFO progress behavior and the resulting protocol edges. The directed WAIT trace proves the current behavior.
2. Prefer host-selected bank execution for the first implementation. Freeze the computed-PC and fall-through behavior only after deciding how to handle intentionally larger programs. The executable reproducers show why bank containment and program-aware claims must agree.
3. Keep UART as a software demonstration. Both directions fit into 21 words total, with 12 engine ticks per bit and no new instructions. Reserve additional assists until protocol tests isolate a real bottleneck.
4. Close F2 before freeze, define invalid-word behavior, and fix the fault/reset divergences. Assign owners to the remaining P1 findings. No existing encoding change was approved or applied.
5. Keep memory depth and CRC provisional until the eight area/timing builds are possible. Finish required protocol conformance and produce evidence for USB-LS and 10BASE-T. Implement and verify the draft host interface before RTL signoff.

Run python run_audit.py for the current reproducible baseline. See REPORT.md for all campaign statuses, FINDINGS.md for issues and reproductions, and ECRS.md for proposed decisions.
