from pioplus import *

class SPISlave:   # mode 0
    def __init__(s, regs): s.regs = regs; s.prev = (1, 0, 0); s.miso = 0; s.n = 0; s.sh = 0; s.out = 0; s.log = []
    def step(s, cs, sck, mosi):
        pcs, psck, _ = s.prev; s.prev = (cs, sck, mosi)
        if pcs and not cs: s.n = 0; s.sh = 0; s.out = 0; s.miso = 0; s.log.append('CS_LOW')
        if cs: s.miso = 0; return
        if (not psck) and sck:
            s.sh = ((s.sh << 1) | mosi) & 0xFF; s.n += 1
            if s.n == 8:
                cmd = s.sh; s.log.append(f'cmd:{cmd:02X}'); s.out = s.regs.get(cmd & 0x7F, 0) if cmd & 0x80 else 0
        if psck and not sck:
            k = s.n   # index of next clock
            s.miso = 0 if k < 8 or k > 15 else (s.out >> (15 - k)) & 1

def run_spi(words, cfg, txwords, ticks):
    eng = Engine(words, cfg); eng.out_lat = 1; sl = SPISlave(REGS)
    q = list(txwords); ev = []; rx = []; prev = None
    for t in range(ticks):
        while q and len(eng.tx) < eng.depth: eng.tx.append(q.pop(0))
        cs, sck, mosi = eng.out_lat & 1, (eng.out_lat >> 1) & 1, (eng.out_lat >> 2) & 1
        eng.step(sl.miso)           # engine sees the pad state registered at the end of the previous tick
        sl.step(cs, sck, mosi)      # slave sees the same pad state, reacts, output visible next tick
        cur = (eng.out_lat & 7)
        if cur != prev: ev.append((t + 1, cur & 1, (cur >> 1) & 1, (cur >> 2) & 1)); prev = cur
        while eng.rx: rx.append((t, eng.rx.popleft()))
    return eng, ev, rx, sl

REGS = {0x0F: 0xA7, 0x10: 0x3C}
if __name__ == '__main__':
    cfg = Cfg(sideset_count=2, sideset_base=0, out_base=2, in_base=0)
    words, labels, items = assemble(open('spi_read.asm').read(), cfg)
    cfg.wrap_top = len(words) - 1
    TICK_NS = 2 / 60e6 * 1e9
    tx = [0x8F << 8, 0x90 << 8, 0x0F << 8]   # read 0x0F, read 0x10, write-cmd (no read bit) -> data 0
    eng, ev, rx, sl = run_spi(words, cfg, tx, 400)
    got = [v & 0xFF for _, v in rx]; exp = [0xA7, 0x3C, 0x00]
    print(('PASS' if got == exp else 'FAIL'), 'rx words:', [hex(v) for _, v in rx], 'slave:', ' '.join(sl.log))
    # reconstruct per-line edge lists from the event stream
    def edges(idx):
        out = []; last = None
        for e in ev:
            v = e[idx]
            if v != last: out.append((e[0], v)); last = v
        return out
    cs, sck, mo = edges(1), edges(2), edges(3)
    cs_f = [t for t, v in cs if v == 0]; cs_r = [t for t, v in cs if v == 1][1:] if cs[0][1] == 1 and cs[0][0] <= 1 else [t for t, v in cs if v == 1]
    sck_r = [t for t, v in sck if v == 1]; sck_f = [t for t, v in sck if v == 0]
    hi = sorted(f - r for r in sck_r for f in sck_f if f > r and not any(r < x < f for x in sck_f))
    lo = sorted(r - f for f in sck_f for r in sck_r if r > f and not any(f < x < r for x in sck_r))
    per = sorted(b - a for a, b in zip(sck_r, sck_r[1:]))
    t0 = cs_f[0]; t1 = [x for x in cs_r if x > t0][0]
    rise1 = [t for t in sck_r if t > t0][0]; last_fall = max(t for t in sck_f if t < t1)
    print(f'tick={TICK_NS:.1f} ns | SCK period (min)={per[0]*TICK_NS:.0f} ns ({1e3/(per[0]*TICK_NS):.2f} MHz), high min={hi[0]*TICK_NS:.0f} ns, low min={lo[0]*TICK_NS:.0f} ns')
    print(f'CS fall -> first SCK rise = {(rise1-t0)*TICK_NS:.0f} ns | last SCK fall -> CS rise = {(t1-last_fall)*TICK_NS:.0f} ns')
    gaps = [b - a for a, b in zip(cs_r, cs_f[1:])]
    print(f'CS high between transactions = {[round(g*TICK_NS) for g in gaps]} ns | one transaction (CS low) = {(t1-t0)*TICK_NS:.0f} ns')
    # MOSI timing against SCK rising edges
    mo_ch = [t for (t, v), (t2, v2) in zip(mo, mo[1:])] + []
    mo_t = [t for t, v in mo[1:]]
    su = []; hd = []
    for r_ in sck_r:
        prevs = [t for t in mo_t if t <= r_]; nexts = [t for t in mo_t if t > r_]
        if prevs: su.append(r_ - prevs[-1])
        if nexts: hd.append(nexts[0] - r_)
    print(f'MOSI change -> SCK rise (setup) min = {min(su)*TICK_NS:.0f} ns | SCK rise -> next MOSI change (hold) min = {min(hd)*TICK_NS:.0f} ns')
