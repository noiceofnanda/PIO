import unittest
from pioplus_v07 import Cfg, assemble
from cycle_v07 import CycleAdapter

class V05Tests(unittest.TestCase):
    def mk(self, source, **kw):
        cfg = Cfg(wrap_top=0, **kw)
        return CycleAdapter(assemble(source,cfg)[0],cfg, fifo_depth=2)
    def test_right_shift_autopull_second_word(self):
        a=self.mk('out pins, 1',out_shift_right=True,autopull=True,pull_threshold=8)
        a.engine.tx.extend([0x00ff,0x00ff]); bits=[]
        for _ in range(16):
            a.cycle(0); bits.append(a.engine.out_lat&1)
        self.assertEqual(bits,[1]*16)
        self.assertEqual(a.engine.osr_shifted,8)
    def test_osre_uses_threshold(self):
        # Use a two-word program to observe branch outcome.
        cfg=Cfg(wrap_top=1,pull_threshold=8)
        b=CycleAdapter(assemble('jmp !osre, 0\nset x, 1',cfg)[0],cfg)
        b.engine.osr_shifted=8; b.cycle(0)
        self.assertEqual(b.engine.pc,1)
        b.engine.osr_shifted=7; b.engine.pc=0; b.cycle(0)
        self.assertEqual(b.engine.pc,0)
    def test_triggering_in_stalls_atomically(self):
        a=self.mk('in pins, 1',autopush=True,push_threshold=1)
        a.engine.rx.extend([0x1111,0x2222]); a.ff1=a.ff2=1
        a.cycle(1)
        self.assertEqual(a.engine.isr_cnt,0)
        self.assertEqual(a.engine.isr,0)
        self.assertEqual(a.engine.pc,0)
        a.engine.rx.popleft(); a.ff1=a.ff2=1
        a.cycle(1)
        self.assertEqual(list(a.engine.rx),[0x2222,1])
    def test_idle_pull_released_and_active_pull_low(self):
        cfg=Cfg(wrap_top=0)
        words=assemble('pull block',cfg)[0]
        idle=CycleAdapter(words,cfg,stall_timeout_ticks=3,watch_low_mask=1<<8,watchdog_policy="legacy_hold")
        active=CycleAdapter(words,cfg,stall_timeout_ticks=3,watch_low_mask=1<<8,watchdog_policy="legacy_hold")
        active.engine.dirs=1<<8
        for _ in range(5): idle.cycle(0); active.cycle(0)
        self.assertIsNone(idle.fault)
        self.assertEqual(active.fault,'STALL_TIMEOUT')
    def test_non_pull_wait_is_not_exempt(self):
        cfg=Cfg(wrap_top=0)
        a=CycleAdapter(assemble('wait 1 pin 8',cfg)[0],cfg,
                       stall_timeout_ticks=3,watch_low_mask=1<<8,watchdog_policy="legacy_hold")
        for _ in range(4): a.cycle(0)
        self.assertEqual(a.fault,'STALL_TIMEOUT')
    def test_pull_exemption_requires_watch_mask(self):
        cfg=Cfg(wrap_top=0)
        a=CycleAdapter(assemble('pull block',cfg)[0],cfg,stall_timeout_ticks=3,watchdog_policy="legacy_hold")
        for _ in range(4): a.cycle(0)
        self.assertEqual(a.fault,'STALL_TIMEOUT')
    def test_reset_after_fault(self):
        a=self.mk('wait 1 pin 0')
        a.wait_timeout_ticks=2
        for _ in range(3): a.cycle(0)
        self.assertEqual(a.fault,'WAIT_TIMEOUT')
        a.reset(); self.assertTrue(a.enabled); self.assertEqual(a.trace,[])
        a.cycle(0); self.assertEqual(a.engine.ticks,1)
if __name__=='__main__': unittest.main(verbosity=2)
