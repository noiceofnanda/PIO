import unittest
from pioplus_v07 import Cfg, assemble
from cycle_v09 import CycleAdapter
from host_fabric import HostFabric, PadClaim, FAULT_ABORT, FAULT_CONFLICT

class SafeOutputs(unittest.TestCase):
    def build(self):
        cfg=Cfg(sideset_count=2,sideset_base=0,out_base=2,in_base=0)
        with open('spi_read.asm') as fp: words,_,_=assemble(fp.read(),cfg)
        cfg.wrap_top=len(words)-1
        a=CycleAdapter(words,cfg,clkdiv=3,stall_timeout_ticks=100)
        f=HostFabric([a],[PadClaim(exclusive=7,idle_value=1)],validate_cfg=True)
        return a,f
    def test_reset_cs_high(self):
        a,f=self.build()
        self.assertEqual(f.resolve_pads()[0]&1,1)
        f.reset_engine(0)
        self.assertEqual(f.resolve_pads()[0]&1,1)
    def test_abort_mid_transaction_cs_high(self):
        a,f=self.build(); a.engine.tx.append(0x8f00)
        for _ in range(18): f.cycle(ui_inputs=1)
        self.assertEqual(f.resolve_pads()[0]&1,0)
        a.abort(); f.sync_faults()
        self.assertEqual(f.resolve_pads()[0]&1,1)
        self.assertTrue(f.fault_bits[0]&FAULT_ABORT)
    def test_conflict_cs_high(self):
        a,f=self.build(); a.engine.out_lat=0; a.engine.dirs=1<<8
        f.resolve_pads()
        self.assertTrue(f.fault_bits[0]&FAULT_CONFLICT)
        self.assertEqual(f.resolve_pads()[0]&1,1)
    def test_invalid_safe_value(self):
        a,_=self.build()
        with self.assertRaises(ValueError): HostFabric([a],[PadClaim(exclusive=7,idle_value=8)])

if __name__=='__main__': unittest.main()
