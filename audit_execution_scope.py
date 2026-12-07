"""Acceptance and boundary tests for opt-in v15 execution policies."""
import unittest

from audit_i2c_nack import NackSlave, assembled, transaction
from host_fabric import PadClaim
from models import run_i2c_read, run_spi_read
from pioplus_v14 import Cfg, assemble
from protocols import combined_64
from scoped_v15 import BANK_BOUNDARY, ScopedAdapter, ScopedFabric


def word(source, cfg, pc=0):
    return assemble(f'.org {pc}\n{source}', cfg)[0][0]


class ExecutionScope(unittest.TestCase):
    def test_resident_program_switch(self):
        image, programs = combined_64()
        icfg, iclaim = programs['i2c']
        scfg, sclaim = programs['spi']
        adapter = ScopedAdapter(image, icfg, clkdiv=3)
        fabric = ScopedFabric([adapter], [iclaim])
        result = run_i2c_read(adapter=adapter, fabric=fabric)
        self.assertEqual(result['log'][-1], 'P')
        self.assertEqual(result['rx'], [0xC3])
        self.assertEqual(adapter.engine.scope, 'banked')
        fabric.stop(0)
        fabric.switch_program(0, scfg, sclaim)
        self.assertFalse(adapter.enabled)
        self.assertEqual(adapter.engine.pc, 32)
        self.assertEqual(adapter.idle_pc, 32)
        self.assertEqual(adapter.engine.mem, image)
        self.assertEqual(fabric.resolve_pads()[0] & 1, 1)
        fabric.run(0)
        rx, cs_low, _, _ = run_spi_read(adapter=adapter, fabric=fabric)
        self.assertFalse(cs_low)
        self.assertEqual(rx & 0xFF, 0xA7)
        self.assertEqual(fabric.fault_bits, [0])

    def test_full_image_i2c_and_target_nacks(self):
        cfg, claim, image, _ = assembled()
        for target, marker in (('addr:A0', 0xFFFD), ('reg:2A', 0xFFFE),
                               ('addr:A1', 0xFFFF)):
            adapter = ScopedAdapter(image, cfg, scope='full', clkdiv=3)
            fabric = ScopedFabric([adapter], [claim])
            slave = NackSlave(target, 25)
            self.assertEqual(transaction(adapter, fabric, slave)[0], [marker])
            self.assertEqual(transaction(adapter, fabric, slave)[0], [0xC3, 0x5A])
            self.assertEqual(fabric.fault_bits, [0])
            self.assertTrue(any(pc >= 32 for _, pc, *_ in adapter.trace))

    def test_boundary_faults_before_target_fetch_and_rolls_back_tick(self):
        for pc, target in ((31, 32), (63, 0)):
            start = pc - 31
            for instruction in ('nop side 0', 'mov pc, x side 0', 'out pc, 6 side 0'):
                with self.subTest(pc=pc, instruction=instruction):
                    cfg = Cfg(mem_words=64, wrap_bottom=start, wrap_top=pc-1,
                              sideset_count=1, out_shift_right=True, autopull=True)
                    image = [0] * 64
                    image[pc] = word(instruction, cfg, pc)
                    image[target] = word('set y, 31 side 0', cfg, target)
                    adapter = ScopedAdapter(image, cfg)
                    fabric = ScopedFabric([adapter], [PadClaim(exclusive=1, idle_value=1)])
                    engine = adapter.engine
                    engine.pc = pc
                    engine.x = target
                    engine.tx.append(target)
                    initial_osr = engine.osr, engine.osr_shifted
                    fabric.cycle()
                    self.assertEqual((engine.pc, engine.y, engine.out_lat), (pc, 0, 1))
                    self.assertEqual((engine.osr, engine.osr_shifted), initial_osr)
                    self.assertEqual(list(engine.tx), [target])
                    self.assertEqual(engine.dirs, 0)
                    self.assertFalse(adapter.enabled)
                    self.assertEqual(fabric.resolve_pads()[0] & 1, 1)
                    self.assertEqual(fabric.fault_bits, [BANK_BOUNDARY])
                    fabric.clear_fault_w1c(0, BANK_BOUNDARY)
                    fabric.cycle()
                    self.assertEqual(fabric.fault_bits, [0])
                    self.assertEqual(engine.y, 0)

    def test_wrap_and_explicit_jump_precedence(self):
        for size, start in ((32, 0), (64, 0), (64, 32)):
            last = start + 31
            cfg = Cfg(mem_words=size, wrap_bottom=start, wrap_top=last)
            for source, expected in (('nop', start), (f'jmp {start + 1}', start + 1),
                                     ('mov pc, x', start + 2)):
                image = [0] * size
                image[last] = word(source, cfg, last)
                adapter = ScopedAdapter(image, cfg)
                adapter.engine.pc = last
                adapter.engine.x = start + 2
                adapter.cycle(0)
                self.assertEqual(adapter.engine.pc, expected)
            cfg.wrap_top = last - 1
            image[last] = word('nop', cfg, last)
            adapter = ScopedAdapter(image, cfg)
            adapter.engine.pc = last
            adapter.cycle(0)
            self.assertEqual(adapter.fault, 'BANK_BOUNDARY')

    def test_full_image_crosses_both_physical_boundaries(self):
        cfg = Cfg(mem_words=64, wrap_top=30)
        image = [0] * 64
        for pc in (31, 63):
            image[pc] = word('nop', cfg, pc)
        adapter = ScopedAdapter(image, cfg, scope='full')
        for start, expected in ((31, 32), (63, 0)):
            adapter.engine.pc = start
            adapter.cycle(0)
            self.assertEqual(adapter.engine.pc, expected)
            self.assertIsNone(adapter.fault)

    def test_42_word_program_faults_under_banked_scope(self):
        cfg, claim, image, _ = assembled()
        adapter = ScopedAdapter(image, cfg, clkdiv=3)
        fabric = ScopedFabric([adapter], [claim])
        result = run_i2c_read(
            adapter=adapter, fabric=fabric, txwords=(0xA000, 0x2A00, 0xA100, 1))
        self.assertEqual(result['fault_bits'], BANK_BOUNDARY)
        self.assertEqual(result['rx'], [0xC3])
        self.assertEqual(adapter.engine.pc, 31)
        self.assertEqual(fabric.resolve_pads()[2], 0)

    def test_full_image_validates_other_bank_writes(self):
        cfg = Cfg(mem_words=64, wrap_top=31, set_base=2)
        image = [0] * 64
        image[32] = word('set pins, 1', cfg, 32)
        adapter = ScopedAdapter(image, cfg)
        fabric = ScopedFabric([adapter], [PadClaim()])
        fabric.stop(0)
        with self.assertRaisesRegex(ValueError, 'not claimed'):
            fabric.switch_program(0, cfg, scope='full')
        self.assertEqual(adapter.engine.scope, 'banked')
        fabric.switch_program(0, cfg, PadClaim(exclusive=4), scope='full')
        self.assertEqual(adapter.engine.scope, 'full')
        fabric.run(0)
        adapter.engine.pc = 32
        fabric.cycle()
        self.assertEqual(fabric.resolve_pads()[0], 4)

    def test_rejection_preserves_live_engine_and_pads(self):
        cfg = Cfg(mem_words=64)
        initial = PadClaim(exclusive=1, idle_value=1)
        adapter = ScopedAdapter([0], cfg)
        other = ScopedAdapter([0], cfg)
        fabric = ScopedFabric([adapter, other], [initial, PadClaim(exclusive=2)])
        adapter.engine.tx.append(1)
        adapter.engine.rx.append(2)
        adapter.engine.x = 3

        def state():
            e = adapter.engine
            return (e, e.cfg, e.pc, e.x, list(e.tx), list(e.rx), adapter.enabled,
                    adapter.idle_pc, adapter.cycles, fabric.claims[0], fabric.resolve_pads())

        before = state()
        with self.assertRaisesRegex(RuntimeError, 'require a stopped engine'):
            fabric.switch_program(0, cfg, PadClaim(exclusive=4))
        self.assertEqual(state(), before)
        fabric.stop(0)
        before = state()
        for candidate, claim, options in (
            (Cfg(), PadClaim(exclusive=4), {}),
            (cfg, PadClaim(exclusive=4), {'idle_pc': 32}),
            (Cfg(mem_words=64, wrap_bottom=31, wrap_top=32), PadClaim(exclusive=4), {}),
            (cfg, PadClaim(exclusive=2), {}),
        ):
            with self.assertRaises(ValueError):
                fabric.switch_program(0, candidate, claim, **options)
            self.assertEqual(state(), before)

        fabric.switch_program(0, cfg, PadClaim(exclusive=4, idle_value=4))
        self.assertFalse(adapter.enabled)
        self.assertEqual(list(adapter.engine.tx), [])
        self.assertEqual(list(adapter.engine.rx), [])
        self.assertEqual(adapter.engine.x, 0)
        self.assertEqual(fabric.resolve_pads()[0], 4)


if __name__ == '__main__':
    unittest.main()
