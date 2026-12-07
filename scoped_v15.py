"""Opt-in v15 execution scope and stopped-engine switch prototype on the v14 model."""
import re
from copy import copy
from dataclasses import replace

from cycle_v14 import CycleAdapter
from host_fabric import FAULT_NAMES, HostFabric
from pioplus_v14 import BANK, Engine, assemble, dec_sd

BANK_BOUNDARY = 0x10
ILLEGAL_INSTRUCTION = 0x20
SCOPED_FAULTS = {**FAULT_NAMES, 'BANK_BOUNDARY': BANK_BOUNDARY,
                 'ILLEGAL_INSTRUCTION': ILLEGAL_INSTRUCTION}
FAULT_MASK = sum(SCOPED_FAULTS.values())


class BankBoundary(Exception):
    """A banked instruction attempted to retire with an out-of-bank next PC."""


class IllegalInstruction(Exception):
    """A reserved operand encoding attempted to execute."""


class PinDriveConflict(Exception):
    """A protocol instruction attempted to write an unclaimed pin range."""


def valid_instruction(word):
    """Validate operand fields. Side-set aliases and MOV STATUS remain defined."""
    opcode, operand = word >> 13, word & 255
    field, low = divmod(operand, 32)
    if opcode == 0:
        return True
    if opcode == 1:
        return field in (0, 4) and low < 16
    if opcode == 2:
        return field in (0, 1, 2, 3, 5) and low < 16
    if opcode == 3:
        return field != 6 and low < 16
    if opcode == 4:
        return operand in (0x00, 0x20, 0x80, 0xA0)
    if opcode == 5:
        return low >> 3 != 3
    if opcode == 6:
        return field in (0, 1, 2, 4)
    return opcode == 7 and field < 5 and low < 16


def assemble_scoped(source, cfg):
    """Reject malformed WAIT operands before the legacy assembler can mask them."""
    for line in source.splitlines():
        instruction = re.sub(r'^\s*(?:[A-Za-z_]\w*:\s*)+', '', line.split(';', 1)[0]).strip()
        if re.match(r'(?i)^wait\s', instruction):
            operands = re.split(r'\[|\bside\b', instruction, maxsplit=1)[0].split()
            if (len(operands) != 4 or operands[1] not in ('0', '1') or
                    operands[2] != 'pin'):
                raise ValueError('WAIT requires polarity 0 or 1 and a pin source')
            index = int(operands[3])
            if not 0 <= index < 16:
                raise ValueError('WAIT pin must be in 0..15')
    words, labels, items = assemble(source, cfg)
    if not all(map(valid_instruction, words)):
        raise ValueError('assembled reserved instruction')
    return words, labels, items


class ScopedEngine(Engine):
    def __init__(self, words, cfg, depth, scope):
        super().__init__(words, cfg, fifo_depth=depth)
        if scope == 'banked':
            self.start = cfg.wrap_bottom // BANK * BANK
            self.end = self.start + BANK
        elif scope == 'full' and self.n == 64:
            self.start, self.end = 0, self.n
        else:
            raise ValueError('scope must be banked or full with 64 words')
        if not self.start <= cfg.wrap_bottom <= cfg.wrap_top < self.end <= self.n:
            raise ValueError('invalid wrap bounds for execution scope')
        self.scope = scope
        self.rx_overrun = False
        self.drive_claim = None

    def step(self, pins):
        word = self.mem[self.pc]
        drops = (self.delay == 0 and word & 0xE0FF == 0x8000 and
                 len(self.rx) >= self.depth)
        self._step_scoped(pins)
        self.rx_overrun |= drops

    def _step_scoped(self, pins):
        word = self.mem[self.pc]
        if not self.delay and not valid_instruction(word):
            raise IllegalInstruction(word)
        if not self.delay and self.drive_claim is not None:
            self._check_drive(word)
        computed = (word >> 13, (word >> 5) & 7) in ((3, 5), (5, 3))
        at_end = self.pc == self.end - 1
        if self.scope == 'full' or self.delay or not (at_end or computed):
            return super().step(pins)

        # Execute potentially faulting instructions on detached state. This commits
        # side-set, FIFO changes and register changes together only on success.
        trial = copy(self)
        trial.tx, trial.rx = self.tx.copy(), self.rx.copy()
        if self.n == BANK and at_end and not computed:
            # Expose sequential address 32 instead of v14's physical 31 -> 0
            # rollover. A direct JMP target still has its original five bits.
            trial.n = 2 * BANK
        Engine.step(trial, pins)
        if not self.start <= trial.pc < self.end:
            raise BankBoundary(trial.pc)
        trial.n = self.n
        # Preserve FIFO identity for existing host callers.
        trial_tx, trial_rx = trial.tx, trial.rx
        trial.tx, trial.rx = self.tx, self.rx
        self.__dict__.update(trial.__dict__)
        self.tx.clear()
        self.tx.extend(trial_tx)
        self.rx.clear()
        self.rx.extend(trial_rx)

    def _check_drive(self, word):
        cfg = self.cfg
        mask = 0
        side, _ = dec_sd(cfg, (word >> 8) & 31)
        if not self.in_prog and side is not None:
            mask |= ((1 << cfg.sideset_count) - 1) << cfg.sideset_base
        opcode, dst = word >> 13, (word >> 5) & 7
        out_ready = not cfg.autopull or self.osr_shifted < cfg.pull_threshold or self.tx
        if (opcode == 3 and dst in (0, 4) and out_ready) or (opcode == 5 and dst == 0):
            mask |= ((1 << cfg.out_count) - 1) << cfg.out_base
        if opcode == 6 and dst in (0, 4):
            mask |= ((1 << cfg.set_count) - 1) << cfg.set_base
        if mask & ~(self.drive_claim.exclusive | self.drive_claim.open_drain):
            raise PinDriveConflict(mask)


