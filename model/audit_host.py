"""Register-level host races, frame commits, program loading, and UART overrun."""
from collections import deque
from pathlib import Path
import random
import unittest

from audit_instruction_timing import BIT, DIV
from audit_uart_overrun import frames
from host_fabric import PadClaim
from host import (ACCESS_ERROR, APPLY, CONTROL, EVENTS, RESET, RUN, RX, RX_OVERRUN,
                      STATUS, STOP, TX, HostRegisters)
from isa import Cfg, apply_wrap, assemble
from engine import ScopedAdapter, ScopedFabric


def device(source, cfg=None, **options):
    cfg = cfg or Cfg()
    words, labels, _ = assemble(source, cfg)
    adapter = ScopedAdapter(words, apply_wrap(cfg, labels), fifo_depth=2, **options)
    return HostRegisters(ScopedFabric([adapter], [PadClaim()]), tx_depth=2)


def write(host, address, value):
    host.begin(0x80 | address)
    host.cycle(finish=True, data=value)


def peek(host, address):
    value = host.begin(address)
    host.cycle(abort=True)
    return value


class Host(unittest.TestCase):
    def test_full_scope_status_uses_wrap_bank(self):
        host = device('nop', Cfg(mem_words=64))
        write(host, CONTROL, STOP)
        write(host, 0x10, 0x0fe0)
        write(host, 0x11, 0x60)
        write(host, CONTROL, APPLY)
        self.assertEqual(peek(host, STATUS), 0x56)

    def test_assembler_rejections(self):
        for source in ('wait 1 pin 32','wait 2 pin 0','wait 1 flag 0',
                       'pull garbage','set x, 1, 2','x: nop\nx: nop'):
            with self.assertRaises(ValueError, msg=source):
                assemble(source,Cfg())

    def test_incomplete_read_and_snapshot_while_engine_pushes(self):
        host = device('push block')
        engine = host.adapter.engine
        engine.rx.append(7)
        engine.isr = 8
        self.assertEqual(host.begin(RX), 7)
        host.cycle()
        host.cycle(abort=True)
        self.assertEqual(list(engine.rx), [7, 8])
        self.assertEqual(host.begin(RX), 7)
        host.cycle(finish=True)
        self.assertEqual(list(engine.rx), [8])
        self.assertTrue(engine.in_prog)  # Engine saw the full FIFO before the pop.

    def test_empty_rx_does_not_bypass_engine_push(self):
        host = device('push block')
        host.adapter.engine.isr = 42
        self.assertEqual(host.begin(RX), 0)
        host.cycle(finish=True)
        self.assertEqual(list(host.adapter.engine.rx), [42])
        self.assertEqual(peek(host, EVENTS), ACCESS_ERROR)

    def test_shadow_program_apply_is_atomic(self):
        host = device('nop')
        original = host.adapter.engine
        write(host, 0x40, 0xC021)  # SET X, 1
        self.assertEqual(peek(host, EVENTS), ACCESS_ERROR)
        self.assertNotEqual(original.mem[0], 0xC021)
        write(host, CONTROL, STOP)
        write(host, EVENTS, ACCESS_ERROR)
        write(host, 0x18, 0x0080)  # Reserved management output claim
        write(host, CONTROL, APPLY)
        self.assertEqual(host.adapter.engine, original)
        self.assertEqual(peek(host, EVENTS), ACCESS_ERROR)
        write(host, EVENTS, ACCESS_ERROR)
        write(host, 0x18, 0)
        write(host, 0x40, 0xC021)
        self.assertTrue(host.program_dirty)
        write(host, CONTROL, RESET)
        self.assertTrue(host.program_dirty)
        self.assertEqual(host.adapter.engine.mem[0], 0xC021)
        write(host, CONTROL, RUN)
        self.assertFalse(host.adapter.enabled)
        write(host, EVENTS, ACCESS_ERROR)
        write(host, CONTROL, APPLY)
        self.assertNotEqual(host.adapter.engine, original)
        self.assertEqual(peek(host, STATUS) & 1, 0)
        write(host, CONTROL, RUN)
        self.assertEqual(host.adapter.engine.x, 1)
        self.assertEqual(peek(host, EVENTS), 0)

    def test_seeded_host_engine_fifo_order(self):
        for seed in (15, 20261218, 20270118):
            rng = random.Random(seed)
            host = device('pull block\nmov isr, osr\npush block')
            tx, rx = deque(), deque()
            pc = word = 0
            errors = 0
            for cycle in range(10000):
                action = rng.randrange(3)
                enqueue = action == 1 and len(tx) < 2
                dequeue = action == 2 and bool(rx)
                errors += (action == 1 and not enqueue) or (action == 2 and not dequeue)
                value = cycle + 1
                if action == 1:
                    host.begin(0x80 | TX)
                if action == 2:
                    self.assertEqual(host.begin(RX), rx[0] if rx else 0)
                host.cycle(finish=bool(action), data=value)
                if pc == 0 and tx:
                    word = tx.popleft()
                    pc = 1
                elif pc == 1:
                    pc = 2
                elif pc == 2 and len(rx) < 2:
                    rx.append(word)
                    pc = 0
                if enqueue:
                    tx.append(value)
                if dequeue:
                    rx.popleft()
                engine = host.adapter.engine
                self.assertEqual((engine.pc, list(engine.tx), list(engine.rx)),
                                 (pc, list(tx), list(rx)), (seed, cycle))
            self.assertGreater(errors, 100)

    def test_overrun_w1c_collision_and_reset(self):
        host = device('push noblock')
        host.adapter.engine.rx.extend((1, 2))
        self.assertEqual(peek(host, EVENTS), 0)
        write(host, EVENTS, RX_OVERRUN)
        self.assertTrue(host.adapter.engine.rx_overrun)
        self.assertEqual(list(host.adapter.engine.rx), [1, 2])
        write(host, CONTROL, STOP)
        self.assertEqual(peek(host, EVENTS), RX_OVERRUN)
        write(host, EVENTS, RX_OVERRUN)
        self.assertEqual(peek(host, EVENTS), 0)
        write(host, CONTROL, RUN)
        self.assertTrue(host.adapter.engine.rx_overrun)
        write(host, CONTROL, RESET)
        self.assertEqual(peek(host, EVENTS), 0)
        self.assertFalse(host.adapter.enabled)

    def test_uart_overrun_is_visible_through_host_registers(self):
        source = (Path(__file__).resolve().parent / 'asm/uart_rx.asm').read_text()
        host = device(source.replace('push block', 'push noblock'),
                      Cfg(in_shift_right=True, out_shift_right=True), clkdiv=DIV)
        for pin in [1] * BIT + frames(0x31, 0x32, 0x33) + [1] * BIT:
            host.cycle(ui_inputs=pin)
        self.assertEqual(peek(host, EVENTS), RX_OVERRUN)
        for value in (0x31, 0x32):
            self.assertEqual(host.begin(RX), value)
            host.cycle(finish=True, ui_inputs=1)
        write(host, EVENTS, RX_OVERRUN)
        for pin in [1] * BIT + frames(0xA5) + [1] * BIT:
            host.cycle(ui_inputs=pin)
        self.assertEqual(host.begin(RX), 0xA5)
        host.cycle(finish=True, ui_inputs=1)
        self.assertEqual(peek(host, EVENTS), 0)


if __name__ == '__main__':
    unittest.main()
