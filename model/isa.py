"""PIO-plus ISA v1.0 (package v14): assembler + cycle-level reference model.

Differences from v0.7 (the previous canonical engine):
  * opcode 7 is now `crc step` (was an unimplemented `flag` slot): a programmable
    reflected CRC/LFSR unit (16-bit register + 16-bit polynomial register);
  * `mov crc, <src>` / `mov crcpoly, <src>` / `mov <dst>, crc` access that unit;
  * optional 64-word program memory made of two 32-word banks (Cfg.mem_words=64).
    JMP stays bank-local (5-bit target); `mov pc` / `out pc` take a full address;
  * assembler directives .org, .wrap_target and .wrap (see apply_wrap/build_image);
  * Cfg.out_reset and Cfg.dirs_reset: output-latch and direction values loaded on
    every engine (re)start, including a direct CycleAdapter.reset().

Conventions (model): every pin write made in tick t is visible to everyone at the
start of tick t+1.  Inputs are sampled at the start of a tick; synchronizer latency
is modelled by cycle.CycleAdapter, not here.
This is a behavioural reference model, not RTL.
"""
import re
from collections import deque
from dataclasses import dataclass

W = 16; MASK = 0xFFFF
JMP_COND = {'': 0, 'always': 0, '!x': 1, 'x--': 2, '!y': 3, 'y--': 4, 'x!=y': 5, 'pin': 6, '!osre': 7}
IN_SRC  = {'pins': 0, 'x': 1, 'y': 2, 'null': 3, 'osr': 5}
OUT_DST = {'pins': 0, 'x': 1, 'y': 2, 'null': 3, 'pindirs': 4, 'pc': 5, 'isr': 7}
MOV_DST = {'pins': 0, 'x': 1, 'y': 2, 'pc': 3, 'isr': 4, 'osr': 5, 'crc': 6, 'crcpoly': 7}
MOV_SRC = {'pins': 0, 'x': 1, 'y': 2, 'null': 3, 'status': 4, 'isr': 5, 'osr': 6, 'crc': 7}
MOV_OP  = {'': 0, '!': 1, '~': 1, '::': 2}
SET_DST = {'pins': 0, 'x': 1, 'y': 2, 'pindirs': 4}
CRC_SRC = {'pins': 0, 'x': 1, 'y': 2, 'null': 3, 'isr': 4}
OPNAME = ['jmp', 'wait', 'in', 'out', 'pushpull', 'mov', 'set', 'crc']
BANK = 32


@dataclass
class Cfg:
    sideset_count: int = 0
    sideset_opt: bool = False
    side_pindir: bool = False
    sideset_base: int = 0
    in_base: int = 0
    out_base: int = 0
    out_count: int = 1
    set_base: int = 0
    set_count: int = 1
    jmp_pin: int = 0
    wrap_bottom: int = 0
    wrap_top: int = 31
    in_shift_right: bool = False
    out_shift_right: bool = False
    autopush: bool = False
    autopull: bool = False
    push_threshold: int = 16
    pull_threshold: int = 16
    out_reset: int = 0     # 16-bit output latch loaded at every engine (re)start
    dirs_reset: int = 0    # 16-bit pin-direction register loaded at every (re)start
    mem_words: int = 32    # 32 or 64 (two bank-local 32-word banks)


def delay_bits(cfg): return 5 - cfg.sideset_count - (1 if cfg.sideset_opt else 0)

def enc_sd(cfg, side, delay):
    n = cfg.sideset_count; o = 1 if cfg.sideset_opt else 0; db = delay_bits(cfg)
    assert 0 <= delay < (1 << db), f"delay {delay} does not fit in {db} bits"
    f = delay
    if n:
        if side is None:
            assert o, "side-set value required (non-optional side-set)"; en, sv = 0, 0
        else:
            en, sv = 1, side; assert 0 <= sv < (1 << n)
        f |= sv << db
        if o: f |= en << (db + n)
    else:
        assert side is None
    return f

def dec_sd(cfg, f):
    n = cfg.sideset_count; o = 1 if cfg.sideset_opt else 0; db = delay_bits(cfg)
    delay = f & ((1 << db) - 1); side = None
    if n:
        sv = (f >> db) & ((1 << n) - 1)
        en = (f >> (db + n)) & 1 if o else 1
        side = sv if en else None
    return side, delay

def _imm(s, labels):
    s = s.strip()
    return labels[s] if s in labels else int(s, 0)

