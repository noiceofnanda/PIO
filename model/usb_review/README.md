# Fourth protocol review · USB low-speed transmit

The archive names USB low-speed TX as its stretch goal. This review uses
`ISA_V15_SPEC.md`, its inherited `ISA_REFERENCE.md`, and `HOST_INTERFACE.md`
as the PIO-plus contract. The encoder and execution checker are independent of
the bundled assembler, Python models, and RTL. USB wire rules are from USB
2.0, Table 7-1 and §§7.1.8–7.1.10 and 8.3–8.4.

## Result

The 54-instruction microprogram fits one 64-word full image. It transmits a
single preloaded packet with 32 raw bits, including SYNC. The host supplies
two 16-bit words containing the packet fields and CRC. The engine generates
NRZI, inserts a zero after each run of six ones, generates EOP, and releases
both drivers. The checker covers IN, OUT, and SETUP token encodings and DATA0
and DATA1 zero-length packets. It does not exercise handshakes, payload
transmission, receive, transaction turnaround, or electrical conformance.

At a 60 MHz system clock and divider 2, each engine tick is 33⅓ ns. Every
data or stuffed bit occupies 20 ticks (1.5 Mbit/s). EOP is 40 ticks of SE0
followed by 20 ticks of J, then the output enables clear. The program prepares
K with the bus released and enables both drivers on the first SYNC bit. The
first SYNC bit is always zero and is consumed by a dedicated startup path.

The most direct missing operation for expanding this design is an atomic TX
packet admission or a documented in-band end-of-packet mechanism. The
fixed-size program works by preloading its entire packet before RUN. There is
no native bit-stuffing or NRZI instruction, and neither was necessary here.

## Use

`usb_ls_tx.asm` is the source. Its two origins define assembly units at
addresses 0 and 32. `usb_ls_tx.hex` is the complete 64-word image in address
order, with one 16-bit hexadecimal value per line. Program word 0 goes to
host register 0x40 and word 63 goes to 0x7F.

Configure a stopped 64-word engine as follows and APPLY. Values are hex.

| Register | Value | Meaning |
|---|---:|---|
| 0x08 | 0002 | Two system clocks per tick |
| 0x09–0x0A | 0000 | Disable both watchdogs for the nominal trace |
| 0x10 | 0FC0 | Wrap bottom 0, top 63 |
| 0x11 | 0040 | Full image, idle PC 0 |
| 0x12 | 0000 | No side-set |
| 0x13 | 0000 | Unused input configuration |
| 0x14–0x15 | 0028 | Base 8, count 2. OUT uses X. SET drives the two UIO pins |
| 0x16 | 0002 | OUT shift right, no automatic FIFO operations |
| 0x17 | 0210 | Push and pull thresholds both 16 |
| 0x18 | 0300 | Exclusive claim on logical pins 8 and 9 |
| 0x19–0x1D | 0000 | No open-drain claim; drivers released in reset and safe states |

UIO0 is D− and UIO1 is D+. J is binary 01 in the SET value, K is 10, and SE0
is 00. The pad trace assumes the external USB connection supplies the idle
state when both drivers are released.

Wait for stopped status, enqueue both words to register 0x04, and confirm
TX level is two before RUN. This is the fixed-length packet admission contract.
RUN with a single word can start a packet and stall while the drivers are
active. After RUN, request graceful STOP and wait for running and STOP_PENDING
to clear before queueing the next packet. STOP completes at idle PC 0 after
EOP, driver release, and the final jump. ABORT is the immediate fallback for
an underrun. FIFO empty alone does not establish completion.

Word 0 is `(PID << 8) | 0x80`. For an IN token to address 0, endpoint 0,
enqueue `0x6980` then `0x1000`. The second word contains the 11-bit token
field (address in bits 6:0, endpoint in bits 10:7) with reflected USB CRC-5
in bits 15:11. For DATA0 with zero payload bytes, enqueue `0xC380` then
`0x0000` (the CRC-16 of the empty payload). An empty first PULL leaves the lines released. Account for management-frame
delivery and engine-clock tolerance when measuring launch and completion.

Run `python3 verify.py` to regenerate the image and compare the encoded
instruction trace against an independent bit-level USB waveform function.

## Independent review findings and current status

| Finding | Consequence in this program |
|---|---|
| **Resolved in [v15 integration](../../docs/integration.md).** The original PULL row describes blocking and empty behavior, but omits the successful PULL postcondition for the OSR consumption count. The reference also omits the exact right-OUT extraction and extension rules. | The checker assumes successful PULL copies the FIFO word to OSR and resets the count to zero, and right OUT shifts out the low bit and zero-extends it into X. This affects both the first bit and the 16-bit refill boundary. |
| **Resolved.** The original SET table gives a base and count for pins but does not explicitly bind SET PINDIRS to that same range or spell out the per-bit OE mapping and update timing. | The checker assumes SET PINDIRS updates both UIO enables together using the SET base/count, in the retirement tick. SOP, bus release, and safe ownership depend on it. |
| **Resolved.** The inherited PC table says MOV PC loads an absolute target; v15 describes six-bit destinations for full-image mode and explicitly discusses masking for 32-word devices. The six-bit truncation rule could be stated directly for inverted 16-bit operands. | Cross-bank targets 32 and 54 use `mov pc, ~x` with upper bits set. The checker uses bits [5:0]. The equivalent immediate is awkward because SET has a five-bit literal. |
| **Host responsibility.** Admission uses a two-word preload while stopped; the host then requests graceful STOP and polls for completion. | An incomplete preload can stall in flight. The host-driven regression exercises this failure and recovery by ABORT. |
| **Streaming limitation.** A default 1 MHz management SPI write takes at least 24 µs per 16-bit payload word, while an unstuffed USB low-speed stream can consume a word in about 10.67 µs. | Continuous full-rate payload TX cannot rely on this host refill path after the finite prefill is consumed. A higher-bandwidth feed or deeper packet buffer would change the budget. There is no single instruction that resolves this bandwidth limit. |
| **Outside scope.** The reference gives CRC-16/USB and CRC-5/USB arithmetic, but the packet-delivery and wire-turnaround issues are outside that instruction. | The host precomputes CRC for this format. The program uses CRC as a second-word flag. This exercise does not establish the instruction or memory budget for streaming CRC insertion, variable-length packets, or USB RX. |

## Verification evidence

The executable checker compares the decoded machine-word trace to an
independent NRZI and stuffing oracle for 6,144 token-field combinations, two
zero-length data packets, and 1,029 synthetic bitstreams. The synthetic cases
cover a six-one run across the FIFO boundary and a stuffed zero immediately
before EOP. A separate repeat test verifies re-entry into the idle PULL and
a subsequent preloaded packet. The model tests nominal timing and output
enable transitions. It has no management SPI timing, watchdog model,
synchronizer, pad skew, or USB PHY. It applies the documented interpretations
above where the published ISA is incomplete.

USB wire reference: [USB 2.0 specification](https://www.usb.org/document-library/usb-20-specification).