class ScopedAdapter(CycleAdapter):
    def __init__(self, words, cfg, *, scope='banked', **options):
        self.pending_faults = set()
        super().__init__(words, replace(cfg), **options)
        self.engine = ScopedEngine(words, self.engine.cfg, self.engine.depth, scope)

    @property
    def fault(self):
        return self._fault_reason

    @fault.setter
    def fault(self, reason):
        self._fault_reason = reason
        if reason is not None:
            self.pending_faults.add(reason)

    def reset(self):
        previous = self.engine
        super().reset()
        self.engine = ScopedEngine(previous.mem, previous.cfg, previous.depth, previous.scope)

    def switch_program(self, cfg, idle_pc=None):
        raise RuntimeError('switch through ScopedFabric to validate pad claims atomically')

    def cycle(self, pad_inputs):
        sampled = self.ff2
        try:
            return super().cycle(pad_inputs)
        except (BankBoundary, IllegalInstruction, PinDriveConflict) as error:
            self.engine.ticks += 1
            self.engine.dirs = 0
            self.enabled = self.transaction_active = False
            self.fault = {BankBoundary: 'BANK_BOUNDARY',
                          IllegalInstruction: 'ILLEGAL_INSTRUCTION',
                          PinDriveConflict: 'PIN_CONFLICT'}[type(error)]
            self.trace.append((self.cycles, self.engine.pc, self.engine.out_lat,
                               self.engine.dirs, sampled))
            return True


class ScopedFabric(HostFabric):
    def __init__(self, adapters, claims):
        super().__init__(adapters, [replace(claim) for claim in claims], validate_cfg=True)
        for adapter in self.adapters:
            if not adapter.engine.start <= adapter.idle_pc < adapter.engine.end:
                raise ValueError('idle PC outside execution scope')

    def _reset_levels(self, claim):
        om, ol, dm, dl = super()._reset_levels(claim)
        return om | claim.open_drain, ol, dm, dl

    def validate_cfg(self, idx, mode='program', cfg=None):
        if mode == 'ranges':
            cfg = cfg or self.adapters[idx].engine.cfg
            for base, count in ((cfg.sideset_base, cfg.sideset_count),
                                (cfg.out_base, cfg.out_count), (cfg.set_base, cfg.set_count)):
                if not 0 <= base <= base + count <= 16:
                    raise ValueError('invalid configured pin range')
            return
        super().validate_cfg(idx, mode, cfg)

    def _used_masks(self, idx, cfg=None):
        engine = self.adapters[idx].engine
        cfg = cfg or engine.cfg
        out_mask = ((1 << cfg.out_count) - 1) << cfg.out_base
        set_mask = ((1 << cfg.set_count) - 1) << cfg.set_base
        used = ((1 << cfg.sideset_count) - 1) << cfg.sideset_base
        for word in engine.mem[engine.start:engine.end]:
            opcode, dst = word >> 13, (word >> 5) & 7
            if (opcode == 3 and dst in (0, 4)) or (opcode == 5 and dst == 0):
                used |= out_mask
            if opcode == 6 and dst in (0, 4):
                used |= set_mask
        return used

    def stop(self, i):
        adapter = self.adapters[i]
        if adapter.transaction_active:
            raise RuntimeError('finish or abort the active transaction before stopping')
        adapter.enabled = False

    def run(self, i):
        if self.adapters[i].fault:
            raise RuntimeError('reset or switch the faulted engine before running')
        self.adapters[i].enabled = True

    def switch_program(self, i, cfg, claim=None, idle_pc=None, *, scope=None, words=None, validate_image=True):
        live = self.adapters[i]
        if live.enabled or live.transaction_active:
            raise RuntimeError('program switches require a stopped engine')
        if cfg.mem_words != live.engine.n:
            raise ValueError('cannot change physical memory size')
        staged = copy(live)
        staged.pending_faults = set()
        scope = live.engine.scope if scope is None else scope
        image = live.engine.mem if words is None else words
        staged.engine = ScopedEngine(image, replace(cfg), live.engine.depth, scope)
        idle = cfg.wrap_bottom if idle_pc is None else idle_pc
        if not staged.engine.start <= idle < staged.engine.end:
            raise ValueError('idle PC outside execution scope')
        staged.idle_pc = idle
        staged._idle_pc_auto = idle_pc is None
        staged.reset()
        staged.enabled = False

        # Validate claims and configuration against a detached fabric view.
        draft = copy(self)
        draft.adapters = list(self.adapters)
        draft.claims = list(self.claims)
        draft.adapters[i] = staged
        if claim is not None:
            draft.claims[i] = replace(claim)
        draft._validate_claims()
        draft.validate_cfg(i, mode='program' if validate_image else 'ranges')
        draft._apply_reset_levels(i)

        self.sync_faults()
        live.__dict__.update(staged.__dict__)
        self.claims[i] = draft.claims[i]

    def _fault(self, i, name):
        super()._fault(i, name)
        self.sync_faults()

    def sync_faults(self):
        for i, adapter in enumerate(self.adapters):
            for reason in adapter.pending_faults:
                self.fault_bits[i] |= SCOPED_FAULTS[reason]
            adapter.pending_faults.clear()

    def clear_fault_w1c(self, i, mask):
        self.fault_bits[i] &= ~(mask & FAULT_MASK)
        self.sync_faults()

    def set_irq_enable(self, i, mask):
        self.irq_enable[i] = mask & FAULT_MASK