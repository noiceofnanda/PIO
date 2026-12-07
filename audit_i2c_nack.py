"""64-word v14 experiment for phase-tagged I2C target NACK and same-engine recovery."""
from pathlib import Path
import unittest

from cycle_v14 import CycleAdapter
from host_fabric import HostFabric
from models import I2CSlave
from pioplus_v14 import apply_wrap, assemble, build_image
from protocols import i2c_master

ASM = Path(__file__).resolve().parent / 'asm'
TX = (0xA000, 0x2A00, 0xA100, 1)


def assembled():
    cfg, _, _, claim = i2c_master(mem_words=64)
    cfg.autopull = True
    cfg.pull_threshold = 8
    main, labels, _ = assemble((ASM / 'i2c_read_variable_nack_bank0.asm').read_text(), cfg)
    # SET can load a bank-0 address directly. Resolve those two immediates before
    # assembling the separately placed bank-1 segment.
    extension_source = (ASM / 'i2c_read_variable_nack_bank1.asm').read_text()
    for name in ('readbyte', 'stop'):
        extension_source = extension_source.replace(f'set x, {name}', f'set x, {labels[name]}')
    extension, ext_labels, _ = assemble(extension_source, cfg)
    vector, vector_labels, _ = assemble(
        f".org 63\njmp {ext_labels['target_error']} side 1", cfg)
    image = build_image(64, (main, labels), (extension, ext_labels), (vector, vector_labels))
    return apply_wrap(cfg, labels), claim, image, (len(main), len(extension), len(vector))


class NackSlave(I2CSlave):
    def __init__(self, target, stretch):
        super().__init__(0x50, {0x2A: 0xC3, 0x2B: 0x5A}, stretch)
        self.target = target

    def step(self, sda, scl):
        size = len(self.log)
        super().step(sda, scl)
        if len(self.log) > size and self.log[-1] == self.target:
            self.ok = self.sda_low = False
            self.target = None


def transaction(adapter, fabric, slave):
    adapter.engine.tx.extend(TX)
    start = len(slave.log)
    rx = []
    first_cycle = adapter.cycles
    for _ in range(10000):
        ext = (int(slave.sda_low) << 8) | (int(slave.scl_low) << 9)
        _, pads, oe = fabric.cycle(uio_inputs=0xFF, external_low=ext)
        levels = ((0xFF & ~oe) | (pads & oe)) & ~(ext >> 8)
        slave.step(levels & 1, (levels >> 1) & 1)
        while adapter.engine.rx:
            rx.append(adapter.engine.rx.popleft())
        if len(slave.log) > start and slave.log[-1] == 'P':
            return rx, slave.log[start:], adapter.cycles - first_cycle
    raise AssertionError((rx, slave.log[start:], adapter.engine.pc))


class TargetNack(unittest.TestCase):
    def test_target_nack_stop_and_retry(self):
        cfg, claim, image, sizes = assembled()
        self.assertEqual(sizes, (32, 9, 1))
        for divider, stretch in ((1, 0), (3, 25)):
            for target, marker, failure_log in (
                ('addr:A0', 0xFFFD, ['S', 'addr:A0', 'P']),
                ('reg:2A', 0xFFFE, ['S', 'addr:A0', 'reg:2A', 'P']),
                ('addr:A1', 0xFFFF, ['S', 'addr:A0', 'reg:2A', 'S', 'addr:A1', 'P']),
            ):
                with self.subTest(target=target, divider=divider):
                    adapter = CycleAdapter(image, cfg, clkdiv=divider)
                    fabric = HostFabric([adapter], [claim], validate_cfg='declared')
                    slave = NackSlave(target, stretch)
                    result, events, fail_cycles = transaction(adapter, fabric, slave)
                    self.assertEqual(result, [marker])
                    self.assertEqual(events, failure_log)
                    self.assertEqual(len(adapter.engine.tx), 0)
                    result, events, retry_cycles = transaction(adapter, fabric, slave)
                    self.assertEqual(result, [0xC3, 0x5A])
                    self.assertEqual(events, ['S', 'addr:A0', 'reg:2A', 'S',
                                              'addr:A1', 'ACK', 'NACK', 'P'])
                    self.assertEqual(fabric.fault_bits, [0])
                    self.assertEqual(len(adapter.engine.tx), 0)
                    print(f'div={divider} stretch={stretch} {target} -> {marker:04x}; '
                          f'STOP in {fail_cycles} cycles, retry in {retry_cycles} cycles')


if __name__ == '__main__':
    unittest.main()