def enc_line(line, labels, cfg, addr=0):
    delay = 0; side = None
    m = re.search(r'\[(\d+)\]', line)
    if m: delay = int(m.group(1)); line = line.replace(m.group(0), '')
    m = re.search(r'\bside\s+(\S+)', line)
    if m: side = int(m.group(1), 0); line = line[:m.start()] + line[m.end():]
    line = line.strip()
    mn, _, rest = line.partition(' '); mn = mn.lower(); rest = rest.strip()
    args = [a.strip() for a in rest.split(',')] if rest else []
    if mn in ('in','out','mov','set','crc') and len(args) != 2:
        raise ValueError(f"expected two operands: {line}")
    if mn == 'jmp' and len(args) not in (1,2):
        raise ValueError(f"invalid jump: {line}")
    if mn == 'nop' and rest:
        raise ValueError("nop takes no operands")
    if mn in ('push','pull') and rest not in ('','block','noblock'):
        raise ValueError(f"invalid FIFO mode: {rest}")
    if mn == 'nop': mn, args = 'mov', ['y', 'y']
    if mn == 'jmp':
        cond, tgt = ('', args[0]) if len(args) == 1 else (args[0].lower(), args[1])
        t = _imm(tgt, labels)
        if not 0 <= t < cfg.mem_words:
            raise ValueError(f"jmp target {t} outside {cfg.mem_words}-word memory: {line!r}")
        if cfg.mem_words > BANK and (t ^ addr) & BANK:
            raise ValueError(f"jmp target {t} is in a different 32-word bank than address {addr}; "
                             f"use `mov pc, x` for a far jump: {line!r}")
        op, operand = 0, (JMP_COND[cond] << 5) | (t & 31)
    elif mn == 'wait':
        pol, kind, idx = rest.split()
        if pol not in ('0','1') or kind != 'pin' or not 0 <= int(idx) < 16:
            raise ValueError(f"invalid WAIT: {line}")
        op = 1; operand = (int(pol) << 7) | int(idx)
    elif mn in ('in', 'out'):
        n = int(args[1], 0); assert 1 <= n <= W
        op = 2 if mn == 'in' else 3
        tab = IN_SRC if mn == 'in' else OUT_DST
        operand = (tab[args[0].lower()] << 5) | (n % W)
    elif mn in ('push', 'pull'):
        blk = 0 if 'noblock' in rest else 1
        op = 4; operand = ((1 if mn == 'pull' else 0) << 7) | (blk << 5)
    elif mn == 'mov':
        src = args[1]; opk = ''
        for p in ('::', '!', '~'):
            if src.startswith(p): opk = p; src = src[len(p):]; break
        op = 5; operand = (MOV_DST[args[0].lower()] << 5) | (MOV_OP[opk] << 3) | MOV_SRC[src.lower()]
    elif mn == 'set':
        v = _imm(args[1], labels); assert 0 <= v < 32
        op = 6; operand = (SET_DST[args[0].lower()] << 5) | v
    elif mn == 'crc':
        sub, _, srcname = args[0].partition(' ')
        if sub.lower() != 'step' or not srcname.strip():
            raise ValueError("crc syntax: crc step <pins|x|y|null|isr>, <1..16>")
        n = int(args[1], 0); assert 1 <= n <= W
        op = 7; operand = (CRC_SRC[srcname.strip().lower()] << 5) | (n % W)
    else:
        raise ValueError("unknown mnemonic: " + line)
    return (op << 13) | (enc_sd(cfg, side, delay) << 8) | operand


