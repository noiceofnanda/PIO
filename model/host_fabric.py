"""Tiny Tapeout-specific host/pad fabric model, ISA v1.0 (package v14; not RTL).
The PadClaim is the single source of truth for reset/safe pad levels: at construction (and in
switch_program) it is propagated into each engine's Cfg.out_reset / Cfg.dirs_reset, so a direct
CycleAdapter.reset() restarts with the same pad state as HostFabric.reset_engine().
ui[7:0] inputs and uo[7:0] outputs are separate buses; uio[7:0] is bidirectional.
Engine logical input indices 0..7 map to ui; 8..15 map to uio.
Engine logical output indices 0..7 map to uo; 8..15 map to uio.
"""
from dataclasses import dataclass

FAULT_WAIT=1; FAULT_STALL=2; FAULT_ABORT=4; FAULT_CONFLICT=8
FAULT_NAMES={'WAIT_TIMEOUT':FAULT_WAIT,'STALL_TIMEOUT':FAULT_STALL,'HOST_ABORT':FAULT_ABORT,'PIN_CONFLICT':FAULT_CONFLICT}
UO=0x00ff; UIO=0xff00; ALL=0xffff

@dataclass
class PadClaim:
    exclusive:int=0
    open_drain:int=0
    idle_value:int=0  # Safe levels for claimed uo pins on reset, disable, abort or fault
    uio_safe_oe:int=0  # Exclusive uio pins actively driven while disabled
    uio_safe_value:int=0  # Safe levels on those pins
    uio_oe_reset:int=None  # Output enables for exclusive uio pins at every (re)start; default = uio_safe_oe
    def __post_init__(self):
        if self.uio_oe_reset is None: self.uio_oe_reset = self.uio_safe_oe

