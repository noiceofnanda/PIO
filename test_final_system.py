"""End-to-end regression: real programs through CycleAdapter + HostFabric with slave models.
The SPI delay table is a CHARACTERIZATION of this model (testbench pipeline included), not a spec."""
import os, unittest
from cycle_v14 import CycleAdapter
from host_fabric import HostFabric, FAULT_WAIT, FAULT_STALL
import models, protocols, make_golden

class I2CSystem(unittest.TestCase):
    def test_read_matrix(self):
        for clkdiv in (1, 3):
            for stretch in (0, 25):
                r = models.run_i2c_read(clkdiv=clkdiv, stretch=stretch)
                self.assertEqual((r['rx'], r['fault_bits']), ([0xC3], 0), (clkdiv, stretch))

    def test_watchdog_threshold_floor_and_stretch(self):
        # clkdiv=1: a healthy read stalls up to ~4 ticks (synchronizer + rise), so 3 is below the floor
        r = models.run_i2c_read(clkdiv=1, adapter_kw=dict(stall_timeout_ticks=3, wait_timeout_ticks=3))
        self.assertTrue(r['fault_bits'] & FAULT_WAIT); self.assertEqual(r['rx'], [])
        r = models.run_i2c_read(clkdiv=1, adapter_kw=dict(stall_timeout_ticks=64, wait_timeout_ticks=64))
        self.assertEqual((r['rx'], r['fault_bits']), ([0xC3], 0))
        # a 25-cycle stretch is a legitimate WAIT stall of ~20 ticks: caught by 12, tolerated by 64
        r = models.run_i2c_read(clkdiv=1, stretch=25, adapter_kw=dict(wait_timeout_ticks=12, stall_timeout_ticks=64))
        self.assertTrue(r['fault_bits'] & FAULT_WAIT)
        r = models.run_i2c_read(clkdiv=1, stretch=25, adapter_kw=dict(wait_timeout_ticks=64, stall_timeout_ticks=64))
        self.assertEqual((r['rx'], r['fault_bits']), ([0xC3], 0))

    def test_hung_transaction_detected_without_mask_or_host_flag(self):
        r = models.run_i2c_read(clkdiv=1, txwords=(0xA000,), cycles=20000,
                                adapter_kw=dict(stall_timeout_ticks=200, wait_timeout_ticks=200))
        self.assertTrue(r['fault_bits'] & FAULT_STALL)
        cfg, words, labels, claim = protocols.i2c_master()
        self.assertEqual(r['adapter'].engine.pc, labels['next'])        # stuck waiting for the register byte
        uo, uio, oe = r['fabric'].cycle(uio_inputs=0xFF)
        self.assertEqual(oe & 3, 0)                                      # SDA and SCL released after the fault

class SPISystem(unittest.TestCase):
    def test_read_values_and_cs_high_at_reset(self):
        for clkdiv in (2, 3, 4):
            rx, cs0, a, f = models.run_spi_read(clkdiv=clkdiv, delay=0)
            self.assertEqual(rx & 0xFF, 0xA7, clkdiv); self.assertFalse(cs0)

    def test_miso_delay_margin_characterization(self):
        def max_pass(clkdiv):
            ok = [d for d in range(16) if (models.run_spi_read(clkdiv=clkdiv, delay=d)[0] or 0) & 0xFF == 0xA7]
            return max(ok) if ok else None
        self.assertEqual({c: max_pass(c) for c in (1, 2, 3, 4)}, {1: None, 2: 2, 3: 5, 4: 8})

    def test_full_rx_fifo_faults_and_releases_cs(self):
        cfg, words, labels, claim = protocols.spi_master()
        a = CycleAdapter(words, cfg, clkdiv=3, fifo_depth=1, stall_timeout_ticks=30)
        f = HostFabric([a], [claim], validate_cfg=True)
        a.engine.tx.extend([0x8F00, 0x9000])
        for _ in range(1500):
            f.cycle(ui_inputs=0)
            if a.fault: break
        self.assertEqual(a.fault, 'STALL_TIMEOUT')
        self.assertEqual(f.cycle(ui_inputs=0)[0] & 0b11, 0b01)          # CS high, SCK low after the fault

class CombinedImage(unittest.TestCase):
    def test_i2c_then_spi_from_one_64_word_image(self):
        image, d = protocols.combined_64()
        (ci, ki), (cs, ks) = d['i2c'], d['spi']
        self.assertEqual(sum(1 for w in image if w), 36)                 # 29 (I2C) + 7 (SPI)
        a = CycleAdapter(image, ci, clkdiv=3); f = HostFabric([a], [ki], validate_cfg=True)
        r = models.run_i2c_read(adapter=a, fabric=f, stop_on_rx=True)
        self.assertEqual((r['rx'], r['fault_bits']), ([0xC3], 0))
        f.switch_program(0, cs, claim=ks)
        self.assertEqual(a.idle_pc, 32)
        rx, cs0, _, _ = models.run_spi_read(adapter=a, fabric=f)
        self.assertEqual(rx & 0xFF, 0xA7); self.assertFalse(cs0)

class Golden(unittest.TestCase):
    def test_traces_match_golden_files(self):
        for name, rows in make_golden.scenarios().items():
            with open(os.path.join(make_golden.GOLDEN, name + '.csv')) as fh:
                lines = fh.read().split('\n')
            self.assertEqual(lines[0], 'cycle,pc,out_lat,dirs,sync_in')
            self.assertEqual([l for l in lines[1:] if l], rows, name)

if __name__ == '__main__': unittest.main()
