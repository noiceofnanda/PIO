"""MicroPython bring-up driver for the Tiny Tapeout DemoBoard SDK."""


class PioPlus:
    CS = 1 << 5
    SCLK = 1 << 6
    MOSI = 1 << 7
    MISO = 1 << 7

    def __init__(self, board, half_period_us=2):
        from time import sleep_us

        if half_period_us < 1:
            raise ValueError('Specify a positive whole-microsecond half period')
        self.board = board
        self.pause = sleep_us
        self.half_period_us = half_period_us
        self.inputs = int(board.ui_in.value) & 0x1f
        self._drive(self.CS)

    def _drive(self, pins):
        self.board.ui_in.value = self.inputs | pins

    def _wait(self):
        self.pause(self.half_period_us)

    def _exchange(self, frame):
        received = 0
        self.inputs = int(self.board.ui_in.value) & 0x1f
        self._drive(0)
        self._wait()
        try:
            for bit in range(23, -1, -1):
                mosi = self.MOSI if frame & (1 << bit) else 0
                self._drive(mosi)
                self._wait()
                self._drive(mosi | self.SCLK)
                self._wait()
                received = (received << 1) | bool(int(self.board.uo_out.value) & self.MISO)
                self._drive(mosi)
        finally:
            # Leave time for the synchronized final SCLK edge before CS rises.
            self._wait()
            self._drive(self.CS)
            self._wait()
        return received & 0xffff

    def read(self, address):
        if not 0 <= address < 0x80:
            raise ValueError('Register address out of range')
        return self._exchange(address << 16)

    def write(self, address, value):
        if not 0 <= address < 0x80 or not 0 <= value <= 0xffff:
            raise ValueError('Register address or value out of range')
        self._exchange(((0x80 | address) << 16) | value)

    def load(self, words, config, offset=0):
        """Load a stopped 64-word device and APPLY; TX FIFO writes follow APPLY."""
        words = tuple(words)
        config = tuple(config)
        if not words or not 0 <= offset <= 64 - len(words):
            raise ValueError('Program does not fit the 64-word image')
        if any(not 0 <= word <= 0xffff for word in words):
            raise ValueError('Program word out of range')
        if any(not (8 <= addr <= 10 or 0x10 <= addr <= 0x1d)
               or not 0 <= value <= 0xffff for addr, value in config):
            raise ValueError('Invalid shadow register write')
        if self.read(1) & 0x0201:
            raise RuntimeError('Stop the engine before loading')
        self.write(7, 2)  # Clear the previous ACCESS_ERROR before checking this load.
        for index, word in enumerate(words, offset):
            self.write(0x40 + index, word)
        for address, value in config:
            self.write(address, value)
        self.write(0, 0x10)
        if self.read(7) & 2 or self.read(1) & 0x0400:
            raise RuntimeError('PIO-plus rejected the load or APPLY')
