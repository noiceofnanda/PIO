"""Final ISA tests: CRC unit, assembler directives, 64-word banking, reset registers."""
import random, unittest
from pioplus_v14 import Cfg, Engine, assemble, apply_wrap, build_image
from cycle_v14 import CycleAdapter
import protocols

def crc_ref(data, width, poly, init, refin, refout, xorout):
    """Independent reference: MSB-first shift register with explicit bit reversal (a different
    algorithm from the engine's reflected LFSR)."""
    reg = init; mask = (1 << width) - 1
    for byte in data:
        bits = format(byte, '08b')
        if refin: bits = bits[::-1]
        for ch in bits:
            fb = ((reg >> (width - 1)) & 1) ^ int(ch)
            reg = (reg << 1) & mask
            if fb: reg ^= poly
    if refout: reg = int(format(reg, f'0{width}b')[::-1], 2)
    return reg ^ xorout

def crc16_usb(data): return crc_ref(data, 16, 0x8005, 0xFFFF, True, True, 0xFFFF)
def crc5_usb(data):  return crc_ref(data, 5, 0x05, 0x1F, True, True, 0x1F)

def run_crc_program(poly, init, data):
    cfg, words, labels, claim = protocols.crc_engine()
    a = CycleAdapter(words, cfg)
    a.engine.tx.extend([poly, init, len(data) - 1] + list(data))
    for _ in range(50 + 10 * len(data)):
        a.cycle(0)
        if a.engine.rx: return a.engine.rx[0]
    raise AssertionError('crc program did not finish')

class CrcUnit(unittest.TestCase):
    def test_reference_check_values(self):
        self.assertEqual(crc16_usb(b'123456789'), 0xB4C8)
        self.assertEqual(crc_ref(b'123456789', 16, 0x8005, 0xFFFF, True, True, 0), 0x4B37)
        self.assertEqual(crc5_usb(b'123456789'), 0x19)

    def test_crc16_usb_check_value_on_engine(self):
        self.assertEqual(run_crc_program(0xA001, 0xFFFF, b'123456789'), 0xB4C8)

    def test_crc16_matches_reference_random(self):
        rng = random.Random(1234)
        for _ in range(25):
            data = bytes(rng.randrange(256) for _ in range(rng.randrange(1, 13)))
            self.assertEqual(run_crc_program(0xA001, 0xFFFF, data), crc16_usb(data), data.hex())

    def test_crc5_usb_check_value_on_engine(self):
        # program returns the 16-bit complement of the register; low 5 bits are the USB CRC-5 result
        self.assertEqual(run_crc_program(0x14, 0x1F, b'123456789') & 0x1F, 0x19)

    def test_crc5_matches_reference_random(self):
        rng = random.Random(99)
        for _ in range(25):
            data = bytes(rng.randrange(256) for _ in range(rng.randrange(1, 6)))
            self.assertEqual(run_crc_program(0x14, 0x1F, data) & 0x1F, crc5_usb(data), data.hex())

    def test_mov_crc_and_crcpoly_access(self):
        cfg = Cfg()
        words, labels, _ = assemble("pull block\nmov crc, osr\nmov x, crc\nmov y, ~crc\n"
                                    "pull block\nmov crcpoly, osr\nspin: jmp spin", cfg)
        e = Engine(words, cfg); e.tx.extend([0x1234, 0xA001])
        for _ in range(12): e.step(0)
        self.assertEqual((e.x, e.y, e.crc, e.crc_poly), (0x1234, 0xEDCB, 0x1234, 0xA001))

    def test_crc_step_encoding(self):
        cfg = Cfg()
        w16 = assemble('crc step x, 16', cfg)[0][0]; w1 = assemble('crc step null, 1', cfg)[0][0]
        self.assertEqual(w16 >> 13, 7); self.assertEqual(w16 & 31, 0)      # 16 encoded as 0, like in/out
        self.assertEqual(w1 & 31, 1); self.assertEqual((w1 & 255) >> 5, 3)
        for bad in ('crc step x, 0', 'crc step x, 17', 'crc step q, 8', 'crc x, 8'):
            with self.assertRaises((AssertionError, ValueError, KeyError)): assemble(bad, cfg)

    def test_crc_step_null_source_feeds_zero_bits(self):
        cfg = Cfg()
        words, _, _ = assemble("crc step null, 8\nspin: jmp spin", cfg)
        e = Engine(words, cfg); e.crc = 0x00FF; e.crc_poly = 0xA001
        for _ in range(3): e.step(0)
        ref = 0x00FF
        for _ in range(8): ref = (ref >> 1) ^ (0xA001 if ref & 1 else 0)
        self.assertEqual(e.crc, ref)

