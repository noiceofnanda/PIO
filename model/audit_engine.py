"""Executable experiments for the v15 spec draft, using the v14 reference."""
import unittest
from pathlib import Path

from audit_instruction_timing import BIT, DIV, program, serialize, uart_frame
from cycle import CycleAdapter
from host_fabric import HostFabric
from models import run_i2c_read
from isa import Cfg, Engine, apply_wrap, assemble
from protocols import i2c_master

ROOT = Path(__file__).resolve().parent


class V15Draft(unittest.TestCase):
    def test_side_set_with_backpressure(self):
        cases = (
            ('wait 1 pin 0', {}, None, 0, 1),
            ('out x, 1', dict(autopull=True, out_shift_right=True), 'tx', 0, 0),
            ('in pins, 1', dict(autopush=True, push_threshold=1), 'rx', 1, 0),
        )
        for instruction, options, queue, first, last in cases:
            with self.subTest(instruction=instruction):
                cfg = Cfg(sideset_count=1, **options)
                words, _, _ = assemble(f'{instruction} side 1 [2]\nnop side 0', cfg)
                engine = Engine(words, cfg, fifo_depth=1)
                if queue == 'rx':
                    engine.rx.append(0xCAFE)
                trace = []
                for pins in [first, first]:
                    engine.step(pins)
                    trace.append((engine.pc, engine.out_lat, engine.delay, engine.x, engine.isr_cnt))
                if queue == 'rx':
                    self.assertEqual(list(engine.rx), [0xCAFE])
                    engine.rx.popleft()
                if queue == 'tx':
                    engine.tx.append(1)
                for _ in range(4):
                    engine.step(last)
                    trace.append((engine.pc, engine.out_lat, engine.delay, engine.x, engine.isr_cnt))
                x = int(queue == 'tx')
                self.assertEqual(trace, [(0, 1, 0, 0, 0)] * 2 +
                                 [(1, 1, 2, x, 0), (1, 1, 1, x, 0),
                                  (1, 1, 0, x, 0), (2, 0, 0, x, 0)])
                if queue == 'rx':
                    self.assertEqual(list(engine.rx), [0])
                print(instruction, trace)

    def test_uart_overflow_and_recovery(self):
        for phase in range(DIV):
            adapter = program('uart_rx', Cfg(in_shift_right=True, out_shift_right=True),
                              clkdiv=DIV, fifo_depth=2)

            def send(pins):
                for pin in pins:
                    adapter.cycle(pin)

            send([1] * (BIT + phase))
            send(serialize(sum((uart_frame(byte) for byte in range(0x31, 0x36)), [])))
            send([1] * BIT)
            self.assertEqual(list(adapter.engine.rx), [0x31, 0x32])
            self.assertEqual(adapter.engine.isr, 0x33)
            self.assertTrue(adapter.engine.in_prog)
            self.assertIsNone(adapter.fault)
            age = adapter.stall_age
            adapter.engine.rx.popleft()
            send([1] * DIV)
            self.assertEqual(list(adapter.engine.rx), [0x32, 0x33])
            adapter.engine.rx.clear()
            send(serialize(uart_frame(0xA5)) + [1] * BIT)
            self.assertEqual(list(adapter.engine.rx), [0xA5])
            print(f'phase {phase}: queued 31 32, pending 33, lost 34 35, recovered A5; stall={age} ticks')

    def test_two_byte_i2c_ack_then_nack(self):
        for divider in (1, 3):
            for stretch in (0, 25):
                cfg, _, _, claim = i2c_master()
                source = (ROOT / 'asm/i2c_read2_experiment.asm').read_text()
                words, labels, _ = assemble(source, cfg)
                adapter = CycleAdapter(words, apply_wrap(cfg, labels), clkdiv=divider)
                fabric = HostFabric([adapter], [claim], validate_cfg=True)
                result = run_i2c_read(clkdiv=divider, stretch=stretch, adapter=adapter,
                                      fabric=fabric, regs={0x2A: 0xC3, 0x2B: 0x5A})
                self.assertEqual(len(words), 32)
                self.assertEqual(result['rx'], [0xC35A])
                self.assertEqual(result['log'], ['S', 'addr:A0', 'reg:2A', 'S',
                                                 'addr:A1', 'ACK', 'NACK', 'P'])
                self.assertEqual(result['fault_bits'], 0)
                stop_tick = next(tick for tick, pc, _, _, _ in adapter.trace
                                 if pc == cfg.wrap_bottom and tick > divider)
                print(f'I2C div={divider} stretch={stretch}: {len(words)} words; '
                      f'wrap after STOP at system cycle {stop_tick}')


    def test_host_selected_i2c_length(self):
        source = (ROOT / 'asm/i2c_read_variable_experiment.asm').read_text()
        baseline = (ROOT / 'asm/i2c_read_variable_sizing.asm').read_text()
        cfg, _, _, _ = i2c_master()
        with self.assertRaisesRegex(ValueError, 'program needs 33 words'):
            assemble(baseline, cfg)
        for length in (1, 2, 3, 8):
            for divider, stretch in ((1, 0), (3, 25)):
                cfg, _, _, claim = i2c_master()
                cfg.autopull = True
                cfg.pull_threshold = 8
                words, labels, _ = assemble(source, cfg)
                adapter = CycleAdapter(words, apply_wrap(cfg, labels), clkdiv=divider)
                fabric = HostFabric([adapter], [claim], validate_cfg=True)
                expected = [0xC3 ^ (n * 19) for n in range(length)]
                regs = {0x2A + n: byte for n, byte in enumerate(expected)}
                tx = (0xA000, 0x2A00, 0xA100, length - 1)
                result = run_i2c_read(clkdiv=divider, stretch=stretch, adapter=adapter,
                                      fabric=fabric, regs=regs, txwords=tx, cycles=14000)
                self.assertEqual(len(words), 32)
                self.assertEqual(result['rx'], expected)
                self.assertEqual(result['log'], ['S', 'addr:A0', 'reg:2A', 'S', 'addr:A1'] +
                                 ['ACK'] * (length - 1) + ['NACK', 'P'])
                self.assertEqual(result['fault_bits'], 0)
                stop_tick = next(tick for tick, pc, _, _, _ in adapter.trace
                                 if pc == cfg.wrap_bottom and tick > divider)
                print(f'I2C variable length={length} div={divider} stretch={stretch}: '
                      f'{len(words)} words, wrap after STOP at system cycle {stop_tick}')


if __name__ == '__main__':
    unittest.main()
