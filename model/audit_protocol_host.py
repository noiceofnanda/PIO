"""Protocol acceptance through v15 host registers, including paced depth-two TX."""
from itertools import groupby
from pathlib import Path
import unittest

from audit_host import peek, write
from audit_i2c_nack import NackSlave, TX, assembled
from audit_uart_overrun import frames
from audit_instruction_timing import BIT, DIV
from host_fabric import PadClaim
from host import ABORT, APPLY, CONTROL, EVENTS, LEVEL, RUN, RX, RX_OVERRUN, STATUS, STOP, HostRegisters
from models import SpiSlaveMode0
from isa import Cfg, apply_wrap, assemble
from protocols import spi_master
from engine import ScopedAdapter, ScopedFabric
from usb_review import verify as usb

ROOT = Path(__file__).resolve().parent
SLOT = 1440  # 24 management clocks at 1 MHz, on a 60 MHz system clock.


def load(image, cfg, claim, *, divider=1, idle=None, full=False, depth=4, rx_depth=2, watchdog=0):
    adapter = ScopedAdapter([], Cfg(mem_words=cfg.mem_words), fifo_depth=rx_depth)
    fabric = ScopedFabric([adapter], [PadClaim()])
    host = HostRegisters(fabric, tx_depth=depth)
    write(host, CONTROL, STOP)
    for i, instruction in enumerate(image):
        write(host, 0x40 + i, instruction)
    fields = {
        8: divider, 9: watchdog, 10: watchdog,
        0x10: cfg.wrap_bottom | (cfg.wrap_top << 6),
        0x11: (cfg.wrap_bottom if idle is None else idle) | (int(full) << 6),
        0x12: cfg.sideset_base | cfg.sideset_count << 4 | cfg.sideset_opt << 7 | cfg.side_pindir << 8,
        0x13: cfg.in_base | cfg.jmp_pin << 4,
        0x14: cfg.out_base | cfg.out_count << 4,
        0x15: cfg.set_base | cfg.set_count << 4,
        0x16: sum(int(v) << i for i, v in enumerate((cfg.in_shift_right, cfg.out_shift_right,
                                                    cfg.autopush, cfg.autopull))),
        0x17: cfg.push_threshold | cfg.pull_threshold << 5,
    }
    for address, name in enumerate(('exclusive', 'open_drain', 'idle_value', 'uio_safe_oe',
                                    'uio_safe_value', 'uio_oe_reset'), 0x18):
        fields[address] = getattr(claim, name)
    for address, value in fields.items():
        write(host, address, value)
    write(host, CONTROL, APPLY)
    assert not host.access_error and not host.program_dirty
    return host


def drain(host):
    result = []
    while host.adapter.engine.rx:
        result.append(host.begin(RX))
        host.cycle(finish=True)
    return result


