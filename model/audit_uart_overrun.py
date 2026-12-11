"""UART overrun experiment using v14 PUSH NOBLOCK and a proposed sticky host bit."""
import unittest
from dataclasses import dataclass
from pathlib import Path

from audit_instruction_timing import BIT, DIV, program, serialize, uart_frame
from cycle import CycleAdapter
from isa import Cfg, apply_wrap, assemble

ROOT = Path(__file__).resolve().parent


@dataclass
class RxOverrun:
    pending: bool = False
    observed_drops: int = 0  # Test instrumentation; no architectural counter proposed.

    def cycle(self, adapter, pin, clear=False):
        engine = adapter.engine
        word = engine.mem[engine.pc]
        # Opcode 4, PUSH, nonblocking. A delayed tick does not execute PUSH.
        eligible = (adapter.enabled and engine.delay == 0 and
                    word & 0xE0A0 == 0x8000 and len(engine.rx) == engine.depth)
        advanced = adapter.cycle(pin)
        event = eligible and advanced
        self.observed_drops += int(event)
        self.pending = event or (self.pending and not clear)


def receiver(nonblocking, **kwargs):
    cfg = Cfg(in_shift_right=True, out_shift_right=True)
    if not nonblocking:
        return program('uart_rx', cfg, clkdiv=DIV, fifo_depth=2, **kwargs)
    source = (ROOT / 'asm/uart_rx.asm').read_text().replace('push block', 'push noblock')
    words, labels, _ = assemble(source, cfg)
    return CycleAdapter(words, apply_wrap(cfg, labels), clkdiv=DIV, fifo_depth=2, **kwargs)


def frames(*values):
    return serialize([bit for value in values for bit in uart_frame(value)])


def feed(adapter, status, waveform):
    for pin in waveform:
        status.cycle(adapter, pin)


class Overrun(unittest.TestCase):
    def test_burst_and_recovery_at_all_phases(self):
        for phase in range(DIV):
            initial = [1] * (BIT + phase)
            burst = frames(0x31, 0x32, 0x33, 0x34, 0x35)
            for nonblocking in (False, True):
                with self.subTest(phase=phase, nonblocking=nonblocking):
                    adapter = receiver(nonblocking)
                    status = RxOverrun()
                    feed(adapter, status, initial + burst + [1] * BIT)
                    self.assertEqual(list(adapter.engine.rx), [0x31, 0x32])
                    self.assertIsNone(adapter.fault)
                    self.assertEqual(status.pending, nonblocking)
                    self.assertEqual(status.observed_drops, 3 if nonblocking else 0)
                    adapter.engine.rx.clear()
                    feed(adapter, status, [1] * DIV)
                    self.assertEqual(list(adapter.engine.rx), [] if nonblocking else [0x33])
                    feed(adapter, status, frames(0xA5) + [1] * BIT)
                    self.assertEqual(list(adapter.engine.rx), [0xA5] if nonblocking else [0x33, 0xA5])
                    self.assertEqual(status.pending, nonblocking)
                    status.cycle(adapter, 1, clear=True)
                    self.assertFalse(status.pending)

    def test_drain_during_back_to_back_stream(self):
        # Drain after the third frame's discarded PUSH, before the fourth PUSH.
        for phase in range(DIV):
            adapter = receiver(True)
            status = RxOverrun()
            feed(adapter, status, [1] * (BIT + phase))
            adapter.engine.rx.extend((0x31, 0x32))
            stream = iter(frames(0x33, 0x34))
            for pin in stream:
                status.cycle(adapter, pin)
                if status.pending:
                    break
            self.assertTrue(status.pending)
            self.assertEqual(adapter.engine.rx.popleft(), 0x31)
            feed(adapter, status, list(stream) + [1] * BIT)
            self.assertEqual(list(adapter.engine.rx), [0x32, 0x34])
            self.assertEqual(status.observed_drops, 1)

    def test_clear_collision_and_rearm(self):
        adapter = receiver(True)
        engine = adapter.engine
        push_pc = next(pc for pc, word in enumerate(engine.mem)
                       if word & 0xE0A0 == 0x8000)
        engine.pc = push_pc
        engine.rx.extend((1, 2))
        status = RxOverrun(pending=True)
        feed(adapter, status, [1] * (DIV - 1))
        self.assertEqual(status.observed_drops, 0)
        status.cycle(adapter, 1, clear=True)
        self.assertTrue(status.pending)
        self.assertEqual(status.observed_drops, 1)
        status.cycle(adapter, 1, clear=True)
        self.assertFalse(status.pending)
        feed(adapter, status, [1] * (2 * BIT) + frames(0x42) + [1] * BIT)
        self.assertTrue(status.pending)
        self.assertEqual(status.observed_drops, 2)

    def test_bad_stop_record_can_also_overrun(self):
        adapter = receiver(True)
        status = RxOverrun()
        adapter.engine.rx.extend((1, 2))
        feed(adapter, status, [1] * BIT + serialize(uart_frame(0x42, stop=0)) + [1] * BIT)
        self.assertEqual(list(adapter.engine.rx), [1, 2])
        self.assertTrue(status.pending)
        self.assertEqual(status.observed_drops, 1)
        adapter.engine.rx.clear()
        feed(adapter, status, frames(0xA5) + [1] * BIT)
        self.assertEqual(list(adapter.engine.rx), [0xA5])


if __name__ == '__main__':
    unittest.main()
