"""One-engine, transaction-level host register interface for the scoped v15 model."""
from dataclasses import dataclass, replace

CONTROL, STATUS, FAULT, IRQ, TX, RX, LEVEL, EVENTS = range(8)
RUN, STOP, ABORT, RESET, APPLY = (1, 2, 4, 8, 16)
RX_OVERRUN, ACCESS_ERROR = (1, 2)

# address -> (attribute, bit width), packed least significant field first
CONFIG = {
    0x10: (('wrap_bottom', 6), ('wrap_top', 6)),
    0x12: (('sideset_base', 4), ('sideset_count', 3), ('sideset_opt', 1), ('side_pindir', 1)),
    0x13: (('in_base', 4), ('jmp_pin', 4)),
    0x14: (('out_base', 4), ('out_count', 5)),
    0x15: (('set_base', 4), ('set_count', 5)),
    0x16: (('in_shift_right', 1), ('out_shift_right', 1), ('autopush', 1), ('autopull', 1)),
    0x17: (('push_threshold', 5), ('pull_threshold', 5)),
}
CLAIMS = dict(enumerate(('exclusive', 'open_drain', 'idle_value', 'uio_safe_oe',
                         'uio_safe_value', 'uio_oe_reset'), 0x18))


@dataclass
class Frame:
    address: int
    write: bool
    response: int
    reserved_rx: bool = False
    engine: object = None
    valid: bool = True


