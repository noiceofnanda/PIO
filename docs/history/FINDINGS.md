# Findings

Run python audit_v14.py --findings to replay F1–F6 against the original model.

| ID | Severity | Evidence and spec judgment | Proposed resolution |
|---|---|---|---|
| F1 | P1 | Abort bit reads 4, then 0 after W1C, then 4 after one cycle without a new event. The model contradicts the documented register. | Latch events once. Define event priority on the W1C cycle. |
| F2 | P0 | A rejected memory-size switch retained the replacement claim (0x02) while keeping the old 32-word engine, changing which output the previous program can own. This violates atomic handover. | Validate and stage all values before committing the claim and engine together. |
| F3 | P1 | With open-drain reset latch 0x100, the first commanded low trips PIN_CONFLICT (8). The model fails to establish the documented low-latch invariant. | Force claimed open-drain output latch bits to zero at reset/restart. Add directed reset tests. |
| F4 | P1 | Assembler accepts WAIT FLAG (0x20c0), polarity 2 (0x2100), and pin index 32 (0x2080); execution of FLAG raises AssertionError. | Reject unsupported mnemonic forms and validate polarity and pin range at assembly. |
| F5 | P1 | Fall-through at address 31 and OUT PC from address 0 both reach address 32, where a write to unclaimed UIO0 passes initial validation. The implementation scans one bank. Runtime pad enforcement is separate. The reference overstates validation coverage. | Resolve the bank policy in ECR-02. Validate all reachable code or conservatively scan all executable memory, depending on the policy. |
| F6 | P1 | Raw reserved WAIT, IN and CRC raise AssertionError/KeyError. Reserved OUT, SET and MOV forms can retire. PUSH/PULL unused bits are ignored. The reference leaves these outcomes unspecified. | Define decoder behavior before RTL and test the complete encoding space. See ECR-03. |
| F7 | P1 | Campaign C's proposed no-state-change invariant conflicts with the reference. The WAIT trace observes out_lat moving from 0 to 1 on stall entry, with PC unchanged. The model matches the reference. Run python audit_v14.py Uart.test_side_set_on_stall_and_delay_after_retirement. | Formulate the property with the first-tick side-set exception and verify stability for later stalled ticks. |
