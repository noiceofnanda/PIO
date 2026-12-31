> Historical V1 documentation. For PIO-plus Optimized use the [dual-engine guide](eco10.md) and [repository overview](../README.md).

# v15 integration closure

The Python host model now uses one live program store and a shadow configuration. Writing program memory requires stopped execution and sets PROGRAM_DIRTY. RUN rejects a dirty image. Successful APPLY validates the configuration and claim, clears dirty, resets the datapath and FIFOs, and stays stopped. A failed APPLY preserves the edited image and prior live configuration. RESET preserves the program and dirty flag. Power loss requires reloading the program.

STOP is now a request. It completes at the configured idle PC with no outstanding instruction delay; an idle instruction may already be stalled there. Firmware must designate a wire-safe idle point. ABORT stops immediately; RESET cancels STOP and leaves the engine stopped. No host transaction-active bit is required for this host interface. STATUS bit 9 is STOP_PENDING and bit 10 is PROGRAM_DIRTY. A rejected RUN sets ACCESS_ERROR.

The engine's management input positions UI5–7 read zero. UO7 is reserved exclusively for physical management MISO; the model does not produce the physical SPI waveform. APPLY rejects that output in a protocol claim. The executable model checks every pin instruction at issue or retirement as appropriate, suppresses writes to unclaimed configured pin ranges, and reports PIN_CONFLICT. Existing open-drain and pad-conflict rules still apply. A complete-image pin scan remains available as software lint, while register APPLY checks ranges and claims without scanning the image. RTL must also hard-route MISO and enforce claims at the pad boundary.

## Normative instruction details

- A successful PULL copies the 16-bit word into OSR and resets consumption to zero. OUT checks the old consumption against the pull threshold. If the threshold is reached, it refills before extracting bits, or stalls without shifting when TX is empty. Right OUT takes the least-significant N bits, right-shifts OSR and zero-extends the result. Left OUT takes the most-significant N bits, left-shifts OSR with zero fill and produces the same low-aligned, zero-extended result. An automatic refill replaces the remaining old OSR bits.
- IN first checks whether the old count plus N will reach the autopush threshold. A full FIFO on a triggering IN stalls before sampling. A successful triggering IN queues the complete post-shift ISR, then clears it and its count. Bits above the threshold are part of that word; there is no remainder carried to the next word. Counts saturate at 16.
- SET PINDIRS uses the SET base/count, just as SET PINS does for values. It updates the addressed direction bits together on retirement. Only UIO has physical output enable.
- MOV PC takes the low five or six bits of the transformed result on 32- or 64-word hardware. OUT PC applies the same mask to the extracted value. Banked mode checks the resulting target before committing instruction effects.
- The first armed stalled engine tick counts as one. A retirement or a delay tick resets the ages. In the default idle-PC policy, a stall at idle PC is exempt unless qualified by the active-transaction or watched-low condition. Register-driven firmware uses idle PC; the raw adapter can also be qualified directly. If both watchdog limits expire together, WAIT_TIMEOUT wins.
- A far jump to bank 0 can use SET X, target and MOV PC, X. For bank 1 use SET X, 63-target and MOV PC, ~X. Both take two engine ticks without delay and clobber X.

## Host-driven evidence

Run python audit_protocol_host.py for SPI, I²C, UART, WS2812, and USB. I²C verifies all three target NACKs and successful retries using TX=4/RX=2, then TX=2/RX=2 with additional words committed at 1,440-cycle intervals. The test records stall ages. This is a nominal management service schedule, not an electrical I²C timing claim or a complete host latency model. The selected baseline is TX=4/RX=2.

WS2812 is an 18-word, single-pixel waveform demonstration. Its dedicated PULL at idle PC 0 is reached only between pixels, after the latch delay. Queue all three words before RUN. The host tests request STOP mid-pixel, during the latch interval, and at the waiting PULL. Verify the low latch interval with the exact LED variant before hardware use. The independent USB archive is included under `model/usb_review/`. Its 54-word full-image program sends two-word, fixed-length token and zero-length data waveforms with host-supplied CRC. Tests include early graceful STOP and repeated submission. There is no USB payload streaming, RX, turnaround, or electrical compliance claim.

Remaining hardware evidence includes physical management SPI, CDC, pad skew, synthesis, routed timing, area, and gate-level checks. In particular, measure 32 versus 64 words, CRC, runtime pad enforcement and precise bank-fault commit gating when RTL exists.
