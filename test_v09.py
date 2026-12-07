import unittest
from pathlib import Path
from pioplus_v07 import Cfg, assemble
from cycle_v09 import CycleAdapter

class IdlePcWatchdog(unittest.TestCase):
    def make(self, asm='pull block\nset x, 1\npull block', idle_pc=None, **kw):
        cfg=Cfg(wrap_bottom=0, wrap_top=2)
        words=assemble(asm,cfg)[0]
        return CycleAdapter(words,cfg,stall_timeout_ticks=3,wait_timeout_ticks=3,idle_pc=idle_pc,**kw)

    def test_default_needs_no_mask(self):
        a=self.make()
        for _ in range(10): a.cycle(0)
        self.assertIsNone(a.fault)

    def test_non_idle_pull_faults_even_with_released_pins(self):
        a=self.make()
        a.engine.tx.append(123)
        for _ in range(12): a.cycle(0)
        self.assertEqual(a.fault,'STALL_TIMEOUT')

    def test_idle_host_active_faults(self):
        a=self.make()
        a.set_transaction_active(True)
        for _ in range(3): a.cycle(0)
        self.assertEqual(a.fault,'STALL_TIMEOUT')

    def test_idle_low_guard_faults(self):
        a=self.make(watch_low_mask=1<<9)
        a.engine.dirs=1<<9
        for _ in range(3): a.cycle(0)
        self.assertEqual(a.fault,'STALL_TIMEOUT')

    def test_idle_uart_wait_is_exempt(self):
        a=self.make('wait 0 pin 0',idle_pc=0)
        for _ in range(10): a.cycle(1)
        self.assertIsNone(a.fault)

    def test_wait_timeout_priority(self):
        a=self.make('jmp 1\nwait 1 pin 0',idle_pc=0)
        for _ in range(8): a.cycle(0)
        self.assertEqual(a.fault,'WAIT_TIMEOUT')

    def test_bad_idle_pc_rejected(self):
        with self.assertRaises(ValueError): self.make(idle_pc=3)

    def test_real_i2c_stall_at_next_without_host_flag(self):
        cfg=Cfg(sideset_count=1,side_pindir=True,sideset_base=9,
                in_base=8,out_base=8,out_count=1,set_base=8,set_count=1,jmp_pin=8)
        words,labels,_=assemble(Path('i2c_read.asm').read_text(),cfg)
        cfg.wrap_top=labels['next']-1
        a=CycleAdapter(words,cfg,clkdiv=1,stall_timeout_ticks=3,watch_low_mask=1<<9)
        a.engine.pc=labels['next']
        for _ in range(3): a.cycle(0)
        self.assertEqual(a.fault,'STALL_TIMEOUT')

if __name__=='__main__': unittest.main()
