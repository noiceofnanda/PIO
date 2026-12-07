import sys
from pioplus import *

# ---------------------------------------------------------------- I2C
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

def run_i2c(words, cfg, txwords, ticks, slave, rise=1, clkdiv=30, eng_hook=None):
    eng = Engine(words, cfg); sda, scl = Line(rise), Line(rise)
    q = list(txwords); sda_ev = []; scl_ev = []; rxlog = []
    for t in range(ticks):
        while q and len(eng.tx) < eng.depth: eng.tx.append(q.pop(0))
        pins = (sda.level << 8) | (scl.level << 9)
        eng.step(pins); slave.step(sda.level, scl.level)
        m_sda = bool((eng.dirs >> 8) & 1) and not ((eng.out_lat >> 8) & 1)
        m_scl = bool((eng.dirs >> 9) & 1) and not ((eng.out_lat >> 9) & 1)
        osda, oscl = sda.level, scl.level
        sda.update(m_sda or slave.sda_low); scl.update(m_scl or slave.scl_low)
        if sda.level != osda: sda_ev.append((t + 1, sda.level))
        if scl.level != oscl: scl_ev.append((t + 1, scl.level))
        while eng.rx:
            v = eng.rx.popleft(); rxlog.append((t, v))
            if v == 0xFFFF: eng.tx.clear(); q.clear()   # host flushes leftover words after an error
    return eng, sda_ev, scl_ev, rxlog

def analyze_i2c(sda_ev, scl_ev, tick_us):
    ev = sorted([(t, 'sda', l) for t, l in sda_ev] + [(t, 'scl', l) for t, l in scl_ev], key=lambda e: (e[0], e[1]))
    sda = scl = 1; ls = lc = -10**9; lsr = lcr = lcf = -10**9
    m = dict(tLOW=[], tHIGH=[], tSUDAT=[], tHDDAT=[], tSUSTA=[], tHDSTA=[], tSUSTO=[], tBUF=[], period=[])
    last_stop = None; pend_start = None; last_scl_rise = None
    for t, line, lvl in ev:
        if line == 'scl':
            if lvl == 1:
                if lcf > -10**8: m['tLOW'].append(t - lcf)
                if last_scl_rise is not None: m['period'].append(t - last_scl_rise)
                if ls > -10**8 and ls_when_low: m['tSUDAT'].append(t - ls)
                last_scl_rise = t; lcr = t
            else:
                if lcr > -10**8: m['tHIGH'].append(t - lcr)
                if pend_start is not None: m['tHDSTA'].append(t - pend_start); pend_start = None
                lcf = t
            scl = lvl
        else:
            if scl == 1:
                if lvl == 0:   # START
                    (m['tSUSTA'].append(t - max(lcr, lsr)) if t - max(lcr, lsr) < 10**6 else None); pend_start = t
                    if last_stop is not None: m['tBUF'].append(t - last_stop)
                else:          # STOP
                    m['tSUSTO'].append(t - lcr); last_stop = t
                ls_when_low = False
            else:
                m['tHDDAT'].append(t - lcf); ls_when_low = True
            if lvl == 1: lsr = t
            ls = t; sda = lvl
    return {k: ([min(v) * tick_us] if k != 'period' else [min(v) * tick_us]) if v else [None] for k, v in m.items()}

SPEC = dict(tLOW=4.7, tHIGH=4.0, tSUDAT=0.25, tHDDAT=0.0, tSUSTA=4.7, tHDSTA=4.0, tSUSTO=4.0, tBUF=4.7, period=10.0)

if __name__ == '__main__':
    i2c_cfg = Cfg(sideset_count=1, side_pindir=True, sideset_base=9, out_base=8, set_base=8, in_base=8, jmp_pin=8, wrap_bottom=0)
    words, labels, _ = assemble(open('i2c_read.asm').read(), i2c_cfg)
    i2c_cfg.wrap_top = labels['next'] - 1
    TICK = 30 / 60.0   # us at CLKDIV=30, 60 MHz
    regs = {0x00: 0x5A, 0x2A: 0xC3, 0x2B: 0x11}
    def txn(a, r): return [(a << 1) << 8, r << 8, ((a << 1) | 1) << 8]
    ok_all = True
    scen = [
        ('read 0x50 reg 0x2A', txn(0x50, 0x2A), 0, 900, [0xC3]),
        ('same, slave stretches 25 ticks (12.5us) after every ACK clock', txn(0x50, 0x2A), 25, 1400, [0xC3]),
        ('two back-to-back reads (reg 0x2A then 0x00)', txn(0x50, 0x2A) + txn(0x50, 0x00), 0, 1800, [0xC3, 0x5A]),
        ('address NACK (no device at 0x51)', txn(0x51, 0x2A), 0, 400, [0xFFFF]),
        ('register NACK (reg 0xFF invalid)', txn(0x50, 0xFF), 0, 600, [0xFFFF]),
    ]
    for name, tx, st, ticks, expect in scen:
        slave = I2CSlave(0x50, regs, stretch=st)
        eng, se, ce, rx = run_i2c(words, i2c_cfg, tx, ticks, slave)
        got = [v for _, v in rx]
        res = analyze_i2c(se, ce, TICK)
        bad = []
        for k, lim in SPEC.items():
            v = res[k][0]
            if v is None: continue
            if v < lim: bad.append(f'{k}={v:.2f}us<{lim}')
        status = 'PASS' if got == expect and not bad else 'FAIL'
        ok_all &= status == 'PASS'
        print(f'[{status}] {name}\n   rx={[hex(v) for v in got]} slave_log={" ".join(slave.log)}')
        print('   min timing (us): ' + ', '.join(f'{k}={res[k][0]:.2f}' for k in SPEC if res[k][0] is not None) + (f'   VIOLATIONS: {bad}' if bad else ''))
        if rx: print(f'   first result word at {rx[0][0] * TICK:.0f} us')
    print('ALL I2C PASS' if ok_all else 'I2C FAILURES')
