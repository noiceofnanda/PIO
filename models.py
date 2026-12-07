"""Bus/slave models and end-to-end runners used by the final regression tests (not RTL).
Line and I2CSlave are copied unchanged from the legacy harness (run_tests.py) so that the
final tests do not depend on the legacy engine."""
from cycle_v14 import CycleAdapter
from host_fabric import HostFabric
import protocols

class Line:
    def __init__(s, rise): s.level = 1; s.rel = 0; s.rise = rise
    def update(s, pulled):
        if pulled: s.level = 0; s.rel = 0
        elif s.level == 0:
            s.rel += 1
            if s.rel > s.rise: s.level = 1

class I2CSlave:
    def __init__(s, addr, regs, stretch=0):
        s.addr, s.regs, s.stretch = addr, regs, stretch
        s.phase = 'idle'; s.sda_low = False; s.hold = 0; s.prev = (1, 1); s.log = []; s.ptr = 0
    @property
    def scl_low(s): return s.hold > 0
    def _bit(s, i): return (s.cur >> i) & 1
    def step(s, sda, scl):
        psda, pscl = s.prev; s.prev = (sda, scl)
        if s.hold > 0: s.hold -= 1
        start = pscl and scl and psda and not sda
        stop = pscl and scl and (not psda) and sda
        rise = (not pscl) and scl; fall = pscl and (not scl)
        if start:
            s.phase = 'rx'; s.kind = 'addr'; s.bits = 0; s.sh = 0; s.sda_low = False; s.log.append('S'); return
        if stop:
            s.phase = 'idle'; s.sda_low = False; s.log.append('P'); return
        if s.phase == 'rx':
            if rise: s.sh = (s.sh << 1) | sda; s.bits += 1
            if fall and s.bits == 8:
                b = s.sh; s.log.append(f'{s.kind}:{b:02X}')
                if s.kind == 'addr': ok = (b >> 1) == s.addr; s.rw = b & 1
                else: ok = b in s.regs; s.ptr = b if ok else s.ptr
                s.ok = ok; s.sda_low = ok; s.phase = 'ackout'
        elif s.phase == 'ackout':
            if fall:
                s.hold = s.stretch
                if not s.ok: s.phase = 'wait'; s.sda_low = False
                elif s.kind == 'addr' and s.rw: s._load()
                else: s.sda_low = False; s.phase = 'rx'; s.kind = 'reg'; s.bits = 0; s.sh = 0
        elif s.phase == 'tx':
            if fall:
                if s.i > 0: s.i -= 1; s.sda_low = not s._bit(s.i)
                else: s.sda_low = False; s.phase = 'ackin'
        elif s.phase == 'ackin':
            if rise: s.macK = (sda == 0); s.log.append('ACK' if s.macK else 'NACK')
            if fall:
                s.hold = s.stretch
                if s.macK: s.ptr += 1; s._load()
                else: s.phase = 'wait'
    def _load(s):
        s.cur = s.regs.get(s.ptr, 0xFF); s.i = 7; s.phase = 'tx'; s.sda_low = not s._bit(7)


class SpiSlaveMode0:
    """SPI mode-0 register-read slave: ignores the 8 command bits, then shifts `data` out MSB first.
    MISO changes `delay` system cycles after each SCK falling edge (clock-to-out model)."""
    def __init__(self, data, delay=0):
        self.data, self.d = data, delay; self.pcs = 1; self.psck = 0; self.n = 0; self.q = []; self.cur = 0
    def step(self, cyc, cs, sck):
        if cs == 0 and self.pcs == 1: self.n = 0; self.q = []
        rise = cs == 0 and sck and not self.psck
        fall = cs == 0 and (not sck) and self.psck
        if rise: self.n += 1
        if fall and 8 <= self.n < 16: self.q.append((cyc + self.d, (self.data >> (7 - (self.n - 8))) & 1))
        self.pcs, self.psck = cs, sck
        while self.q and self.q[0][0] <= cyc: self.cur = self.q.pop(0)[1]
        return self.cur if cs == 0 else 0


def run_i2c_read(clkdiv=1, stretch=0, cycles=6000, txwords=(0xA000, 0x2A00, 0xA100), regs=None,
                 adapter_kw=None, stop_on_rx=False, adapter=None, fabric=None):
    """Full register read through CycleAdapter + HostFabric (open-drain claim, pull-ups, slave).
    Pass adapter/fabric to reuse an existing pair (e.g. after switch_program)."""
    if adapter is None:
        cfg, words, labels, claim = protocols.i2c_master()
        a = CycleAdapter(words, cfg, clkdiv=clkdiv, **(adapter_kw or {}))
        f = HostFabric([a], [claim], validate_cfg=True)
    else:
        a, f = adapter, fabric
    sl = I2CSlave(0x50, regs or {0x00: 0x5A, 0x2A: 0xC3}, stretch=stretch)
    a.engine.tx.extend(txwords)
    rx = []; max_stall = max_wait = 0
    for _ in range(cycles):
        ext = (int(sl.sda_low) << 8) | (int(sl.scl_low) << 9)
        uo, uio, oe = f.cycle(uio_inputs=0xFF, external_low=ext)
        lvl = ((0xFF & ~oe) | (uio & oe)) & ~((ext >> 8) & 0xFF)
        sl.step(lvl & 1, (lvl >> 1) & 1)
        max_stall = max(max_stall, a.stall_age); max_wait = max(max_wait, a.wait_age)
        while a.engine.rx: rx.append(a.engine.rx.popleft())
        if f.fault_bits[0] or (stop_on_rx and rx): break
    return dict(rx=rx, fault_bits=f.fault_bits[0], adapter=a, fabric=f, max_stall=max_stall,
                max_wait=max_wait, log=sl.log)


def run_spi_read(clkdiv=3, delay=0, data=0xA7, cmd=0x8F, cycles=3000, adapter_kw=None,
                 adapter=None, fabric=None):
    """One 16-bit SPI frame through CycleAdapter + HostFabric with a delayed-MISO slave.
    Returns (rx_word_or_None, cs_low_at_cycle0, adapter, fabric)."""
    if adapter is None:
        cfg, words, labels, claim = protocols.spi_master()
        a = CycleAdapter(words, cfg, clkdiv=clkdiv, **(adapter_kw or {}))
        f = HostFabric([a], [claim], validate_cfg=True)
    else:
        a, f = adapter, fabric
    a.engine.tx.append(cmd << 8); sl = SpiSlaveMode0(data, delay); miso = 0; cs0 = None
    for c in range(cycles):
        uo, _, _ = f.cycle(ui_inputs=miso)
        if c == 0: cs0 = not (uo & 1)
        miso = sl.step(c, uo & 1, (uo >> 1) & 1)
        if a.engine.rx: return a.engine.rx[0], cs0, a, f
    return None, cs0, a, f
