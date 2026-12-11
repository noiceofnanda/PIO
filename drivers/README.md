# Tiny Tapeout board bring-up

Copy `pio_plus.py` onto a board running the Tiny Tapeout MicroPython SDK.
Select PIO-plus in the shuttle mux and use the SDK mode that drives the
dedicated inputs. Disconnect anything else that drives those inputs. The
driver uses the SDK's `ui_in.value` and `uo_out.value` ports and keeps the
other five dedicated input bits at their current SDK values.

The [competition board guidance](https://tinytapeout.com/competitions/jane-street-tt-protocol-emulator/#pins-speed-and-the-board)
confirms that the RP2350 can supply a 60 MHz project clock. The following
starts that clock and checks a control register after reset:

```python
from time import sleep_us
from pio_plus import PioPlus

# tt is the DemoBoard instance. Select the project in the mux first.
host = PioPlus(tt)
tt.clock_project_PWM(60_000_000)
tt.reset_project(True)
sleep_us(10)
tt.reset_project(False)
sleep_us(10)  # More than the 64 system clocks required to scrub the program.
assert host.read(6) == 0  # Both FIFOs should be empty.
```

Pass assembled instructions and shadow register pairs to
`host.load(words, config)`. It loads at address zero by default and issues
APPLY. Then write payload words to `0x04` and write `1` to `0x00` to RUN.
Read `0x06` for FIFO occupancy and read `0x05` only when RX is nonempty.
See the [host register map](../docs/host.md) and the fixture generator in
[`rtl/run_rtl.py`](../rtl/run_rtl.py) for example configurations.

This is a bring-up driver. Its default bit periods include at least four
microseconds of explicit delay plus Python overhead. The actual board speed
and electrical behavior have not been measured with this driver.
