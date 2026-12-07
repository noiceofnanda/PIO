import unittest
from pioplus_v07 import Cfg, assemble
from cycle_v07 import CycleAdapter

class ShiftAndFifoTests(unittest.TestCase):
    def make(self, source, **kw):
        cfg=Cfg(wrap_top=0, **kw)
        return CycleAdapter(assemble(source,cfg)[0],cfg)
    def test_out_right_lsb_first(self):
        a=self.make('out pins, 1',out_shift_right=True)
        a.engine.osr=0xA5; a.engine.osr_shifted=0
        bits=[]
        for _ in range(8):
            a.cycle(0); bits.append(a.engine.out_lat & 1)
        self.assertEqual(bits,[1,0,1,0,0,1,0,1])
    def test_in_right_alignment(self):
        a=self.make('in pins, 1',in_shift_right=True)
        for b in [1,0,1,0,0,1,0,1]:
            # Bypass synchronizer setup by preloading both flops for each sample
            a.ff1=a.ff2=b; a.cycle(b)
        self.assertEqual(a.engine.isr,0xA500)
    def test_autopull_blocks_and_resumes(self):
        a=self.make('out pins, 1',autopull=True,pull_threshold=8)
        a.cycle(0)
        self.assertEqual(a.engine.stalled,1)
        a.engine.tx.append(0x8000)
        a.cycle(0)
        self.assertEqual(a.engine.out_lat&1,1)
        self.assertEqual(a.engine.osr_shifted,1)
    def test_autopush_threshold(self):
        a=self.make('in pins, 1',autopush=True,push_threshold=8)
        for b in [1,0,1,0,0,1,0,1]:
            a.ff1=a.ff2=b; a.cycle(b)
        self.assertEqual(list(a.engine.rx),[0xA5])
        self.assertEqual(a.engine.isr_cnt,0)
    def test_v04_adapter_reset(self):
        a=self.make('wait 1 pin 0')
        a.abort(); a.reset()
        self.assertTrue(a.enabled)
        self.assertEqual(a.trace,[])
if __name__=='__main__': unittest.main(verbosity=2)
