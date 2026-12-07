import unittest
from pioplus import Cfg, assemble, Engine
from pioplus_v03 import CycleAdapter

class SemanticsTests(unittest.TestCase):
    def test_uart_words(self):
        cfg=Cfg(sideset_count=1,sideset_opt=True)
        src='pull block side 1 [7]\nset x, 7 side 0 [7]\nout pins, 1\njmp x--, 2 [6]'
        self.assertEqual(assemble(src,cfg)[0],[0x9FA0,0xD727,0x6001,0x0642])

    def test_divider_tick_count(self):
        cfg=Cfg(wrap_top=0)
        a=CycleAdapter([assemble('set x, 3',cfg)[0][0]],cfg,clkdiv=5)
        for _ in range(4): self.assertFalse(a.cycle(0))
        self.assertEqual(a.engine.x,0)
        self.assertTrue(a.cycle(0))
        self.assertEqual(a.engine.x,3)
        self.assertEqual(a.engine.ticks,1)
        a.set_clkdiv(0)
        self.assertEqual(a.clkdiv,1)
        self.assertTrue(a.cycle(0))

    def test_two_ff_sync(self):
        cfg=Cfg(wrap_top=0)
        a=CycleAdapter(assemble('in pins, 1',cfg)[0],cfg,clkdiv=1)
        a.cycle(1)
        self.assertEqual(a.engine.isr & 1,0)
        a.cycle(1)
        self.assertEqual(a.engine.isr & 1,0)
        a.cycle(1)
        self.assertEqual(a.engine.isr & 1,1)

    def test_sideset_applies_on_stall_and_delay_after_completion(self):
        cfg=Cfg(sideset_count=1,sideset_opt=True,wrap_top=0)
        a=CycleAdapter(assemble('pull block side 1 [7]',cfg)[0],cfg)
        a.cycle(0)
        self.assertEqual(a.engine.out_lat & 1,1)
        self.assertEqual(a.engine.delay,0)
        a.engine.tx.append(0x55)
        a.cycle(0)
        self.assertEqual(a.engine.delay,7)
        self.assertEqual(a.engine.osr,0x55)

    def test_wait_timeout_and_hiz(self):
        cfg=Cfg(wrap_top=0)
        a=CycleAdapter(assemble('wait 1 pin 0',cfg)[0],cfg,wait_timeout_ticks=3)
        a.engine.dirs=1
        for _ in range(3): a.cycle(0)
        self.assertEqual(a.fault,'WAIT_TIMEOUT')
        self.assertEqual(a.engine.dirs,0)

    def test_reset_after_wait_timeout_resumes(self):
        cfg=Cfg(wrap_top=0)
        a=CycleAdapter(assemble('wait 1 pin 0',cfg)[0],cfg,wait_timeout_ticks=3)
        for _ in range(3): a.cycle(0)
        self.assertEqual(a.fault,'WAIT_TIMEOUT')
        self.assertFalse(a.enabled)
        self.assertTrue(a.trace)
        a.reset()
        self.assertTrue(a.enabled)
        self.assertIsNone(a.fault)
        self.assertEqual(a.trace,[])
        for _ in range(5): a.cycle(1)
        self.assertEqual(a.engine.ticks,5)
        self.assertEqual(a.engine.stalled,2) # two synchronizer-observation cycles

    def test_reset_after_abort_resumes(self):
        cfg=Cfg(wrap_top=0)
        a=CycleAdapter(assemble('set x, 3',cfg)[0],cfg,clkdiv=5)
        a.cycle(0)
        a.abort()
        self.assertFalse(a.enabled)
        a.reset()
        self.assertTrue(a.enabled)
        self.assertEqual(a.trace,[])
        for _ in range(5): a.cycle(0)
        self.assertEqual(a.engine.x,3)
        self.assertEqual(a.engine.ticks,1)

    def test_blocking_pull_stall_timeout(self):
        cfg=Cfg(wrap_top=0)
        a=CycleAdapter(assemble('pull block',cfg)[0],cfg,stall_timeout_ticks=4)
        a.engine.dirs=3
        for _ in range(4): a.cycle(0)
        self.assertEqual(a.fault,'STALL_TIMEOUT')
        self.assertFalse(a.enabled)
        self.assertEqual(a.engine.dirs,0)
        self.assertEqual(a.status['stall_age'],4)
        a.reset()
        self.assertIsNone(a.status['fault'])
        self.assertTrue(a.status['enabled'])
        a.engine.tx.append(0x1234)
        a.cycle(0)
        self.assertEqual(a.engine.osr,0x1234)

    def test_stall_timeout_does_not_count_delay(self):
        cfg=Cfg(sideset_count=1,sideset_opt=True,wrap_top=0)
        a=CycleAdapter(assemble('pull block side 1 [7]',cfg)[0],cfg,stall_timeout_ticks=3)
        a.engine.tx.append(0x55)
        for _ in range(8): a.cycle(0)
        self.assertIsNone(a.fault)
        self.assertEqual(a.status['stall_age'],0)

    def test_fifo_depth_default(self):
        a=CycleAdapter([],Cfg())
        self.assertEqual(a.engine.depth,2)

if __name__=='__main__': unittest.main(verbosity=2)