class Protocols(unittest.TestCase):
    def test_spi_register_driven(self):
        cfg, image, _, claim = spi_master()
        host = load(image, cfg, claim, divider=3)
        slave = SpiSlaveMode0(0xA7)
        write(host, 4, 0x8F00)
        write(host, CONTROL, RUN)
        miso = 0
        for cycle in range(400):
            pads, _, _ = host.cycle(ui_inputs=miso)
            miso = slave.step(cycle, pads & 1, pads >> 1 & 1)
        self.assertEqual([x & 255 for x in drain(host)], [0xA7])
        self.assertEqual(host.fabric.resolve_pads()[0] & 1, 1)

    def test_i2c_nack_and_retry_with_finite_tx(self):
        cfg, claim, image, _ = assembled()
        for depth in (4, 2):
            for target, marker in (('addr:A0', 0xFFFD), ('reg:2A', 0xFFFE), ('addr:A1', 0xFFFF)):
                with self.subTest(depth=depth, target=target):
                    host = load(image, cfg, claim, full=True, depth=depth,
                                watchdog=2 * SLOT)
                    slave = NackSlave(target, 25)
                    def packet():
                        for word in TX[:depth]:
                            write(host, 4, word)
                        write(host, CONTROL, RUN)
                        remaining = iter(TX[depth:])
                        next_word = next(remaining, None)
                        if next_word is not None:
                            host.begin(0x84)
                        completed = False
                        worst_stall = 0
                        start = len(slave.log)
                        for cycle in range(1, 6500):
                            ext = (int(slave.sda_low) << 8) | (int(slave.scl_low) << 9)
                            finish = next_word is not None and cycle % SLOT == 0
                            _, pins, oe = host.cycle(finish=finish, data=next_word or 0,
                                                      external_low=ext, uio_inputs=255)
                            levels = ((255 & ~oe) | (pins & oe)) & ~(ext >> 8)
                            slave.step(levels & 1, levels >> 1 & 1)
                            if finish:
                                next_word = next(remaining, None)
                                if next_word is not None:
                                    host.begin(0x84)
                            worst_stall = max(worst_stall, host.adapter.stall_age)
                            if len(slave.log) > start and slave.log[-1] == 'P':
                                completed = True
                                break
                        self.assertTrue(completed, (depth, target, slave.log))
                        result = drain(host)
                        print(f"I2C TX depth {depth}, {target}, RX {result}, max stall {worst_stall} ticks")
                        write(host, CONTROL, STOP)
                        for _ in range(10):
                            if not host.adapter.enabled:
                                break
                            host.cycle()
                        self.assertFalse(host.adapter.enabled)
                        self.assertFalse(host.access_error)
                        self.assertEqual(host.fabric.fault_bits, [0])
                        self.assertFalse(host.adapter.engine.tx)
                        return result
                    self.assertEqual(packet(), [marker])
                    self.assertEqual(packet(), [0xC3, 0x5A])

    def test_usb_host_load_waveforms_and_graceful_stop(self):
        image, _, size = usb.assemble()
        self.assertEqual(size, 54)
        self.assertEqual(image, [int(line, 16) for line in
                                 (ROOT / 'usb_review/usb_ls_tx.hex').read_text().splitlines()])
        cfg = Cfg(mem_words=64, wrap_top=63, set_base=8, set_count=2, out_base=8,
                  out_count=2, out_shift_right=True)
        host = load(image, cfg, PadClaim(exclusive=0x300), divider=2, full=True)
        for raw in (usb.packet(0x69, 0x1000), usb.packet(0xC3, 0), 0xFC000000, 0x0007E000):
            for word in usb.words(raw):
                write(host, 4, word)
            write(host, CONTROL, RUN)
            trace = []
            for cycle in range(1800):
                ticks = host.adapter.engine.ticks
                if cycle == 100:
                    write(host, CONTROL, STOP)
                    self.assertTrue(host.stop_pending)
                else:
                    host.cycle()
                if host.adapter.engine.ticks != ticks:
                    _, pins, oe = host.fabric.resolve_pads()
                    trace.append(pins & 3 if oe & 3 else None)
                if not host.adapter.enabled:
                    break
            start = trace.index(2)
            self.assertEqual(trace[start:start + len(usb.expected(raw))], usb.expected(raw))
            self.assertTrue(all(value is None for value in trace[start + len(usb.expected(raw)):]))
            self.assertEqual(host.adapter.engine.pc, host.adapter.idle_pc)
            self.assertFalse(host.stop_pending)
            self.assertEqual(host.fabric.resolve_pads()[2], 0)

    def test_ws2812_host_load_and_uart_overrun(self):
        cfg = Cfg(autopull=True, pull_threshold=8)
        image, labels, _ = assemble((ROOT / 'asm/ws2812_tx.asm').read_text(), cfg)
        host = load(image, apply_wrap(cfg, labels), PadClaim(exclusive=1), idle=labels["idle"])
        for value in (0xA500, 0xC300, 0x7E00):
            write(host, 4, value)
        write(host, CONTROL, RUN)
        pins = []
        for _ in range(5500):
            host.cycle()
            pins.append(host.fabric.resolve_pads()[0] & 1)
            if host.adapter.engine.stalled:
                break
        runs = [(value, len(list(span))) for value, span in groupby(pins)]
        highs = [n for value, n in runs if value]
        self.assertEqual(''.join('1' if n == 39 else '0' for n in highs), f'{0xA5C37E:024b}')
        self.assertEqual({n for value, n in runs[2:-1] if not value}, {36, 55})
        self.assertGreaterEqual(runs[-1][1], 3200)

        cfg = Cfg(in_shift_right=True, out_shift_right=True)
        source = (ROOT / 'asm/uart_rx.asm').read_text().replace('push block', 'push noblock')
        image, labels, _ = assemble(source, cfg)
        for rx_depth in (2, 8):
            with self.subTest(rx_depth=rx_depth):
                host = load(image, apply_wrap(cfg, labels), PadClaim(), divider=DIV,
                            rx_depth=rx_depth)
                write(host, CONTROL, RUN)
                incoming = list(range(0x31, 0x32 + rx_depth))
                for pin in [1] * BIT + frames(*incoming) + [1] * BIT:
                    host.cycle(ui_inputs=pin)
                self.assertEqual(peek(host, LEVEL), rx_depth << 8)
                self.assertEqual(peek(host, EVENTS), RX_OVERRUN)
                self.assertEqual(drain(host), incoming[:-1])
                write(host, EVENTS, RX_OVERRUN)
                for pin in [1] * BIT + frames(0xA5) + [1] * BIT:
                    host.cycle(ui_inputs=pin)
                self.assertEqual(drain(host), [0xA5])
                self.assertEqual(peek(host, EVENTS), 0)

    def test_ws2812_graceful_stop_at_pixel_boundary(self):
        cfg = Cfg(autopull=True, pull_threshold=8)
        image, labels, _ = assemble((ROOT / 'asm/ws2812_tx.asm').read_text(), cfg)
        for stop_cycle in (100, 2000, None):
            with self.subTest(stop_cycle=stop_cycle):
                host = load(image, apply_wrap(cfg, labels), PadClaim(exclusive=1),
                            idle=labels['idle'])
                for value in (0xA500, 0xC300, 0x7E00):
                    write(host, 4, value)
                write(host, CONTROL, RUN)
                pins = []
                for cycle in range(5500):
                    a = host.adapter
                    if cycle == stop_cycle or (stop_cycle is None and a.engine.stalled):
                        write(host, CONTROL, STOP)
                    else:
                        host.cycle()
                    pins.append(host.fabric.resolve_pads()[0] & 1)
                    if not a.enabled:
                        break
                self.assertFalse(a.enabled)
                self.assertFalse(host.stop_pending)
                self.assertEqual(a.engine.pc, labels['idle'])
                runs = [(v, len(list(span))) for v, span in groupby(pins)]
                self.assertEqual([n for v, n in runs if v],
                                 [39 if bit == '1' else 20 for bit in f'{0xA5C37E:024b}'])
                self.assertGreaterEqual(runs[-1][1], 3200)

    def test_usb_incomplete_preload_stalls_midpacket(self):
        image, _, _ = usb.assemble()
        cfg = Cfg(mem_words=64, wrap_top=63, set_base=8, set_count=2,
                  out_base=8, out_count=2, out_shift_right=True)
        host = load(image, cfg, PadClaim(exclusive=0x300), divider=2, full=True)
        write(host, 4, 0x6980)
        write(host, CONTROL, RUN)
        for _ in range(1500):
            host.cycle()
        a = host.adapter
        self.assertTrue(a.engine.stalled)
        self.assertNotEqual(a.engine.pc, a.idle_pc)
        self.assertEqual(host.fabric.resolve_pads()[2], 3)
        write(host, CONTROL, STOP)
        self.assertTrue(host.stop_pending)
        write(host, CONTROL, ABORT)
        self.assertEqual(host.fabric.resolve_pads()[2], 0)
        self.assertFalse(host.stop_pending)

    def test_reserved_pins_and_abort_pending_stop(self):
        for source, cfg in (
            ('set pins, 1', Cfg(set_base=7)),
            ('set pindirs, 1', Cfg(set_base=7)),
            ('out pins, 1', Cfg(out_base=7)),
            ('out pindirs, 1', Cfg(out_base=7)),
            ('mov pins, ~null', Cfg(out_base=7)),
            ('nop side 1', Cfg(sideset_base=7, sideset_count=1)),
        ):
            with self.subTest(source=source):
                words, labels, _ = assemble(source, cfg)
                host = load(words, apply_wrap(cfg, labels), PadClaim())
                write(host, CONTROL, RUN)
                self.assertEqual(host.fabric.fault_bits, [8])
                self.assertEqual(host.fabric.resolve_pads()[0] & 128, 0)
        cfg = Cfg()
        words, labels, _ = assemble('mov x, pins\nwait 1 pin 0', cfg)
        host = load(words, apply_wrap(cfg, labels), PadClaim())
        write(host, CONTROL, RUN)
        for _ in range(4):
            host.cycle(ui_inputs=0xE0)
        self.assertEqual(host.adapter.engine.x, 0)
        write(host, CONTROL, STOP)
        self.assertTrue(peek(host, STATUS) & 0x200)
        self.assertTrue(host.adapter.enabled)
        write(host, CONTROL, ABORT)
        self.assertFalse(host.stop_pending)
        self.assertEqual(host.fabric.fault_bits, [4])


if __name__ == '__main__':
    unittest.main()
