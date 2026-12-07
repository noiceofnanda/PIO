"""Exhaustive encoding partition and event-level fault register tests."""
import unittest

from audit_encoding import decode_operand
from host_fabric import FAULT_ABORT, FAULT_CONFLICT, FAULT_STALL, FAULT_WAIT, PadClaim
from pioplus_v14 import Cfg
from scoped_v15 import (ILLEGAL_INSTRUCTION, ScopedAdapter, ScopedFabric, assemble_scoped,
                        valid_instruction)


class Decoder(unittest.TestCase):
    def test_all_raw_words(self):
        valid = 0
        for word in range(65536):
            op, operand = word >> 13, word & 255
            status_alias = op == 5 and operand & 31 in (4, 12, 20)
            expected = decode_operand(op, operand) is not None or status_alias
            self.assertEqual(valid_instruction(word), expected, f'{word:04x}')
            valid += expected
        self.assertEqual(valid, 28288)
        self.assertEqual(65536 - valid, 37248)

    def test_reserved_words_fault_before_side_set(self):
        fields = (0x20, 0x81, 0xC1, 0x01, 0x18, 0x60, 0xA1)
        for op, operand in enumerate(fields, 1):
            cfg = Cfg(sideset_count=1)
            adapter = ScopedAdapter([op << 13 | operand], cfg)
            fabric = ScopedFabric([adapter], [PadClaim(exclusive=1, idle_value=1)])
            e = adapter.engine
            e.x = 7
            e.tx.append(0xF00D)
            fabric.cycle()
            self.assertEqual((e.pc, e.x, e.out_lat, list(e.tx)), (0, 7, 1, [0xF00D]))
            self.assertEqual(fabric.fault_bits, [ILLEGAL_INSTRUCTION])
            self.assertFalse(adapter.enabled)
            self.assertEqual(fabric.resolve_pads(), (1, 0, 0))

    def test_strict_wait_and_defined_status(self):
        for source in ('wait 1 flag 0', 'wait 2 pin 0', 'wait 1 pin 32',
                       'wait 1 pin -1', 'label: wait 1 flag 0 side 1 [3]'):
            with self.assertRaises(ValueError):
                assemble_scoped(source, Cfg())
        words, _, _ = assemble_scoped('wait 0 pin 15\nmov x, ~status\nmov y, ::x', Cfg())
        adapter = ScopedAdapter(words, Cfg())
        adapter.cycle(0)
        adapter.cycle(0)
        adapter.cycle(0)
        self.assertEqual((adapter.engine.x, adapter.engine.y), (0xFFFF, 0xFFFF))


class FaultRegister(unittest.TestCase):
    def test_each_legacy_event_can_be_cleared_while_engine_remains_disabled(self):
        for bit, code, options in (
            (FAULT_ABORT, 0, {}),
            (FAULT_WAIT, 0x2080, {'wait_timeout_ticks': 1}),
            (FAULT_STALL, 0x80A0, {'stall_timeout_ticks': 1}),
            (FAULT_CONFLICT, 0, {}),
        ):
            with self.subTest(bit=bit):
                adapter = ScopedAdapter([code], Cfg(), watchdog_policy='strict', **options)
                fabric = ScopedFabric([adapter], [PadClaim()])
                fabric.set_irq_enable(0, bit)
                if bit == FAULT_ABORT:
                    adapter.abort()
                elif bit == FAULT_CONFLICT:
                    adapter.engine.dirs = 0x100
                fabric.cycle()
                self.assertEqual(fabric.fault_bits, [bit])
                self.assertTrue(fabric.irq(0))
                fabric.clear_fault_w1c(0, bit)
                fabric.cycle()
                self.assertEqual(fabric.fault_bits, [0])
                self.assertFalse(fabric.irq(0))
                self.assertFalse(adapter.enabled)

    def test_pending_event_wins_over_clear_and_sticky_bits_survive_reset(self):
        adapter = ScopedAdapter([0], Cfg())
        fabric = ScopedFabric([adapter], [PadClaim()])
        adapter.abort()
        fabric.cycle()
        fabric.reset_engine(0)
        self.assertEqual(fabric.fault_bits, [FAULT_ABORT])
        adapter.abort()
        fabric.clear_fault_w1c(0, FAULT_ABORT)
        self.assertEqual(fabric.fault_bits, [FAULT_ABORT])
        fabric.clear_fault_w1c(0, FAULT_ABORT)
        self.assertEqual(fabric.fault_bits, [0])


if __name__ == '__main__':
    unittest.main()
