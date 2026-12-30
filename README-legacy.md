# PIO-plus

> Historical single-engine overview. See [V2](README.md) for the current design.

## About

PIO-plus is a programmable I/O engine for the Jane Street Tiny Tapeout
Protocol Emulator ASIC Competition. A host loads a program over SPI, then the
engine drives and samples pins on its own. The chip has a 16-bit datapath,
64 writable instruction words, a four-word TX FIFO, an eight-word RX FIFO,
open-drain pin control, and a programmable CRC unit.

The 8 × 4 IHP CMOS5L layout meets extracted timing at 60 MHz and passed
direct GDS LVS, routed functional simulation, and all ten local prechecks.
The official hosted `ttihp27a` workflow passed on commit `497c2fb` and
verified that the packaged GDS, LEF, and netlist match the committed files.
[Passing Tiny Tapeout precheck](https://github.com/noiceofnanda/PIO/actions/runs/48967813616)

[Project showcase and 3D layout](https://noiceofnanda.github.io/PIO/)
· [SPI, UART, I²C, and USB waveforms](https://noiceofnanda.github.io/PIO/#waveforms)

![PIO-plus routed layout](layout/layout.png)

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
| [`layout/`](layout/) | GDS, LEF, routed netlist, checksums, and signoff evidence |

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

## License

PIO-plus project materials are licensed under the [Apache License 2.0](LICENSE).
Third-party tools, libraries, and process design kit materials retain their
respective licenses.
