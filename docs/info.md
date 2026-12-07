# PIO-plus v15

PIO-plus runs reloadable, cycle-timed programs for digital protocols. An
external controller loads instructions and configuration over mode-0 SPI
using UI5 as CS_N, UI6 as SCLK, UI7 as MOSI, and UO7 as MISO. The example
programs under `asm/` include SPI, I2C, UART, and WS2812.

The remaining dedicated pins and the eight bidirectional pins are available
to protocol programs. I2C requires external pull-ups. See
[the RTL guide](https://github.com/TinyTapeout/ttihp-verilog-template) for the
Tiny Tapeout project structure. The project root includes the v15 ISA and
management register specifications.
