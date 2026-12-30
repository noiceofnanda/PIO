"""Independent UART stimulus/decoder and focused verification of the frozen v14 model."""
import unittest
import random
from collections import Counter
from pathlib import Path

from cycle import CycleAdapter
from host_fabric import HostFabric, PadClaim
from isa import Cfg, Engine, apply_wrap, assemble, dec_sd, enc_sd

HERE = Path(__file__).resolve().parent
DIV = 8
BIT = 12 * DIV


def program(name, cfg, **kwargs):
    words, labels, _ = assemble((HERE / 'asm' / (name + '.asm')).read_text(), cfg)
    return CycleAdapter(words, apply_wrap(cfg, labels), **kwargs)


def uart_frame(byte, stop=1):
    return [0] + [(byte >> bit) & 1 for bit in range(8)] + [stop]


def uart_rx(waveform):
    adapter = program('uart_rx', Cfg(in_shift_right=True, out_shift_right=True),
                      clkdiv=DIV, fifo_depth=16)
    for pin in waveform:
        adapter.cycle(pin)
    return list(adapter.engine.rx)


def serialize(bits, width=BIT):
    return [pin for pin in bits for _ in range(width)]


class Uart(unittest.TestCase):
    def test_rx_all_bytes_phase_and_baud(self):
        # Check both sides of nominal baud at integer clock periods.
        # Use the inner endpoints for the verified margin.
        for width in (92, 96, 100):
            for phase in range(DIV):
                for byte in range(256):
                    waveform = [1] * (BIT + phase) + serialize(uart_frame(byte), width) + [1] * BIT
                    self.assertEqual(uart_rx(waveform), [byte], (width, phase, byte))

    def test_rx_glitch_bad_stop_break_and_recovery(self):
        for phase in range(DIV):
            idle = [1] * (BIT + phase)
            recovery = [1] * (2 * BIT) + serialize(uart_frame(0xA5)) + [1] * BIT
            self.assertEqual(uart_rx(idle + [0] * 32 + recovery), [0xA5], phase)
            bad_stop = serialize(uart_frame(0x35, stop=0))
            self.assertEqual(uart_rx(idle + bad_stop + recovery), [0x8000, 0xA5], phase)
            self.assertEqual(uart_rx(idle + [0] * (20 * BIT) + recovery), [0x8000, 0xA5], phase)

    def test_tx_all_bytes(self):
        adapter = program('uart_tx', Cfg(out_shift_right=True, out_reset=1), clkdiv=DIV)
        adapter.engine.tx.extend(range(256))
        waveform = []
        for _ in range(256 * 123 * DIV + BIT):
            waveform.append(adapter.engine.out_lat & 1)
            adapter.cycle(0)
        previous_end = 0
        for byte in range(256):
            start = waveform.index(0, previous_end)
            # Check every clock of every bit, including the complete stop bit.
            self.assertEqual(waveform[start:start + 10 * BIT], serialize(uart_frame(byte)), byte)
            previous_end = start + 10 * BIT

    def test_side_set_on_stall_and_delay_after_retirement(self):
        cfg = Cfg(sideset_count=1)
        words, _, _ = assemble('wait 1 pin 0 side 1 [2]\nnop side 0', cfg)
        engine = Engine(words, cfg)
        observed = []
        for pins in (0, 0, 1, 0, 0, 0):
            engine.step(pins)
            observed.append((engine.pc, engine.out_lat, engine.delay))
        self.assertEqual(observed, [(0, 1, 0), (0, 1, 0), (1, 1, 2),
                                    (1, 1, 1), (1, 1, 0), (2, 0, 0)])


