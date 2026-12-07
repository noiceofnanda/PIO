import unittest
from pioplus_v07 import Cfg, assemble
from cycle_v08 import CycleAdapter

SCL = 1 << 8

class HybridWatchdogTests(unittest.TestCase):
    def mk(self, program='pull block', **kw):
        cfg = Cfg(wrap_top=0)
        words = assemble(program, cfg)[0]
        return CycleAdapter(words, cfg, watch_low_mask=SCL,
                            stall_timeout_ticks=3, wait_timeout_ticks=3, **kw)

    def test_requires_nonzero_guard_mask(self):
        with self.assertRaises(ValueError):
            CycleAdapter([0], Cfg(), watchdog_policy='hybrid')

    def test_idle_pull_exempt(self):
        a = self.mk()
        for _ in range(8): a.cycle(0)
        self.assertIsNone(a.fault)
        self.assertEqual(a.stall_age, 0)

    def test_host_forgets_active_scl_low_detected(self):
        a = self.mk()
        a.engine.dirs = SCL
        a.engine.out_lat = 0
        for _ in range(3): a.cycle(0)
        self.assertEqual(a.fault, 'STALL_TIMEOUT')
        self.assertFalse(a.enabled)

    def test_host_forgets_active_scl_released_not_detected(self):
        a = self.mk()
        for _ in range(8): a.cycle(0)
        self.assertIsNone(a.fault)  # Documented detection limit

    def test_active_pull_even_when_released(self):
        a = self.mk()
        a.set_transaction_active(True)
        for _ in range(3): a.cycle(0)
        self.assertEqual(a.fault, 'STALL_TIMEOUT')

    def test_idle_uart_wait_exempt(self):
        a = self.mk('wait 0 pin 0')
        for _ in range(8): a.cycle(1)
        self.assertIsNone(a.fault)
        self.assertEqual(a.wait_age, 0)

    def test_active_wait_times_out(self):
        a = self.mk('wait 1 pin 0')
        a.set_transaction_active(True)
        for _ in range(3): a.cycle(0)
        self.assertEqual(a.fault, 'WAIT_TIMEOUT')

    def test_idle_autopull_out_exempt(self):
        cfg = Cfg(wrap_top=0, autopull=True)
        a = CycleAdapter(assemble('out pins, 1', cfg)[0], cfg,
                         watch_low_mask=SCL, stall_timeout_ticks=3)
        for _ in range(8): a.cycle(0)
        self.assertIsNone(a.fault)
        self.assertEqual(a.stall_age, 0)

    def test_active_autopull_out_faults(self):
        cfg = Cfg(wrap_top=0, autopull=True)
        a = CycleAdapter(assemble('out pins, 1', cfg)[0], cfg,
                         watch_low_mask=SCL, stall_timeout_ticks=3)
        a.set_transaction_active(True)
        for _ in range(3): a.cycle(0)
        self.assertEqual(a.fault, 'STALL_TIMEOUT')

    def test_reset_after_hybrid_fault(self):
        a = self.mk()
        a.engine.dirs = SCL
        for _ in range(3): a.cycle(0)
        self.assertEqual(a.fault, 'STALL_TIMEOUT')
        a.reset()
        self.assertTrue(a.enabled)
        self.assertIsNone(a.fault)
        self.assertEqual(a.trace, [])

    def test_legacy_transaction_mode_available(self):
        a = self.mk(watchdog_policy='transaction')
        for _ in range(8): a.cycle(0)
        self.assertIsNone(a.fault)

if __name__ == '__main__': unittest.main()
