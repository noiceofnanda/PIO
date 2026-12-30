# Host register interface

For the dual-engine design, select the engine with register 0x0B before using this lane-local map. See [dual operation](dual.md).

The reference is model/host.py, a one-engine, transaction-level model over ScopedFabric. It models management SPI byte decoding, snapshot and commit boundaries. The RTL implements the physical SPI transport and synchronizes the management inputs. The protocol designs continue to use the v15 instruction encodings.

## Transport and pins

Management SPI mode 0 uses UI5 (CS_N), UI6 (SCLK), UI7 (MOSI), UO7 (MISO). UI0–4, UO0–6, and UIO0–7 leave 20 protocol pins. The transaction-level model receives protocol pin samples separately and does not simulate ownership of physical management pins. Target one system-clock domain with synchronized management inputs. Start with a 1 MHz management SPI target at 60 MHz system clock and verify the timing budget in RTL.

An SPI transaction is one command byte followed by one 16-bit data word, MSB first. Command bit 7 selects write and bits 6:0 are the word address. On a read, sample the response after command decode. Commit the transaction after all 16 data clocks. Early CS release cancels the transaction. Writes return zero during the data phase. A cancelled frame issues no access event. Only one frame may be in progress.

## Register map

| Address | Access | Fields |
|---|---|---|
| 0x00 | W | Exactly one strobe. RUN 0x01, STOP 0x02, ABORT 0x04, RESET 0x08, APPLY 0x10 |
| 0x01 | R | Bits 0–9 in order: running, bank 1, full-image mode, fault pending, TX empty, TX full, RX empty, RX full, IRQ pending, STOP pending; bit 10 program dirty |
| 0x02 | R/W1C | Sticky faults. 0x01 wait timeout, 0x02 stall timeout, 0x04 abort, 0x08 pin conflict, 0x10 bank boundary, 0x20 illegal instruction |
| 0x03 | R/W | Fault IRQ enable bits 5:0; polled IRQ pending in read-only bit 15 |
| 0x04 | W | Enqueue one 16-bit TX word |
| 0x05 | R | Snapshot RX head and dequeue on completed read |
| 0x06 | R | TX level bits 7:0, RX level bits 15:8 |
| 0x07 | R/W1C | Bit 0 RX_OVERRUN; bit 1 ACCESS_ERROR |
| 0x08–0x0A | R/W shadow | Positive clock divider, WAIT watchdog ticks, stall watchdog ticks; zero watchdog disables |
| 0x10 | R/W shadow | Wrap bottom bits 5:0, wrap top bits 11:6 |
| 0x11 | R/W shadow | Idle PC bits 5:0, full-image selection bit 6 |
| 0x12 | R/W shadow | Side-set base [3:0], count [6:4], optional [7], pindir [8] |
| 0x13 | R/W shadow | Input base [3:0], JMP pin [7:4] |
| 0x14–0x15 | R/W shadow | OUT then SET base [3:0] and count [8:4] |
| 0x16 | R/W shadow | Bits 0–3: IN right shift, OUT right shift, autopush, autopull |
| 0x17 | R/W shadow | Push threshold [4:0], pull threshold [9:5], range 1–16 |
| 0x18–0x1D | R/W shadow | Exclusive claim, open-drain claim, UO idle value, safe UIO OE, safe UIO value, reset UIO OE, respectively |
| 0x40–0x7F | R/W stopped | Program words 0–63; only 0x40–0x5F exists for a physical 32-word device |

Configuration staging and program writes require stopped execution. Program writes edit the single live store and set PROGRAM_DIRTY. APPLY commits a validated shadow configuration, clears dirty and resets datapath/FIFOs. Failed APPLY retains the edited image and previous configuration. RUN while dirty or while STOP is pending sets ACCESS_ERROR. A successful APPLY also clears RX_OVERRUN. RESET keeps the store, dirty state and fault history, clears datapath/FIFOs and overrun, and stays stopped. STOP waits for idle PC with delay zero. ABORT stops immediately. IRQ is polled and excludes RX_OVERRUN. See [integration contract](integration.md).

## FIFO and event ordering

The TX FIFO has a configurable finite depth in the host model. Default is four. RX depth is the engine configuration. Direct Python access to the underlying queues is outside the register interface contract.

An RX read reserves its head word at command decode. An empty or invalid read returns zero and sets ACCESS_ERROR on completion. New engine data does not replace that response. An aborted read leaves the head queued. TX accepts a write only if a slot is free at the beginning of the commit cycle. The engine sees beginning-of-cycle occupancy, then host enqueue/dequeue commits. An engine pop on the commit cycle cannot rescue a host write that saw full TX. A host pop cannot rescue an engine push that saw full RX. With available data and space, concurrent operations retain FIFO order.

ACCESS_ERROR also reports unsupported access or rejected writes. It is sticky until W1C. The host can clear it and retry after checking FIFO or engine status. A new engine fault or overrun event wins over a same-cycle W1C. RX_OVERRUN reports a dropped PUSH NOBLOCK record and does not disable execution.

Run `python model/audit_host.py`. The tests cover cancellation and snapshots, atomic program load, UART recovery and event ordering, and 30,000 host/engine cycles against a separate queue model at seeds 15, 20261218, and 20270118.

## Signed-off RTL limits

- Shadow configuration takes effect on APPLY. A shadow-only edit does not set
  PROGRAM_DIRTY; RUN can still use the previously applied settings.
- STOP waits for the configured idle PC with no active delay. Firmware must
  make that state reachable. Poll STOP pending with a host timeout and use
  ABORT if the program cannot reach idle. ABORT records HOST_ABORT even
  when stopped. RESET or a successful APPLY clears the engine's faulted
  state so it can run again. Write-one-to-clear acknowledges the sticky
  report separately.
- The RTL checks forbidden open-drain drive-high and pin claims. The Python
  pad model also detects external push-pull contention, which the RTL does
  not detect.
- Management SPI is tested at 1 MHz with a 60 MHz system clock. At one 24-bit
  frame per 16-bit word, the ideal payload ceiling at that tested rate is
  about 0.67 Mbit/s before chip-select gaps and polling. No maximum SCLK
  or sustained throughput has been characterized.

## Streaming envelope

The four-word TX FIFO buffers eight bytes. RX buffers four bytes in the
archived layout and sixteen bytes in the eight-word RTL revision. Both use
the same occupancy register. A management frame carries at most 16 payload
bits per 24 clocks.
Ignoring CS gaps and status polling, the ceiling is `2/3 × SCLK` in either
direction. TX writes and RX reads require separate frames and share that budget.

| Management SCLK | Ideal one-direction payload ceiling | Evidence |
| --- | ---: | --- |
| 1 MHz | 0.667 Mbit/s | Nominal functional simulation setting |
| 5 MHz | 3.333 Mbit/s | Calculation at an unverified SCLK |
| 6 MHz | 4.000 Mbit/s | Calculation at an unverified SCLK |

Actual sustained rates are lower. A 10 Mbit/s payload alone would need at
least 15 MHz management SCLK with no overhead, so this upload-and-drain path
does not support Ethernet-class payload streaming at the tested rate.

### Ownership when changing configuration

Clear EVENTS.ACCESS_ERROR by writing 2 to 0x07, then check bit 1 after
each APPLY. A rejected shadow-only update can leave RUN available under
the previous settings. Do not infer acceptance from RUN. STOP, a fault,
and CONTROL.RESET keep ownership. Release the masks with a successful
APPLY or reset the chip. Coordinate open-drain sharing in software, since
pin ownership does not implement I²C arbitration.
