"""Limit the PDK to ECO10 masters and lower unsupported UDPs for binary simulation."""
import re,pathlib
root=pathlib.Path('eco10')
used=set(re.findall(r'^\s*(sg13cmos5l_\w+)\s+', (root/'tt_um_pio_plus_v15.v').read_text(),re.M))
s=(root/'cells/sg13cmos5l_stdcell.v').read_text()
for name,body in re.findall(r'^module (\w+)\b(.*?endmodule)',s,re.S|re.M):
 if name not in used:continue
 used.remove(name)
 if name=='sg13cmos5l_dfrbpq_1':
  print('module sg13cmos5l_dfrbpq_1(output reg Q,input CLK,D,RESET_B); always @(posedge CLK or negedge RESET_B) if(!RESET_B) Q<=0; else Q<=D; endmodule')
 else:
  print('module '+name+body.replace('ihp_mux2 (raw_X, A0, A1, S);','assign raw_X=S?A1:A0;').replace('ihp_mux4 (raw_X, A0, A1, A2, A3, S0, S1);','assign raw_X=S1?(S0?A3:A2):(S0?A1:A0);'))
assert not used,used
