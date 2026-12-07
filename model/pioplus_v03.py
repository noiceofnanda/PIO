"""ISA v0.3 experimental extensions. Engine.tick semantics inherited from v0.2.
CycleAdapter advances a PIO engine only on divider edges and synchronizes pad inputs.
This is a software behavioral model, not an RTL simulator or electrical pad model.
"""
from pioplus import Engine, Cfg, W, MASK

class CycleAdapter:
    def __init__(self, words, cfg, clkdiv=1, fifo_depth=2, wait_timeout_ticks=None, stall_timeout_ticks=None):
        self.engine = Engine(words, cfg, fifo_depth=fifo_depth)
        self.clkdiv = max(1, clkdiv)
        self.phase = 0
        self.ff1 = self.ff2 = 0
        self.cycles = 0
        self.wait_timeout_ticks = wait_timeout_ticks
        self.wait_age = 0
        self.stall_timeout_ticks = stall_timeout_ticks
        self.stall_age = 0
        self.fault = None
        self.enabled = True
        self.trace = []

    def set_clkdiv(self, value):
        self.clkdiv = max(1, value)
        self.phase = 0

    def reset(self):
        mem = self.engine.mem[:]
        cfg = self.engine.cfg
        depth = self.engine.depth
        self.engine = Engine(mem, cfg, fifo_depth=depth)
        self.phase = self.ff1 = self.ff2 = self.cycles = self.wait_age = self.stall_age = 0
        self.fault = None
        self.enabled = True
        self.trace = []

    @property
    def status(self):
        """Software-facing status snapshot; not a finalized host register map."""
        return {"enabled": self.enabled, "fault": self.fault,
                "wait_age": self.wait_age, "stall_age": self.stall_age,
                "tx_level": len(self.engine.tx), "rx_level": len(self.engine.rx)}

    def abort(self):
        self.enabled = False
        self.fault = 'HOST_ABORT'
        self.engine.dirs = 0

    def cycle(self, pad_inputs):
        """At rising clk: engine sees OLD ff2; synchronizer samples pad.
        The engine executes on every clkdiv-th cycle, starting at cycle clkdiv.
        """
        self.cycles += 1
        old_ff1, old_ff2 = self.ff1, self.ff2
        self.ff1 = pad_inputs & 0xFFFF
        self.ff2 = old_ff1
        if not self.enabled: return False
        self.phase += 1
        if self.phase != self.clkdiv: return False
        self.phase = 0
        e = self.engine
        pc = e.pc
        is_wait = (e.mem[pc] >> 13) == 1 and e.delay == 0
        e.step(old_ff2)
        stalled = e.pc == pc and e.in_prog and e.delay == 0
        self.stall_age = self.stall_age + 1 if stalled else 0
        if is_wait and stalled:
            self.wait_age += 1
            if self.wait_timeout_ticks is not None and self.wait_age >= self.wait_timeout_ticks:
                self.fault = 'WAIT_TIMEOUT'
                self.enabled = False
                e.dirs = 0
        else:
            self.wait_age = 0
        if self.enabled and self.stall_timeout_ticks is not None and self.stall_age >= self.stall_timeout_ticks:
            self.fault = "STALL_TIMEOUT"
            self.enabled = False
            e.dirs = 0
        self.trace.append((self.cycles, e.pc, e.out_lat, e.dirs, old_ff2))
        return True