class HostRegisters:
    def __init__(self, fabric, tx_depth=4):
        if len(fabric.adapters) != 1 or not 1 <= tx_depth <= 255:
            raise ValueError('one engine and a TX depth of 1..255 required')
        self.fabric = fabric
        self.adapter = fabric.adapters[0]
        if not 1 <= self.adapter.engine.depth <= 255:
            raise ValueError('RX depth must be in 1..255')
        self.tx_depth = tx_depth
        self.access_error = False
        self.frame = None
        if fabric.claims[0].exclusive & 0x80:
            raise ValueError('UO7 is reserved for management MISO')
        self.program_dirty = False
        self.stop_pending = False
        self.adapter.engine.drive_claim = fabric.claims[0]
        self.cfg = replace(self.adapter.engine.cfg)
        self.claim = replace(fabric.claims[0])
        self.idle_pc = self.adapter.idle_pc
        self.scope = self.adapter.engine.scope
        self.timing = [self.adapter.clkdiv, self.adapter.wait_timeout_ticks or 0,
                       self.adapter.stall_timeout_ticks or 0]

    def begin(self, command):
        if self.frame is not None:
            raise RuntimeError('management frame already active')
        if not 0 <= command <= 255:
            raise ValueError('command must be one byte')
        address, write = command & 127, bool(command & 128)
        e = self.adapter.engine
        if write:
            self.frame = Frame(address, True, 0)
        elif address == RX:
            self.frame = Frame(address, False, e.rx[0] if e.rx else 0,
                               bool(e.rx), e, bool(e.rx))
        else:
            try:
                self.frame = Frame(address, False, self._read(address))
            except KeyError:
                self.frame = Frame(address, False, 0, valid=False)
        return self.frame.response

    def cycle(self, *, finish=False, data=0, abort=False, **pads):
        """Advance one system cycle, optionally ending the latched SPI frame."""
        if finish and abort:
            raise ValueError('choose complete or abort')
        if (finish or abort) and self.frame is None:
            raise RuntimeError('no active management frame')
        if finish and not 0 <= data <= 0xFFFF:
            raise ValueError('write data must be 16 bits')
        frame = self.frame if finish else None
        if finish or abort:
            self.frame = None
        e = self.adapter.engine
        enqueue = dequeue = False
        if frame is not None:
            if not frame.valid:
                self.access_error = True
            elif frame.reserved_rx:
                dequeue = frame.engine is e and bool(e.rx) and e.rx[0] == frame.response
                self.access_error |= not dequeue
            elif frame.write:
                if frame.address == TX:
                    enqueue = len(e.tx) < self.tx_depth
                    self.access_error |= not enqueue
                else:
                    try:
                        self._write(frame.address, data)
                    except (KeyError, ValueError, RuntimeError):
                        self.access_error = True
        self._finish_stop()
        pads['ui_inputs'] = pads.get('ui_inputs', 0) & 0x1F
        result = self.fabric.cycle(**pads)
        self._finish_stop()
        # Commit after the engine saw beginning-of-cycle occupancy.
        if dequeue:
            e.rx.popleft()
        if enqueue:
            e.tx.append(data)
        return result

    def _read(self, address):
        a, f = self.adapter, self.fabric
        e = a.engine
        if address == STATUS:
            flags = (a.enabled, bool(e.cfg.wrap_bottom & 32), e.scope == 'full', bool(f.fault_bits[0]),
                     not e.tx, len(e.tx) >= self.tx_depth, not e.rx, len(e.rx) >= e.depth,
                     f.irq(0), self.stop_pending, self.program_dirty)
            return sum(int(flag) << bit for bit, flag in enumerate(flags))
        if address == FAULT:
            return f.fault_bits[0]
        if address == IRQ:
            return f.irq_enable[0] | (int(f.irq(0)) << 15)
        if address == LEVEL:
            return len(e.tx) | (len(e.rx) << 8)
        if address == EVENTS:
            return int(e.rx_overrun) | (int(self.access_error) << 1)
        if address in (8, 9, 10):
            return self.timing[address - 8]
        if address == 0x11:
            return self.idle_pc | (int(self.scope == 'full') << 6)
        if address in CONFIG:
            value = offset = 0
            for name, width in CONFIG[address]:
                value |= int(getattr(self.cfg, name)) << offset
                offset += width
            return value
        if address in CLAIMS:
            return getattr(self.claim, CLAIMS[address])
        if 0x40 <= address < 0x40 + e.n:
            return e.mem[address - 0x40]
        raise KeyError(address)

    def _write(self, address, data):
        a, f = self.adapter, self.fabric
        if address == CONTROL:
            self._control(data)
        elif address == FAULT:
            f.clear_fault_w1c(0, data)
        elif address == IRQ:
            f.set_irq_enable(0, data)
        elif address == EVENTS:
            if data & RX_OVERRUN:
                a.engine.rx_overrun = False
            if data & ACCESS_ERROR:
                self.access_error = False
        else:
            if a.enabled or a.transaction_active:
                raise RuntimeError('stop before writing shadow configuration')
            if address in (8, 9, 10):
                if address == 8 and data == 0:
                    raise ValueError('divider must be positive')
                self.timing[address - 8] = data
            elif address == 0x11 and data < 128:
                self.idle_pc, self.scope = data & 63, 'full' if data & 64 else 'banked'
            elif address in CONFIG:
                fields = CONFIG[address]
                if data >> sum(width for _, width in fields):
                    raise ValueError('reserved configuration bits')
                for name, width in fields:
                    setattr(self.cfg, name, data & ((1 << width) - 1))
                    data >>= width
            elif address in CLAIMS:
                setattr(self.claim, CLAIMS[address], data)
            elif 0x40 <= address < 0x40 + a.engine.n:
                a.engine.mem[address - 0x40] = data
                self.program_dirty = True
            else:
                raise KeyError(address)

    def _finish_stop(self):
        a = self.adapter
        if self.stop_pending and (not a.enabled or
                                  (a.engine.pc == a.idle_pc and a.engine.delay == 0)):
            if a.enabled:
                a.enabled = False
                a.transaction_active = False
            self.stop_pending = False

    def _control(self, command):
        a, f = self.adapter, self.fabric
        if command == RUN:
            if self.program_dirty or self.stop_pending:
                raise RuntimeError('apply the program and complete STOP before RUN')
            f.run(0)
        elif command == STOP:
            self.stop_pending = a.enabled
        elif command == ABORT:
            a.abort()
            self.stop_pending = False
        elif command == RESET:
            f.reset_engine(0)
            a.engine.drive_claim = f.claims[0]
            a.enabled = False
            self.stop_pending = False
        elif command == APPLY:
            c = self.cfg
            if not (1 <= c.push_threshold <= 16 and 1 <= c.pull_threshold <= 16
                    and c.sideset_count + c.sideset_opt <= 5):
                raise ValueError('invalid threshold or side-set configuration')
            if self.claim.exclusive & 0x80:
                raise ValueError('UO7 is reserved for management MISO')
            f.switch_program(0, c, self.claim, self.idle_pc, scope=self.scope,
                             validate_image=False)
            a.engine.drive_claim = f.claims[0]
            self.program_dirty = False
            a.set_clkdiv(self.timing[0])
            a.wait_timeout_ticks, a.stall_timeout_ticks = (value or None for value in self.timing[1:])
        else:
            raise ValueError('exactly one valid control strobe required')
