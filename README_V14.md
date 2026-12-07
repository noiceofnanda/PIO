# ISA v1.0 — final model package (v14)

Reference model of a small programmable protocol-engine ISA for the Jane Street protocol-emulator ASIC
competition (Tiny Tapeout, IHP 130 nm). **Behavioural Python model, not RTL.** Start with `ISA_REFERENCE.md`.

```
python3 run_all.py      # 112 tests + both legacy scripts; exit 0 = all green
python3 make_golden.py  # regenerate golden/*.csv ONLY after an intentional model change
```

## What changed since v0.13
| Area | v0.13 | v1.0 (this package) |
|---|---|---|
| Opcode 7 | unimplemented `flag` | `crc step`: reflected CRC unit, programmable polynomial; `mov crc/crcpoly` |
| Program memory | 32 words only (SPI+I2C = 36 words did not fit) | optional 64 words as two bank-local banks; SPI and I2C co-resident, switched by `switch_program` |
| Assembler | hand-set `wrap_top` | `.org`, `.wrap_target`, `.wrap`; cross-bank `jmp` rejected |
| Reset pad state | fabric patched `out_lat`; direct `adapter.reset()` could glitch CS if `out_reset` disagreed | `PadClaim` is the single source; propagated into `Cfg.out_reset/dirs_reset` |
| `uio` push-pull | `dirs` reset to 0, so the pad floated after reset | `uio_oe_reset` (default = `uio_safe_oe`) restored on every restart |
| `validate_cfg` | false alarm for unused default ranges | program-aware by default; `'declared'` keeps the old behaviour |
| Shared `Cfg` objects | silently clobbered | rejected |
| Verification | sweep script lived outside the package | I2C/SPI end-to-end, delay sweep, watchdog floors and golden traces are tests |

## Layout
* **Final:** `pioplus_v14.py`, `cycle_v14.py`, `host_fabric.py`, `protocols.py`, `models.py`, `asm/`, `golden/`,
  `make_golden.py`, `test_final_*.py`, `ISA_REFERENCE.md`, `run_all.py`.
* **Legacy, kept for regression and comparison only:** `pioplus.py`, `pioplus_v03.py`, `pioplus_v07.py`,
  `cycle_v07/08/09.py`, the older `test_*.py`, `run_spi.py`, `run_tests.py`, root-level `*.asm`. When the repo
  is published, replace these with git history.
* `protocols.py`: `spi_master()`, `i2c_master()`, `crc_engine()`, `combined_64()` return Cfg + words + claim.

## What the tests establish
* **CRC unit:** matches two independent references. CRC-16/USB check value 0xB4C8 and CRC-5/USB 0x19, plus 25 random
  messages each, run as a program through the full adapter.
* **I2C:** single-byte register read returns the right value through the fabric at clkdiv 1 and 3, with and without a
  25-cycle clock-stretching slave. No false `PIN_CONFLICT`.
* **SPI:** mode-0 read through the fabric. CS is high from cycle 0 and after abort/fault.
* **Watchdog:** a hung I2C transaction and a full-RX-FIFO SPI stall are detected with no mask and no host flag.
* **64-word image:** I2C (bank 0) then SPI (bank 1) from one 36-word image on one engine.
* **Golden traces:** per-engine-tick `(cycle, pc, out_lat, dirs, sync_in)` for SPI, I2C and CRC, for lock-step comparison with RTL.

## Characterized numbers (this model; not specifications)
| Quantity | Value |
|---|---|
| Max slave MISO clock-to-out delay that still reads correctly (system cycles) | clkdiv 1: none; 2: 2; 3: 5; 4: 8 (= 3·clkdiv − 4, testbench pipeline included) |
| Longest healthy WAIT stall, I2C, clkdiv 1 | 4 ticks (about 20 with a 25-cycle stretch) |
| Watchdog thresholds | 3 ticks false-faults a healthy read at clkdiv 1; 12 catches a 25-cycle stretch; 64 tolerates it |
| Program size | SPI 7 + I2C 29 + CRC demo 12 words |

## Known limits
* No RTL, no synthesis: the area cost of 64 vs 32 words, the CRC unit and the fabric is unknown. Pad delays,
  clock-to-out of real slaves and the real synchronizer are not modelled beyond the 2-flop assumption.
* CRC: reflected only, at most 16 bits. No CRC-32, so no Ethernet FCS. No bit-stuffing or NRZI assist, so no USB or
  10BASE-T program exists; only the CRC building block is demonstrated.
* `wait irq/flag`, inter-engine IRQs and `mov ... status` are not implemented. I2C covers a single-byte read only.
* The model's TX FIFO is unbounded and the host register map/CDC is not specified.
* A fault clears `dirs` and releases `uio`; a `uio` push-pull pin outside `uio_safe_oe` floats after a fault.
* Far jumps (`mov pc`) leaving a bank are not tracked by program-aware pin validation.

## Suggested next steps
1. Synthesize 32 vs 64 words and the CRC unit with the Tiny Tapeout flow to decide the final configuration.
2. Write the RTL engine and drive it with cocotb against `golden/*.csv` (and live against `CycleAdapter.trace`).
3. Build USB low-speed TX on top of `crc step` (software bit-stuffing and NRZI) as the stretch-goal demonstration.
