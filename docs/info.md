# PIO-plus

## How it works

PIO-plus runs reloadable programs on two cycle-timed 16-bit engines with 64
instruction words, four TX words and eight RX words. An external controller
loads programs and configuration over mode-0 management SPI. The engine then
drives, releases or samples protocol pins under program control.

## How to test

After releasing reset with the project enabled, wait at least 64 system
clocks for the program memory scrub. Use a 60 MHz system clock and start
with 1 MHz management SPI. Load the program and stage its configuration,
issue APPLY, queue any required TX data, then issue RUN. The management
frame consists of one command byte and one 16-bit data word, MSB first.
See the [register map](host.md) and [replay guide](ps2.md).

For simulation, run `python rtl/run_rtl.py --switch-demo` from the project
root. It checks a mode-0 SPI transfer, stops the engine, and loads and tests
a PS/2 receiver without a second reset.

## External hardware

Use a controller capable of management SPI and connect a common ground.
I2C needs external SDA/SCL pull-ups. Use board-compatible signal levels
and external level translation where required by the peripheral. The USB
TX examples verify digital pin waveforms in simulation.

| Pins | Function |
| --- | --- |
| UI0–UI4 | Programmable protocol inputs |
| UI5 | Management SPI CS_N |
| UI6 | Management SPI SCLK |
| UI7 | Management SPI MOSI |
| UO0–UO6 | Programmable protocol outputs |
| UO7 | Management SPI MISO |
| UIO0–UIO7 | Programmable bidirectional pins |
| `clk`, `rst_n` | System clock and active-low reset |
