"""ISA v1.0 (package v14) system-clock adapter: 2-flop input synchronizer, clock divider,
idle-PC watchdog, host-qualified transaction state and switch_program().
CycleAdapter advances a PIO engine only on divider edges and synchronizes pad inputs.
This is a software behavioral model, not an RTL simulator or electrical pad model.
"""
from pioplus_v14 import Engine, Cfg, W, MASK

class CycleAdapter:
    def __init__(self, words, cfg, clkdiv=1, fifo_depth=2, wait_timeout_ticks=None, stall_timeout_ticks=None, watch_low_mask=0, idle_pull_exempt=True, watchdog_policy="idle_pc", idle_pc=None):
        if watchdog_policy not in ("idle_pc", "hybrid", "transaction", "legacy_hold", "strict"):
            raise ValueError("watchdog_policy must be idle_pc, hybrid, transaction, legacy_hold, or strict")
        self.watchdog_policy = watchdog_policy
        self._idle_pc_auto = idle_pc is None
        self.idle_pc = cfg.wrap_bottom if idle_pc is None else idle_pc
        if not (0 <= self.idle_pc < cfg.mem_words):
            raise ValueError("idle_pc must address program memory")
        self.transaction_active = False
        self.engine = Engine(words, cfg, fifo_depth=fifo_depth)
        self.clkdiv = max(1, clkdiv)
        self.phase = 0
        self.ff1 = self.ff2 = 0
        self.cycles = 0
        self.wait_timeout_ticks = wait_timeout_ticks
        self.wait_age = 0
        self.stall_timeout_ticks = stall_timeout_ticks
        self.stall_age = 0
        if watchdog_policy == "hybrid" and not (watch_low_mask & 0xFFFF):
            raise ValueError("hybrid watchdog requires nonzero watch_low_mask (e.g. I2C SCL)")
        self.watch_low_mask = watch_low_mask & 0xFFFF
        self.idle_pull_exempt = idle_pull_exempt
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
        self.transaction_active = False

    def switch_program(self, cfg, idle_pc=None):
        """Re-target the engine at another resident program (e.g. SPI in bank 1 instead of I2C
        in bank 0): keeps the memory image and FIFO depth, installs a new Cfg, restarts at
        cfg.wrap_bottom, clears FIFOs/registers/trace.  idle_pc defaults to cfg.wrap_bottom.
        Pad-level reset values come from cfg.out_reset / cfg.dirs_reset; use
        HostFabric.switch_program() to have those derived from the pad claim."""
        mem = self.engine.mem[:]; depth = self.engine.depth
        if cfg.mem_words != self.engine.n:
            raise ValueError("cannot change memory size when switching program")
        self.engine = Engine(mem, cfg, fifo_depth=depth)
        self._idle_pc_auto = idle_pc is None
        self.idle_pc = cfg.wrap_bottom if idle_pc is None else idle_pc
        if not (0 <= self.idle_pc < cfg.mem_words):
            raise ValueError("idle_pc must address program memory")
        self.phase = self.ff1 = self.ff2 = self.cycles = self.wait_age = self.stall_age = 0
        self.fault = None; self.enabled = True; self.trace = []; self.transaction_active = False

    def set_transaction_active(self, active):
        """Host-qualified state. Host MUST assert before the first bus-active tick."""
        if active and not self.enabled:
            raise RuntimeError("cannot start a transaction while engine is disabled")
        self.transaction_active = bool(active)

    @property
    def status(self):
        """Software-facing status snapshot; not a finalized host register map."""
        return {"enabled": self.enabled, "fault": self.fault,
                "transaction_active": self.transaction_active, "watchdog_policy": self.watchdog_policy,
                "wait_age": self.wait_age, "stall_age": self.stall_age, "idle_pc": self.idle_pc,
                "tx_level": len(self.engine.tx), "rx_level": len(self.engine.rx)}

    def abort(self):
        self.enabled = False
        self.fault = 'HOST_ABORT'
        self.engine.dirs = 0
        self.transaction_active = False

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
        # The hybrid watchdog counts any stall while the host says active,
        # OR while a watched open-drain output is physically commanded low.
        # Idle stalls of ANY opcode are exempt if both conditions are false.
        ins = e.mem[pc]
        blocking_pull = ((ins >> 13) == 4 and bool(ins & 0x80) and bool(ins & 0x20))
        watched_low = bool((e.dirs & ~e.out_lat) & self.watch_low_mask)
        if self.watchdog_policy == "idle_pc":
            # Only the declared idle instruction can stall indefinitely.
            # The optional low-line guard catches misdeclared idle while
            # the engine actively holds a watched open-drain line low.
            watchdog_armed = self.transaction_active or watched_low or pc != self.idle_pc
            idle_hold = stalled and not watchdog_armed
        elif self.watchdog_policy == "hybrid":
            watchdog_armed = self.transaction_active or watched_low
            idle_hold = stalled and not watchdog_armed
        elif self.watchdog_policy == "transaction":
            idle_hold = stalled and blocking_pull and not self.transaction_active
            watchdog_armed = True
        elif self.watchdog_policy == "legacy_hold":
            idle_hold = (stalled and self.idle_pull_exempt and bool(self.watch_low_mask)
                         and blocking_pull and not watched_low)
            watchdog_armed = True
        else:
            idle_hold = False
            watchdog_armed = True
        self.stall_age = self.stall_age + 1 if stalled and not idle_hold else 0
        # WAIT timeout is also transaction/hold-qualified in hybrid mode.
        if is_wait and stalled and watchdog_armed:
            self.wait_age += 1
            if self.wait_timeout_ticks is not None and self.wait_age >= self.wait_timeout_ticks:
                self.fault = 'WAIT_TIMEOUT'
                self.enabled = False
                e.dirs = 0
                self.transaction_active = False
        else:
            self.wait_age = 0
        if self.enabled and self.stall_timeout_ticks is not None and self.stall_age >= self.stall_timeout_ticks:
            self.fault = "STALL_TIMEOUT"
            self.enabled = False
            e.dirs = 0
            self.transaction_active = False
        self.trace.append((self.cycles, e.pc, e.out_lat, e.dirs, old_ff2))
        return True