class ModelProperties(unittest.TestCase):
    def test_side_delay_field_round_trip(self):
        canonical = total = 0
        for side_count in range(6):
            for optional in (False, True):
                if optional and side_count in (0, 5):
                    continue
                cfg = Cfg(sideset_count=side_count, sideset_opt=optional)
                for raw in range(32):
                    side, delay = dec_sd(cfg, raw)
                    encoded = enc_sd(cfg, side, delay)
                    self.assertEqual(dec_sd(cfg, encoded), (side, delay))
                    canonical += raw == encoded
                    total += 1
        self.assertEqual((total, canonical), (320, 271))

    def test_random_jmp_bounds_and_bank_locality(self):
        for seed in (14, 20261218, 20270118):
            rng = random.Random(seed)
            coverage = set()
            for _ in range(10000):
                size = rng.choice((32, 64))
                pc = rng.randrange(size)
                cond = rng.randrange(8)
                target = rng.randrange(32)
                cfg = Cfg(mem_words=size, wrap_bottom=pc, wrap_top=pc)
                words = [0] * size
                words[pc] = cond << 5 | target
                engine = Engine(words, cfg)
                engine.x, engine.y = rng.randrange(2), rng.randrange(2)
                engine.osr_shifted = rng.choice((0, 16))
                pins = rng.randrange(2)
                take = (True, not engine.x, bool(engine.x), not engine.y, bool(engine.y),
                        engine.x != engine.y, bool(pins), engine.osr_shifted < 16)[cond]
                coverage.add((size, pc // 32, cond, take))
                engine.step(pins)
                self.assertEqual(engine.pc, (pc & 32) | target if take else pc)
            self.assertEqual(len(coverage), 45)

    def test_uart_back_to_back_nominal(self):
        for phase in range(DIV):
            frames = sum((uart_frame(byte) for byte in range(16)), [])
            waveform = [1] * (BIT + phase) + serialize(frames) + [1] * BIT
            self.assertEqual(uart_rx(waveform), list(range(16)))


def classify_raw_words():
    """One direct engine step per raw word at default Cfg, with no FIFO traffic."""
    counts = Counter()
    for word in range(65536):
        engine = Engine([word], Cfg())
        try:
            engine.step(0)
            outcome = 'stall' if engine.in_prog else 'retires'
        except (AssertionError, KeyError, ValueError) as error:
            outcome = type(error).__name__
        counts[(word >> 13, outcome)] += 1
    for key, count in sorted(counts.items()):
        print('opcode', key[0], key[1], count)


def findings():
    """Print evidence against the unmodified model without masking suite failures."""
    adapter = CycleAdapter([0], Cfg())
    fabric = HostFabric([adapter], [PadClaim(exclusive=1)])
    adapter.abort()
    fabric.cycle()
    before = fabric.fault_bits[0]
    fabric.clear_fault_w1c(0, 4)
    cleared = fabric.fault_bits[0]
    fabric.cycle()
    print('F1 fault before/after clear/next cycle:', before, cleared, fabric.fault_bits[0])
    fabric.reset_engine(0)
    try:
        fabric.switch_program(0, Cfg(mem_words=64), PadClaim(exclusive=2))
    except ValueError as error:
        print('F2 rejected switch:', error, 'claim:', fabric.claims[0].exclusive, 'enabled:', adapter.enabled)

    adapter = CycleAdapter([0], Cfg(out_reset=0x100))
    fabric = HostFabric([adapter], [PadClaim(open_drain=0x100)])
    adapter.engine.dirs = 0x100
    fabric.cycle()
    print('F3 open-drain reset latch and first drive fault:', hex(adapter.engine.out_lat), fabric.fault_bits[0])

    for source in ('wait 1 flag 0', 'wait 2 pin 0', 'wait 1 pin 32'):
        try:
            words, _, _ = assemble(source, Cfg())
        except ValueError:
            print('F4 rejected:', source)
            continue
        print('F4 accepted:', source, hex(words[0]))
        try:
            Engine(words, Cfg()).step(0)
        except AssertionError as error:
            print('F4 runtime error:', error)

    for address, instruction in ((31, 'nop'), (0, 'out pc, 6')):
        cfg = Cfg(mem_words=64, wrap_bottom=address, wrap_top=63, out_shift_right=True)
        words = [0] * 64
        words[address] = assemble(instruction, cfg)[0][0]
        words[32] = assemble('set pindirs, 1', cfg)[0][0]
        cfg.set_base = 8
        adapter = CycleAdapter(words, cfg)
        HostFabric([adapter], [PadClaim()], validate_cfg=True)
        adapter.engine.osr = 32
        adapter.engine.step(0)
        adapter.engine.step(0)
        print('F5 bank crossing accepted:', instruction, 'PC:', adapter.engine.pc,
              'dirs:', hex(adapter.engine.dirs))

    # Representative raw words for every undefined operand class.
    for word in (0x2020, 0x4081, 0x60C1, 0x8001, 0xA004, 0xA018, 0xC060, 0xE0A1):
        engine = Engine([word], Cfg())
        try:
            engine.step(0)
            result = 'retires'
        except (KeyError, AssertionError) as error:
            result = type(error).__name__
        print('F6 raw', hex(word), result)


if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['--findings']:
        findings()
        classify_raw_words()
    else:
        unittest.main()


