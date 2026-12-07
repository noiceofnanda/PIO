import unittest
from pioplus_v07 import Cfg, assemble
from cycle_v09 import CycleAdapter
from host_fabric import HostFabric, PadClaim

class ResetPadV13(unittest.TestCase):
    def make(self):
        cfg=Cfg(sideset_count=2,sideset_base=0,out_base=2,in_base=0,out_reset=1)
        with open('spi_read.asm') as fp: words,_,_=assemble(fp.read(),cfg)
        cfg.wrap_top=len(words)-1
        a=CycleAdapter(words,cfg,clkdiv=3)
        f=HostFabric([a],[PadClaim(exclusive=7,idle_value=1)])
        return a,f
    def test_adapter_reset_preserves_safe_cs(self):
        a,f=self.make()
        a.engine.out_lat=0
        a.reset()
        self.assertEqual(a.engine.out_lat&1,1)
        for _ in range(4):
            self.assertEqual(f.cycle(ui_inputs=1)[0]&1,1)
    def test_safe_uio_high_after_abort(self):
        a,f=self.make()
        f=HostFabric([a],[PadClaim(exclusive=7|(1<<8),idle_value=1,uio_safe_oe=1<<8,uio_safe_value=1<<8)])
        a.abort()
        uo,uio,oe=f.resolve_pads()
        self.assertEqual(uo&1,1)
        self.assertEqual(uio&1,1)
        self.assertEqual(oe&1,1)
    def test_safe_uio_low_after_abort(self):
        a,f=self.make()
        f=HostFabric([a],[PadClaim(exclusive=7|(1<<8),idle_value=1,uio_safe_oe=1<<8)])
        a.abort()
        _,uio,oe=f.resolve_pads()
        self.assertEqual(uio&1,0)
        self.assertEqual(oe&1,1)
    def test_shared_open_drain_cannot_force_safe_drive(self):
        a,_=self.make()
        with self.assertRaises(ValueError):
            HostFabric([a],[PadClaim(exclusive=7,open_drain=1<<8,uio_safe_oe=1<<8)])
    def test_safe_value_requires_enable(self):
        a,_=self.make()
        with self.assertRaises(ValueError):
            HostFabric([a],[PadClaim(exclusive=7,idle_value=1,uio_safe_value=1<<8)])

if __name__=='__main__': unittest.main()
