# PIO-plus

## About

PIO-plus is a programmable I/O engine for the Jane Street Tiny Tapeout
Protocol Emulator ASIC Competition. A host loads a program over SPI, then the
engine drives and samples pins on its own. The chip has a 16-bit datapath,
64 writable instruction words, TX and RX FIFOs, open-drain pin control and a
programmable CRC unit.

The archived 8x4 IHP CMOS5L layout with two RX entries meets extracted timing
at 60 MHz and passed LVS, functional gate simulation, and local and GitHub
Tiny Tapeout precheck. The eight-entry RX layout passed local precheck,
direct GDS LVS, extracted timing at 60 MHz, and routed gate simulation.
Its official hosted precheck is pending.
[Passing GitHub run](https://github.com/noise-of-nanda/pio-plus/actions/runs/47795502149)

[Project showcase and 3D layout](https://noise-of-nanda.github.io/pio-plus/)

![PIO-plus routed layout](artifacts/wire500-cap370/layout.png)

## Repository map

| Path | Contents |
| --- | --- |
| [`src/`](src/) | Synthesizable RTL and Tiny Tapeout configuration |
| [`model/`](model/) | Python assembler, reference model and behavioral regression |
| [`model/asm/`](model/asm/) | SPI, I2C, UART, WS2812 and CRC example programs |
| [`rtl/`](rtl/) | Icarus runner and Verilog testbenches |
| [`test/`](test/) | Tiny Tapeout gate-test entry point |
| [`docs/`](docs/) | User documentation, signoff evidence and design history |
| [`scripts/`](scripts/) | Local physical build and signoff helpers |
| [`artifacts/wire500-cap370/`](artifacts/wire500-cap370/) | Verified layout, netlist, checksums and reports |
| [`artifacts/rx-fifo/`](artifacts/rx-fifo/) | Eight-entry RX layout and local signoff evidence |

## Start here

- [Architecture, assembly and board bring-up](docs/submission.md)
- [Instruction set](docs/isa.md) and [host register map](docs/host.md)
- [RTL setup](docs/rtl.md) and [physical results](docs/physical.md)
- [USB low-speed TX model review](model/usb_review/README.md)
- [PS/2 receive demo](docs/ps2.md)
- [MicroPython board bring-up](drivers/README.md)

Run the behavioral regression with Python 3 and the RTL regression with
Icarus Verilog installed:

```sh
python model/verify.py
python rtl/run_rtl.py
```

The routed gate test covers UART TX and RX overrun recovery, SPI, I2C, I2C
NACK, CRC, management behavior and two USB low-speed transmit packets,
including an IN token that requires bit stuffing. WS2812 coverage is at
Python-model level.

The [I²C write demo](model/asm/i2c_write.asm) can use the existing GDS.
Assemble it with `i2c_master(write=True)` from `model/protocols.py`. Connect
SDA to `uio[0]` and SCL to `uio[1]`, with external pull-ups on both lines.
Preload the address with the write bit, register, and data as three TX words,
each byte in bits 15–8. For example, writing `0xC3` to register `0x2A` on
target `0x50` uses `0xA000`, `0x2A00`, and `0xC300`. After STOP, the RX
word is `0x0000` on success or `0xFFFF` on NACK. The transfer and address-NACK
fixtures pass in RTL and routed functional gate simulation. Run them with
`python rtl/run_rtl.py --i2c-write-only`.
