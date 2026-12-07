import unittest
from pioplus_v07 import Cfg,assemble
from cycle_v09 import CycleAdapter
from host_fabric import *

def idle(): return CycleAdapter([0x80a0],Cfg(wrap_top=0),stall_timeout_ticks=5)

class FabricV11(unittest.TestCase):
    def test_uo_driven_without_dirs(self):
        a=idle(); f=HostFabric([a],[PadClaim(exclusive=7)])
        a.engine.out_lat=5
        self.assertEqual(f.resolve_pads(),(5,0,0))
    def test_ui_not_aliased_to_uo(self):
        a=idle(); f=HostFabric([a],[PadClaim(exclusive=7)])
        a.engine.out_lat=0; a.engine.dirs=7
        f.cycle(ui_inputs=1)
        self.assertEqual(a.ff1&1,1)
    def test_uio_loopback_and_pullup(self):
        a=idle(); f=HostFabric([a],[PadClaim(open_drain=1<<8)])
        a.engine.dirs=1<<8; a.engine.out_lat=0
        f.cycle(uio_inputs=255)
        self.assertEqual((a.ff1>>8)&1,0)
        a.engine.dirs=0
        f.cycle(uio_inputs=255)
        self.assertEqual((a.ff1>>8)&1,1)
    def test_two_open_drain_engines(self):
        a,b=idle(),idle(); f=HostFabric([a,b],[PadClaim(open_drain=1<<8)]*2)
        a.engine.dirs=1<<8
        self.assertEqual(f.resolve_pads(),(0,0,1))
        a.engine.dirs=0
        self.assertEqual(f.resolve_pads(),(0,0,0))
        b.engine.dirs=1<<8
        self.assertEqual(f.resolve_pads(),(0,0,1))
        self.assertEqual(f.fault_bits,[0,0])
    def test_reject_od_on_uo(self):
        with self.assertRaises(ValueError): HostFabric([idle()],[PadClaim(open_drain=1)])
    def test_validate_cfg(self):
        cfg=Cfg(sideset_count=2,sideset_base=0,out_base=2,out_count=1,set_base=0,set_count=1,wrap_top=0)
        a=CycleAdapter([0x80a0],cfg)
        with self.assertRaises(ValueError): HostFabric([a],[PadClaim(exclusive=3)],validate_cfg='declared')
        HostFabric([a],[PadClaim(exclusive=7)],validate_cfg=True)
    def test_fault_w1c_reset_resume(self):
        a=idle(); f=HostFabric([a],[PadClaim(open_drain=1<<8)])
        a.engine.dirs=a.engine.out_lat=1<<8
        f.resolve_pads(); self.assertEqual(f.fault_bits[0],FAULT_CONFLICT)
        f.clear_fault_w1c(0,FAULT_CONFLICT)
        self.assertFalse(a.enabled)
        f.reset_engine(0)
        self.assertTrue(a.enabled)
        self.assertEqual(f.fault_bits[0],0)
        f.cycle(); self.assertEqual(f.fault_bits[0],0)
    def test_real_spi_constant_high_miso(self):
        cfg=Cfg(sideset_count=2,sideset_base=0,out_base=2,in_base=0)
        with open('spi_read.asm') as fp: words,_,_=assemble(fp.read(),cfg)
        cfg.wrap_top=len(words)-1
        a=CycleAdapter(words,cfg,clkdiv=3,stall_timeout_ticks=500)
        f=HostFabric([a],[PadClaim(exclusive=7)],validate_cfg=True)
        a.engine.out_lat=1
        a.engine.tx.append(0x8f00)
        got=[]; observed=set()
        for _ in range(2500):
            uo,_,_=f.cycle(ui_inputs=1)
            observed.add(uo&3)
            while a.engine.rx: got.append(a.engine.rx.popleft())
            if got: break
        self.assertEqual(got,[0xffff])
        self.assertEqual(f.fault_bits,[0])
        self.assertIn(2,observed)

if __name__=='__main__': unittest.main()
