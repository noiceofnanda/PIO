import unittest
from pioplus_v07 import Cfg, assemble
from cycle_v07 import CycleAdapter

class TransactionWatchdogTests(unittest.TestCase):
    def mk(self, **kw):
        c=Cfg(wrap_top=0)
        return CycleAdapter(assemble("pull block",c)[0],c,stall_timeout_ticks=3,**kw)

    def test_idle_pull_no_fault_without_pin_mask(self):
        a=self.mk()
        for _ in range(8): a.cycle(0)
        self.assertIsNone(a.fault)
        self.assertFalse(a.status["transaction_active"])

    def test_active_pull_faults_with_released_lines(self):
        a=self.mk(watch_low_mask=0)
        a.set_transaction_active(True)
        for _ in range(4): a.cycle(0)
        self.assertEqual(a.fault,"STALL_TIMEOUT")
        self.assertFalse(a.enabled)
        self.assertFalse(a.transaction_active)

    def test_active_pull_faults_for_push_pull_spi(self):
        a=self.mk(watch_low_mask=1)
        a.engine.out_lat=1
        a.engine.dirs=0
        a.set_transaction_active(True)
        for _ in range(4): a.cycle(0)
        self.assertEqual(a.fault,"STALL_TIMEOUT")

    def test_idle_to_active_restarts_stall_age(self):
        a=self.mk()
        for _ in range(6): a.cycle(0)
        self.assertEqual(a.stall_age,0)
        a.set_transaction_active(True)
        for _ in range(2): a.cycle(0)
        self.assertIsNone(a.fault)
        a.cycle(0)
        self.assertEqual(a.fault,"STALL_TIMEOUT")

    def test_reset_clears_transaction_and_restores_execution(self):
        a=self.mk();a.set_transaction_active(True)
        for _ in range(3): a.cycle(0)
        self.assertEqual(a.fault,"STALL_TIMEOUT")
        a.reset()
        self.assertTrue(a.enabled)
        self.assertFalse(a.transaction_active)
        self.assertIsNone(a.fault)
        a.cycle(0)
        self.assertEqual(a.engine.ticks,1)

    def test_strict_idle_times_out(self):
        a=self.mk(watchdog_policy="strict")
        for _ in range(3): a.cycle(0)
        self.assertEqual(a.fault,"STALL_TIMEOUT")

    def test_invalid_policy_rejected(self):
        with self.assertRaises(ValueError): self.mk(watchdog_policy="unsafe")

    def test_cannot_activate_after_abort(self):
        a=self.mk();a.abort()
        with self.assertRaises(RuntimeError): a.set_transaction_active(True)

if __name__=="__main__": unittest.main()