class Assembler(unittest.TestCase):
    def test_wrap_directives_and_defaults(self):
        cfg = Cfg()
        _, l, _ = assemble("nop\n.wrap_target\nnop\nnop\n.wrap\nnop", cfg)
        self.assertEqual((l['.wrap_target'], l['.wrap'], l['.end'], l['.org']), (1, 2, 3, 0))
        apply_wrap(cfg, l); self.assertEqual((cfg.wrap_bottom, cfg.wrap_top), (1, 2))
        c2 = Cfg(); _, l2, _ = assemble("nop\nnop", c2); apply_wrap(c2, l2)
        self.assertEqual((c2.wrap_bottom, c2.wrap_top), (0, 1))

    def test_org_makes_labels_absolute(self):
        cfg = Cfg(mem_words=64)
        words, l, _ = assemble(".org 40\nstart: nop\nloop: jmp loop", cfg)
        self.assertEqual((l['start'], l['loop'], l['.org'], l['.end']), (40, 41, 40, 41))
        self.assertEqual(words[1] & 31, 41 & 31)

    def test_org_rules(self):
        cfg = Cfg(mem_words=64)
        for bad in ("nop\n.org 8\nnop", "a: nop\n.org 8", ".org 8\n.org 9\nnop", ".org 70\nnop", ".bogus"):
            with self.assertRaises(ValueError, msg=bad): assemble(bad, cfg)

    def test_program_size_limits(self):
        with self.assertRaises(ValueError): assemble("nop\n" * 33, Cfg())
        self.assertEqual(len(assemble("nop\n" * 33, Cfg(mem_words=64))[0]), 33)
        with self.assertRaises(ValueError): assemble(".org 40\n" + "nop\n" * 25, Cfg(mem_words=64))

    def test_cross_bank_jmp_rejected_but_local_ok(self):
        cfg = Cfg(mem_words=64)
        with self.assertRaises(ValueError): assemble("jmp far\n.org 0\nfar: nop", cfg)  # .org must be first
        with self.assertRaises(ValueError):
            a = assemble("jmp 40", cfg)       # from address 0 to address 40: other bank
        self.assertTrue(assemble(".org 32\njmp 40", cfg))

    def test_build_image_overlap_detected(self):
        cfg = Cfg(mem_words=64)
        a = assemble("nop\nnop", cfg); b = assemble(".org 1\nnop", cfg)
        with self.assertRaises(ValueError): build_image(64, (a[0], a[1]), (b[0], b[1]))

    def test_final_asm_matches_legacy_instruction_streams(self):
        for legacy, ctor in (('spi_read.asm', protocols.spi_master), ('i2c_read.asm', protocols.i2c_master)):
            cfg, words, labels, claim = ctor()
            with open(legacy) as fh: legacy_words = assemble(fh.read(), cfg)[0]
            self.assertEqual(words, legacy_words, legacy)

class Banking(unittest.TestCase):
    def test_jmp_is_bank_local(self):
        cfg = Cfg(mem_words=64)
        w, l, _ = assemble(".org 32\nset x, 3\nloop: jmp x--, loop\nspin: jmp spin", cfg)
        e = Engine(build_image(64, (w, l)), cfg); e.pc = 32
        seen = set()
        for _ in range(30): e.step(0); seen.add(e.pc)
        self.assertTrue(all(32 <= p < 64 for p in seen), seen)

    def test_far_jump_with_mov_pc(self):
        cfg = Cfg(mem_words=64)
        w0, l0, _ = assemble("pull block\nmov x, osr\nmov pc, x", cfg)
        w1, l1, _ = assemble(".org 32\nnop\nset y, 7\nspin: jmp spin", cfg)
        e = Engine(build_image(64, (w0, l0), (w1, l1)), cfg); e.tx.append(33)
        for _ in range(12): e.step(0)
        self.assertEqual((e.y, e.pc), (7, 34))

    def test_oversize_image_and_bad_mem_words(self):
        with self.assertRaises(ValueError): Engine([0] * 33, Cfg())
        with self.assertRaises(ValueError): Engine([0], Cfg(mem_words=48))

    def test_out_reset_and_dirs_reset_survive_adapter_reset(self):
        cfg = Cfg(out_reset=0x0105, dirs_reset=0x0300, wrap_top=0)
        a = CycleAdapter([0x80A0], cfg)
        self.assertEqual((a.engine.out_lat, a.engine.dirs), (0x0105, 0x0300))
        a.engine.out_lat = 0; a.engine.dirs = 0; a.reset()
        self.assertEqual((a.engine.out_lat, a.engine.dirs), (0x0105, 0x0300))

    def test_wrap_top_in_second_bank(self):
        cfg, words, labels, claim = protocols.spi_master(org=32, mem_words=64)
        self.assertEqual((cfg.wrap_bottom, cfg.wrap_top), (32, 38))

if __name__ == '__main__': unittest.main()
