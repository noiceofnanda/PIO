import unittest
from pioplus_v07 import Cfg
from cycle_v09 import CycleAdapter
from host_fabric import *

def adapter():
    return CycleAdapter([0x80a0], Cfg(wrap_top=0), stall_timeout_ticks=5)

class HostFabricTests(unittest.TestCase):
    def test_exclusive_overlap_rejected(self):
        with self.assertRaises(ValueError):
            HostFabric([adapter(),adapter()],[PadClaim(exclusive=1<<8),PadClaim(exclusive=1<<8)])

    def test_od_sharing_wired_and(self):
        a,b=adapter(),adapter()
        f=HostFabric([a,b],[PadClaim(open_drain=1<<8),PadClaim(open_drain=1<<8)])
        a.engine.out_lat=b.engine.out_lat=0
        a.engine.dirs=1<<8
        value, _uio, driven=f.resolve_pads()
        self.assertEqual((value,driven),(0,1))
        a.engine.dirs=0
        self.assertEqual(f.resolve_pads(),(0,0,0))

    def test_illegal_od_high_sticky_fault_irq_w1c(self):
        a=adapter(); f=HostFabric([a],[PadClaim(open_drain=1<<8)])
        f.set_irq_enable(0,FAULT_CONFLICT)
        a.engine.dirs=1<<8; a.engine.out_lat=1<<8
        f.resolve_pads()
        self.assertEqual(f.fault_bits[0],FAULT_CONFLICT)
        self.assertTrue(f.irq(0)); self.assertFalse(a.enabled)
        f.reset_engine(0)
        self.assertEqual(f.fault_bits[0],FAULT_CONFLICT)
        f.clear_fault_w1c(0,FAULT_CONFLICT)
        self.assertFalse(f.irq(0))

    def test_unclaimed_drive_fault(self):
        a=adapter(); f=HostFabric([a],[PadClaim(exclusive=1<<9)])
        a.engine.dirs=1<<8
        f.resolve_pads()
        self.assertEqual(f.fault_bits[0],FAULT_CONFLICT)

    def test_external_low_vs_pushpull_high(self):
        a=adapter(); f=HostFabric([a],[PadClaim(exclusive=1<<8)])
        a.engine.dirs=a.engine.out_lat=1<<8
        self.assertEqual(f.resolve_pads(external_low=1<<8),(0,0,1))
        self.assertEqual(f.fault_bits[0],FAULT_CONFLICT)

    def test_watchdog_fault_sticky_and_separate_from_rx(self):
        a=adapter(); f=HostFabric([a],[PadClaim()])
        a.set_transaction_active(True)
        for _ in range(6): f.cycle()
        self.assertEqual(f.fault_bits[0],FAULT_STALL)
        self.assertEqual(list(a.engine.rx),[])
        f.clear_fault_w1c(0,FAULT_STALL)
        self.assertEqual(f.fault_bits[0],0)
        self.assertFalse(a.enabled)

    def test_exclusive_high_and_low(self):
        a=adapter(); f=HostFabric([a],[PadClaim(exclusive=3<<8)])
        a.engine.dirs=3<<8; a.engine.out_lat=2<<8
        self.assertEqual(f.resolve_pads(),(0,2,3))

if __name__=='__main__': unittest.main()