def assemble(text, cfg):
    """Returns (words, labels, items).  `words` hold only this program's instructions
    (index 0 is address labels['.org']); labels are absolute addresses.  Special label
    keys: '.org', '.end' (address of last instruction), '.wrap_target', '.wrap'
    (address of the last instruction INSIDE the wrap loop) when the directives are used.
    Directives: `.org N` (once, before the first label/instruction), `.wrap_target`,
    `.wrap` (placed after the last instruction of the loop)."""
    items = []; labels = {}; org = None
    base = lambda: (org or 0)
    for raw in text.splitlines():
        line = raw.split(';')[0].strip()
        if not line: continue
        while True:
            m = re.match(r'^([A-Za-z_]\w*):\s*(.*)$', line)
            if not m: break
            if m.group(1) in labels:
                raise ValueError(f"duplicate label: {m.group(1)}")
            labels[m.group(1)] = base() + len(items); line = m.group(2)
        if not line: continue
        if line.startswith('.'):
            d, _, rest = line.partition(' '); d = d.lower(); rest = rest.strip()
            if d == '.org':
                if items or org is not None or any(not k.startswith('.') for k in labels):
                    raise ValueError('.org must appear once, before any label or instruction')
                org = int(rest, 0)
                if org < 0 or org >= cfg.mem_words: raise ValueError('.org outside program memory')
            elif d == '.wrap_target': labels['.wrap_target'] = base() + len(items)
            elif d == '.wrap':
                if not items: raise ValueError('.wrap before any instruction')
                labels['.wrap'] = base() + len(items) - 1
            else: raise ValueError('unknown directive: ' + d)
            continue
        items.append(line)
    org = base()
    if org + len(items) > cfg.mem_words:
        raise ValueError(f'program needs {org + len(items)} words; memory is {cfg.mem_words}')
    labels['.org'] = org
    labels['.end'] = org + len(items) - 1
    words = [enc_line(l, labels, cfg, org + i) for i, l in enumerate(items)]
    return words, labels, items

def apply_wrap(cfg, labels):
    """Set cfg.wrap_bottom/top from .wrap_target/.wrap (default: whole program)."""
    cfg.wrap_bottom = labels.get('.wrap_target', labels['.org'])
    cfg.wrap_top = labels.get('.wrap', labels['.end'])
    return cfg

def build_image(mem_words, *parts):
    """Merge assembled programs [(words, labels), ...] into one memory image."""
    image = [0] * mem_words; used = [False] * mem_words
    for words, labels in parts:
        org = labels['.org']
        for i, w in enumerate(words):
            if used[org + i]: raise ValueError(f'programs overlap at address {org + i}')
            image[org + i] = w; used[org + i] = True
    return image


