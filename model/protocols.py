"""Ready-made protocol configurations for the final package: Cfg + assembled words + pad claim.
Pin map (logical): outputs 0..7 = uo[7:0], 8..15 = uio[7:0]; inputs 0..7 = ui[7:0], 8..15 = uio[7:0].
"""
import os
from isa import Cfg, assemble, apply_wrap, build_image
from host_fabric import PadClaim

ASM_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'asm')

def _src(name, org=0):
    with open(os.path.join(ASM_DIR, name)) as fh: text = fh.read()
    return (f'.org {org}\n' if org else '') + text

def spi_master(org=0, mem_words=32):
    """Mode-0 16-bit register read.  CS=uo[0] (idles high), SCK=uo[1], MOSI=uo[2], MISO=ui[0]."""
    cfg = Cfg(sideset_count=2, sideset_base=0, out_base=2, out_count=1, in_base=0, mem_words=mem_words)
    words, labels, _ = assemble(_src('spi_read.asm', org), cfg); apply_wrap(cfg, labels)
    return cfg, words, labels, PadClaim(exclusive=0b111, idle_value=0b001)

def i2c_master(org=0, mem_words=32, *, write=False):
    """Single-register read or write, open-drain. SDA=uio[0], SCL=uio[1]."""
    cfg = Cfg(sideset_count=1, side_pindir=True, sideset_base=9, out_base=8, out_count=1,
              set_base=8, set_count=1, in_base=8, jmp_pin=8, mem_words=mem_words)
    program = 'i2c_write.asm' if write else 'i2c_read.asm'
    words, labels, _ = assemble(_src(program, org), cfg); apply_wrap(cfg, labels)
    return cfg, words, labels, PadClaim(open_drain=0x300)

def crc_engine(mem_words=32):
    """CRC accelerator demo program (no pins)."""
    cfg = Cfg(out_shift_right=True, mem_words=mem_words)
    words, labels, _ = assemble(_src('crc16.asm'), cfg); apply_wrap(cfg, labels)
    return cfg, words, labels, PadClaim()

def combined_64():
    """I2C (bank 0) and SPI (bank 1) resident together in one 64-word image.
    Returns (image, {'i2c': (cfg, claim), 'spi': (cfg, claim)}); switch with
    HostFabric.switch_program(i, cfg, claim)."""
    ci, wi, li, ki = i2c_master(org=0, mem_words=64)
    cs, ws, ls, ks = spi_master(org=32, mem_words=64)
    image = build_image(64, (wi, li), (ws, ls))
    return image, {'i2c': (ci, ki), 'spi': (cs, ks)}
