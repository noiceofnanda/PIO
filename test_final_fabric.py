"""Final fabric tests: claim-derived reset levels, program-aware validation, uio push-pull across reset."""
import os, unittest
from pioplus_v14 import Cfg, assemble, apply_wrap
from cycle_v14 import CycleAdapter
from host_fabric import HostFabric, PadClaim
import protocols

def spi_on_uio(**cfg_kw):
    """SPI on uio[2:0] (logical 8..10): CS=uio0 (idles high), SCK=uio1, MOSI=uio2."""
    cfg = Cfg(sideset_count=2, sideset_base=8, out_base=10, in_base=0, **cfg_kw)
    with open(os.path.join(protocols.ASM_DIR, 'spi_read.asm')) as fh:
        words, labels, _ = assemble(fh.read(), cfg)
    apply_wrap(cfg, labels)
    return cfg, words

class ResetLevels(unittest.TestCase):
    def test_claim_is_propagated_into_cfg(self):
        cfg, words, labels, claim = protocols.spi_master()
        self.assertEqual(cfg.out_reset & 7, 0)
        a = CycleAdapter(words, cfg); HostFabric([a], [claim])
        self.assertEqual(cfg.out_reset & 7, 1)

    def test_direct_adapter_reset_keeps_cs_high(self):
        cfg, words, labels, claim = protocols.spi_master()
        a = CycleAdapter(words, cfg, clkdiv=3); f = HostFabric([a], [claim])
        a.engine.tx.append(0x8F00)
        for _ in range(60): f.cycle(ui_inputs=0)
        a.reset()                                   # bypasses HostFabric.reset_engine on purpose
        self.assertEqual([f.cycle(ui_inputs=0)[0] & 1 for _ in range(6)], [1] * 6)

    def test_user_out_reset_on_claimed_pins_is_overridden_others_kept(self):
        cfg, words, labels, claim = protocols.spi_master()
        cfg.out_reset = 0b110 | (1 << 12)           # wrong CS level on a claimed pin + an unclaimed bit
        HostFabric([CycleAdapter(words, cfg)], [claim])
        self.assertEqual(cfg.out_reset & 7, 1); self.assertEqual(cfg.out_reset & (1 << 12), 1 << 12)

    def test_shared_cfg_is_rejected(self):
        cfg = Cfg(wrap_top=0)
        a = CycleAdapter([0x80A0], cfg); b = CycleAdapter([0x80A0], cfg)
        with self.assertRaises(ValueError): HostFabric([a, b], [PadClaim(), PadClaim()])

    def test_open_drain_pins_reset_released(self):
        cfg, words, labels, claim = protocols.i2c_master()
        cfg.dirs_reset = 0x0300                      # a bad value: OD pins must start released
        a = CycleAdapter(words, cfg); HostFabric([a], [claim])
        self.assertEqual(a.engine.dirs & 0x300, 0)

class UioPushPull(unittest.TestCase):
    def test_oe_reset_default_and_validation(self):
        c = PadClaim(exclusive=0x700, uio_safe_oe=0x100, uio_safe_value=0x100)
        self.assertEqual(c.uio_oe_reset, 0x100)
        cfg, words = spi_on_uio()
        with self.assertRaises(ValueError):          # oe_reset outside exclusive uio pins
            HostFabric([CycleAdapter(words, cfg)], [PadClaim(exclusive=0x700, uio_oe_reset=0x0001)])

    def test_output_enables_and_cs_survive_every_restart_path(self):
        cfg, words = spi_on_uio()
        a = CycleAdapter(words, cfg, clkdiv=3)
        f = HostFabric([a], [PadClaim(exclusive=0x700, uio_safe_oe=0x100, uio_safe_value=0x100,
                                      uio_oe_reset=0x700)], validate_cfg=True)
        a.engine.tx.append(0x8F00)
        seen = set()
        for _ in range(80):
            uo, uio, oe = f.cycle(ui_inputs=0); seen.add(oe & 7)
        self.assertEqual(seen, {7})                  # program never sets pindirs; reset value drives
        a.abort(); uo, uio, oe = f.cycle(ui_inputs=0)
        self.assertEqual((oe & 7, uio & 1), (1, 1))  # safe state: CS actively high, SCK/MOSI released
        for restart in (lambda: f.reset_engine(0), a.reset):
            restart()
            for _ in range(20):
                uo, uio, oe = f.cycle(ui_inputs=0)
                self.assertEqual((oe & 7, uio & 1), (7, 1))   # no Hi-Z gap, CS never low

class ProgramAwareValidation(unittest.TestCase):
    def test_unused_default_set_range_is_not_flagged(self):
        cfg, words = spi_on_uio()                    # Cfg default set range (pin 0) is unused by the program
        HostFabric([CycleAdapter(words, cfg)], [PadClaim(exclusive=0x700)], validate_cfg=True)
        cfg, words = spi_on_uio()
        with self.assertRaises(ValueError): HostFabric([CycleAdapter(words, cfg)], [PadClaim(exclusive=0x700)],
                                                       validate_cfg='declared')

    def test_used_but_unclaimed_range_is_flagged(self):
        cfg, words, labels, claim = protocols.spi_master()
        with self.assertRaises(ValueError):          # MOSI (uo[2]) not claimed
            HostFabric([CycleAdapter(words, cfg)], [PadClaim(exclusive=0b011, idle_value=1)], validate_cfg=True)

    def test_i2c_missing_scl_is_flagged(self):
        cfg, words, labels, claim = protocols.i2c_master()
        with self.assertRaises(ValueError):
            HostFabric([CycleAdapter(words, cfg)], [PadClaim(open_drain=0x100)], validate_cfg=True)

    def test_switch_program_validates_before_committing(self):
        image, d = protocols.combined_64()
        (ci, ki), (cs, ks) = d['i2c'], d['spi']
        a = CycleAdapter(image, ci); f = HostFabric([a], [ki], validate_cfg=True)
        with self.assertRaises(ValueError):          # SPI program with the I2C claim: pins unclaimed
            f.switch_program(0, cs, claim=ki)
        self.assertIs(a.engine.cfg, ci); self.assertEqual(f.claims[0], ki)   # nothing changed
        f.switch_program(0, cs, claim=ks)
        self.assertIs(a.engine.cfg, cs); self.assertEqual(a.idle_pc, 32)

if __name__ == '__main__': unittest.main()