class Engine:
    def __init__(self, words, cfg, fifo_depth=4):
        n = cfg.mem_words
        if n not in (32, 64): raise ValueError('mem_words must be 32 or 64')
        if len(words) > n: raise ValueError('program larger than memory')
        self.mem = list(words) + [0] * (n - len(words)); self.cfg = cfg; self.n = n
        self.pc = cfg.wrap_bottom; self.x = self.y = self.osr = self.isr = 0
        self.osr_shifted = W; self.isr_cnt = 0
        self.tx = deque(); self.rx = deque(); self.depth = fifo_depth
        self.out_lat = cfg.out_reset & MASK; self.dirs = cfg.dirs_reset & MASK
        self.crc = 0; self.crc_poly = 0
        self.delay = 0; self.in_prog = False; self.ticks = 0; self.stalled = 0

    def _wbits(self, reg, base, cnt, val):
        for k in range(cnt):
            b = (val >> k) & 1
            reg = (reg & ~(1 << (base + k))) | (b << (base + k))
        return reg

    def _apply_side(self, side):
        c = self.cfg
        if side is None: return
        if c.side_pindir: self.dirs = self._wbits(self.dirs, c.sideset_base, c.sideset_count, side)
        else: self.out_lat = self._wbits(self.out_lat, c.sideset_base, c.sideset_count, side)

    def step(self, pins):
        self.ticks += 1
        if self.delay > 0: self.delay -= 1; return
        c = self.cfg; ins = self.mem[self.pc]
        op = ins >> 13; side, delay = dec_sd(c, (ins >> 8) & 31); o = ins & 255
        if not self.in_prog: self._apply_side(side); self.in_prog = True
        done, tgt = True, None
        if op == 0:
            cond = o >> 5; t = o & 31
            if cond == 0: take = True
            elif cond == 1: take = self.x == 0
            elif cond == 2: take = self.x != 0; self.x = (self.x - 1) & MASK
            elif cond == 3: take = self.y == 0
            elif cond == 4: take = self.y != 0; self.y = (self.y - 1) & MASK
            elif cond == 5: take = self.x != self.y
            elif cond == 6: take = bool((pins >> c.jmp_pin) & 1)
            else: take = self.osr_shifted < c.pull_threshold
            if take: tgt = (self.pc & (self.n - BANK)) | t   # bank-local jump
        elif op == 1:
            pol = o >> 7; src = (o >> 5) & 3; idx = o & 31
            assert src == 0, "only wait-pin modelled"
            if ((pins >> idx) & 1) != pol: done = False
        elif op == 2:
            # Atomic triggering-IN semantics: when FIFO is full and this IN
            # would cross the push threshold, stall BEFORE sampling/shifting.
            n = (o & 31) or W
            if c.autopush and self.isr_cnt + n >= c.push_threshold and len(self.rx) >= self.depth:
                self.stalled += 1
                return
            src = o >> 5; n = (o & 31) or W
            val = {0: (pins >> c.in_base), 1: self.x, 2: self.y, 3: 0, 5: self.osr}[src] & ((1 << n) - 1)
            if c.in_shift_right:
                self.isr = ((self.isr >> n) | (val << (W - n))) & MASK
            else:
                self.isr = ((self.isr << n) | val) & MASK
            self.isr_cnt = min(W, self.isr_cnt + n)
            if c.autopush and self.isr_cnt >= c.push_threshold:
                self.rx.append(self.isr)
                self.isr = 0; self.isr_cnt = 0
        elif op == 3:
            if c.autopull and self.osr_shifted >= c.pull_threshold:
                if self.tx:
                    self.osr = self.tx.popleft(); self.osr_shifted = 0
                else:
                    done = False
            if not done: self.stalled += 1; return
            dst = o >> 5; n = (o & 31) or W
            if c.out_shift_right:
                val = self.osr & ((1 << n) - 1)
                self.osr = self.osr >> n
                self.osr_shifted = min(W, self.osr_shifted + n)
            else:
                val = (self.osr >> (W - n)) & ((1 << n) - 1)
                self.osr = (self.osr << n) & MASK; self.osr_shifted = min(W, self.osr_shifted + n)
            if dst == 0: self.out_lat = self._wbits(self.out_lat, c.out_base, c.out_count, val)
            elif dst == 1: self.x = val
            elif dst == 2: self.y = val
            elif dst == 4: self.dirs = self._wbits(self.dirs, c.out_base, c.out_count, val)
            elif dst == 5: tgt = val & (self.n - 1)          # absolute (far) jump
            elif dst == 7: self.isr = val; self.isr_cnt = n
        elif op == 4:
            blk = (o >> 5) & 1
            if o >> 7:  # pull
                if self.tx: self.osr = self.tx.popleft(); self.osr_shifted = 0
                elif blk: done = False
                else: self.osr = self.x; self.osr_shifted = 0
            else:       # push
                if len(self.rx) < self.depth: self.rx.append(self.isr)
                elif blk: done = False
                if done: self.isr = 0; self.isr_cnt = 0
        elif op == 5:
            dst = o >> 5; opk = (o >> 3) & 3; src = o & 7
            v = {0: (pins >> c.in_base) & MASK, 1: self.x, 2: self.y, 3: 0, 4: 0,
                 5: self.isr, 6: self.osr, 7: self.crc}[src]
            if opk == 1: v ^= MASK
            elif opk == 2: v = int(format(v, '016b')[::-1], 2)
            if dst == 0: self.out_lat = self._wbits(self.out_lat, c.out_base, c.out_count, v)
            elif dst == 1: self.x = v
            elif dst == 2: self.y = v
            elif dst == 3: tgt = v & (self.n - 1)            # absolute (far) jump
            elif dst == 4: self.isr = v; self.isr_cnt = 0
            elif dst == 5: self.osr = v; self.osr_shifted = 0
            elif dst == 6: self.crc = v & MASK
            elif dst == 7: self.crc_poly = v & MASK
        elif op == 6:
            dst = o >> 5; v = o & 31
            if dst == 0: self.out_lat = self._wbits(self.out_lat, c.set_base, c.set_count, v)
            elif dst == 1: self.x = v
            elif dst == 2: self.y = v
            elif dst == 4: self.dirs = self._wbits(self.dirs, c.set_base, c.set_count, v)
        else:  # op == 7: crc step <src>, n  -- reflected (LSB-first) bitwise CRC update
            n = (o & 31) or W; src = o >> 5
            val = {0: (pins >> c.in_base), 1: self.x, 2: self.y, 3: 0, 4: self.isr}[src] & ((1 << n) - 1)
            crc = self.crc
            for k in range(n):
                fb = (crc ^ (val >> k)) & 1
                crc >>= 1
                if fb: crc ^= self.crc_poly
            self.crc = crc & MASK
        if not done: self.stalled += 1; return
        self.in_prog = False; self.delay = delay
        self.pc = tgt if tgt is not None else (c.wrap_bottom if self.pc == c.wrap_top else (self.pc + 1) % self.n)
