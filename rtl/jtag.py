"""Generate lane 0 management writes using the existing assembler."""
from run_rtl import ROOT, Cfg, PadClaim, apply_wrap, assemble, configuration_writes, load

cfg = Cfg(sideset_count=2, out_base=2, in_shift_right=True, out_shift_right=True)
image, labels, _ = assemble((ROOT / "model/asm/jtag_dr.asm").read_text(), cfg)
host = load(image, apply_wrap(cfg, labels), PadClaim(exclusive=7), divider=8)
writes = configuration_writes(image, host)
print(len(writes))
for addr, data in writes:
    print(f"{addr:x} {data:x}")