class HostFabric:
    def __init__(self, adapters, claims, validate_cfg=False):
        if not adapters or len(adapters)!=len(claims):
            raise ValueError('one claim required per engine')
        self.adapters=list(adapters); self.claims=list(claims)
        self.fault_bits=[0]*len(adapters); self.irq_enable=[0]*len(adapters)
        if len({id(a.engine.cfg) for a in self.adapters})!=len(self.adapters):
            raise ValueError('each engine needs its own Cfg object (claims are propagated into it)')
        self._vmode=validate_cfg
        if validate_cfg not in (False,True,'program','declared'):
            raise ValueError("validate_cfg must be False, True/'program' or 'declared'")
        self._validate_claims()
        for i in range(len(self.adapters)): self._apply_reset_levels(i)
        if validate_cfg:
            for i in range(len(adapters)): self.validate_cfg(i, mode='declared' if validate_cfg=='declared' else 'program')

    @staticmethod
    def _reset_levels(c):
        """(out_mask, out_levels, dirs_mask, dirs_levels) a claim imposes on its engine's reset state."""
        out_mask=c.exclusive
        out_levels=(c.idle_value & UO)|(c.uio_safe_value & UIO)
        dirs_mask=(c.exclusive|c.open_drain) & UIO
        dirs_levels=c.uio_oe_reset & UIO      # open-drain pins start released (0)
        return out_mask,out_levels,dirs_mask,dirs_levels

    def _propagate(self, cfg, c):
        om,ol,dm,dl=self._reset_levels(c)
        cfg.out_reset=(cfg.out_reset & ~om & ALL)|(ol & om)
        cfg.dirs_reset=(getattr(cfg,'dirs_reset',0) & ~dm & ALL)|(dl & dm)

    def _apply_reset_levels(self,i):
        a=self.adapters[i]; c=self.claims[i]; e=a.engine
        self._propagate(e.cfg,c)
        om,ol,dm,dl=self._reset_levels(c)
        e.out_lat=(e.out_lat & ~om)|(ol & om)
        e.dirs=(e.dirs & ~dm)|(dl & dm)

    def switch_program(self, i, cfg, claim=None, idle_pc=None):
        """Re-target engine i at another resident program, optionally with a new pad claim."""
        if any(id(cfg)==id(a.engine.cfg) for j,a in enumerate(self.adapters) if j!=i):
            raise ValueError('each engine needs its own Cfg object')
        old=self.claims[i]
        if claim is not None: self.claims[i]=claim
        try:
            self._validate_claims()
            if self._vmode: self.validate_cfg(i, mode='declared' if self._vmode=='declared' else 'program', cfg=cfg)
        except ValueError: self.claims[i]=old; raise
        self._propagate(cfg,self.claims[i])
        self.adapters[i].switch_program(cfg, idle_pc=idle_pc)

    def _validate_claims(self):
        excl=od=0
        for c in self.claims:
            if (c.exclusive|c.open_drain)&~ALL: raise ValueError('claim outside output indices')
            if c.idle_value & ~(c.exclusive & UO): raise ValueError("idle_value must be within exclusively claimed uo pins")
            if c.uio_safe_oe & ~(c.exclusive & UIO): raise ValueError("safe uio OE must be exclusive uio")
            if c.uio_safe_value & ~c.uio_safe_oe: raise ValueError("safe uio value requires safe OE")
            if c.uio_oe_reset & ~(c.exclusive & UIO): raise ValueError("uio_oe_reset must be exclusive uio pins")
            if c.open_drain & UO: raise ValueError('uo cannot be open drain: no output enable')
            if c.exclusive & c.open_drain: raise ValueError('exclusive/open drain overlap')
            if c.exclusive & (excl|od) or c.open_drain & excl:
                raise ValueError('conflicting static claims')
            excl|=c.exclusive; od|=c.open_drain

    def _used_masks(self, idx, cfg=None):
        """Pin masks the loaded program can actually write, from the instruction words of the
        32-word bank containing cfg.wrap_bottom (JMP is bank-local; far `mov pc` jumps that
        leave the bank are not tracked)."""
        e=self.adapters[idx].engine; cfg=cfg or e.cfg
        lo=(cfg.wrap_bottom//32)*32
        rng=lambda base,count:((1<<count)-1)<<base
        used=rng(cfg.sideset_base,cfg.sideset_count) if cfg.sideset_count>0 else 0
        for w in e.mem[lo:lo+32]:
            op=w>>13; dst=(w&255)>>5
            if (op==3 and dst in (0,4)) or (op==5 and dst==0): used|=rng(cfg.out_base,cfg.out_count)
            if op==6 and dst in (0,4): used|=rng(cfg.set_base,cfg.set_count)
        return used

    def validate_cfg(self, idx, mode='program', cfg=None):
        """Check that every pin the engine can drive is claimed.
        mode='program' (default): only ranges the loaded program uses (side-set; out/mov pins,
        pindirs; set pins, pindirs).  mode='declared': every configured range, used or not."""
        cfg=cfg or self.adapters[idx].engine.cfg; c=self.claims[idx]
        ranges=((cfg.sideset_base,cfg.sideset_count),(cfg.out_base,cfg.out_count),(cfg.set_base,cfg.set_count))
        for base,count in ranges:
            if count<0 or base<0 or base+count>16: raise ValueError('invalid configured pin range')
        if mode=='declared':
            mask=0
            for base,count in ranges: mask|=((1<<count)-1)<<base
        else: mask=self._used_masks(idx,cfg)
        bad=mask & ~(c.exclusive|c.open_drain)
        if bad: raise ValueError(f'engine {idx} config range not claimed: 0x{bad:04x}')

    def _fault(self,i,name):
        self.fault_bits[i]|=FAULT_NAMES[name]
        a=self.adapters[i]; a.enabled=False; a.transaction_active=False
        a.engine.dirs=0; a.fault=name

    def sync_faults(self):
        for i,a in enumerate(self.adapters):
            if a.fault in FAULT_NAMES: self.fault_bits[i]|=FAULT_NAMES[a.fault]

    def set_irq_enable(self,i,mask): self.irq_enable[i]=mask&15
    def irq(self,i): return bool(self.fault_bits[i]&self.irq_enable[i])
    def clear_fault_w1c(self,i,mask): self.fault_bits[i]&=~(mask&15)
    def reset_engine(self,i):
        self.adapters[i].reset() # sticky bits survive
        self._apply_reset_levels(i)

    def resolve_pads(self, external_low=0):
        """Returns (uo_value, uio_value, uio_oe). External low only on uio.
        uo is always driven by the fabric; unclaimed uo defaults low.
        uio is Hi-Z when unclaimed or released. Faults take effect next cycle.
        """
        if external_low & ~UIO: raise ValueError('external_low applies only to uio')
        # Always-driven uo pins require explicit safe levels even when engines stop.
        uo=0; low=external_low&UIO; high=0; oe=0
        for i,(a,c) in enumerate(zip(self.adapters,self.claims)):
            if not a.enabled:
                uo |= c.idle_value & UO
                safe=c.uio_safe_oe & UIO
                low |= safe & ~c.uio_safe_value
                high |= safe & c.uio_safe_value
                oe |= safe
                continue
            e=a.engine; vals=e.out_lat&ALL; dirs=e.dirs&ALL
            # uo is always driven irrespective of dirs; only uio has OE.
            illegal=(dirs & UIO & ~(c.exclusive|c.open_drain)) | (dirs & vals & c.open_drain)
            if illegal:
                self._fault(i,'PIN_CONFLICT'); continue
            uo |= vals & c.exclusive & UO
            driven=dirs & c.exclusive & UIO
            od_low=dirs & c.open_drain & UIO
            low |= (driven & ~vals) | od_low
            high |= driven & vals
            oe |= driven | od_low
        if high & low:
            for i,(a,c) in enumerate(zip(self.adapters,self.claims)):
                if a.enabled and (a.engine.dirs&a.engine.out_lat&c.exclusive&low):
                    self._fault(i,'PIN_CONFLICT')
            high &= ~low
        # A fault raised during resolution must not leave an unsafe uo value.
        for a,c in zip(self.adapters,self.claims):
            if not a.enabled:
                uo = (uo & ~(c.exclusive & UO)) | (c.idle_value & UO)
                safe=c.uio_safe_oe & UIO
                low |= safe & ~c.uio_safe_value
                high |= safe & c.uio_safe_value
                oe |= safe
        return uo & 255, (high & ~low) >> 8, (oe >> 8) & 255

    def cycle(self, ui_inputs=0, uio_inputs=0xff, external_low=0):
        """ui is independent of uo; uio output loopback only for actively driven bits.
        No pad delay, analog effects, or slave model. uio_inputs includes pullups.
        """
        uo,uio,oe=self.resolve_pads(external_low)
        sampled=(ui_inputs&255) | ((((uio_inputs&255)&~oe)|(uio&oe))<<8)
        sampled &= ~(external_low & UIO)
        for a in self.adapters: a.cycle(sampled)
        self.sync_faults()
        return uo,uio,oe
