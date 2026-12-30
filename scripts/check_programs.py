"""Verify the assembly listings against the writes in dual_test()."""
from pathlib import Path
import re,sys
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'model'))
from isa import Cfg,assemble
test=(root/'rtl/tb_tt.v').read_text().split('task dual_test;')[1].split('fork')[0]
for name,count,part in zip(['spi_read','uart_tx'],[2,0],test.split('// UART 8N1')):
    words=assemble((root/'model/asm'/f'{name}.asm').read_text(),Cfg(sideset_count=count))[0]
    actual=[(int(a,16),int(w,16)) for a,w in re.findall(r"write_reg\('h(4[0-9a-f]),'h([0-9a-f]+)\)",part)]
    assert actual==list(enumerate(words,64)),(name,actual,words)
    print(name,' '.join(f'{w:04X}' for w in words))
