#!/usr/bin/env python3
"""Reviewer-supplied pin invariant proof. RTL, 32 words, CRC off, SPI abstracted."""
from pathlib import Path
import os, subprocess, tempfile
SRC=Path('src')
STUB="""module pio_mgmt_spi(input wire clk, reset, cs_n, sclk, mosi,
 output wire miso, begin_read, output wire [6:0] read_addr,
 input wire [15:0] read_data, input wire read_valid,
 output wire finish, write_frame, valid_frame,
 output wire [6:0] frame_addr, output wire [15:0] write_data,
 input wire [34:0] f);
 assign {miso,begin_read,read_addr,finish,write_frame,valid_frame,frame_addr,write_data}=f;
endmodule
"""
TOP_OK="""
 wire ok0, ok1;
 assign ok = ok0 && ok1
   && (excl0 & (excl1|od1))==0 && (excl1 & od0)==0
   && (out0 & out1)==0 && (val0 & val1)==0
   && (oe0 & oe1 & ~(od0[15:8] & od1[15:8]))==0
   && (uio_out & (od0[15:8]|od1[15:8]))==0
   && (out0 & ~excl0[6:0])==0 && (out1 & ~excl1[6:0])==0
   && (oe0 & ~(excl0[15:8]|od0[15:8]))==0
   && (oe1 & ~(excl1[15:8]|od1[15:8]))==0;
endmodule
"""
LANE_OK="""
 assign lane_ok = (exclusive & {drain,8'd0})==0 && !exclusive[7]
   && (idle & ~exclusive[7:0])==0 && (safe_oe & ~exclusive[15:8])==0
   && (safe_value & ~safe_oe)==0 && (reset_oe & ~exclusive[15:8])==0;
endmodule
"""
def sub(text,old,new):
    if text.count(old)!=1: raise ValueError('Harness out of date: '+old)
    return text.replace(old,new)

def design(mutate):
    top,lane=(SRC/'pio_plus_top.v').read_text().split('module pio_lane #(')
    top=sub(top,'input wire ena, clk, rst_n\n','input wire ena, clk, rst_n,\n output wire ok,\n input wire [34:0] host\n')
    top=sub(top,'pio_mgmt_spi spi (','pio_mgmt_spi spi (.f(host),')
    for peer,me in [('1','0'),('0','1')]:
        old=f'.peer_exclusive(excl{peer}), .peer_drain(od{peer})'
        top=sub(top,old,old+f', .lane_ok(ok{me})')
    top=top.rstrip().removesuffix('endmodule')+TOP_OK
    lane=sub(lane,'output wire [15:0] open_drain\n','output wire [15:0] open_drain,\n output wire lane_ok\n')
    lane=lane.rstrip().removesuffix('endmodule')+LANE_OK
    if mutate: lane=sub(lane,'(sh_drain & peer_exclusive) == 0 &&','')
    return top+'module pio_lane #('+lane

def prove(mutate,start):
    with tempfile.TemporaryDirectory() as d:
        d=Path(d)
        (d/'stub.v').write_text(STUB)
        (d/'top.v').write_text(design(mutate))
        files=['pio_engine.v','pio_pc_next.v','pio_fifo.v']
        for f in files: (d/f).write_bytes((SRC/f).read_bytes())
        script=('read_verilog stub.v top.v '+' '.join(files)+'; '
                'chparam -set DUAL 1 -set ADDR_WIDTH 5 -set ENABLE_CRC 0 tt_um_pio_plus_v15; '
                'prep -top tt_um_pio_plus_v15 -flatten; memory_map; opt; '
                f'sat -seq 2 -set-at 1 {start} -prove-skip 1 -prove ok 1')
        out=subprocess.run([os.getenv('YOSYS','yosys'),'-p',script],cwd=d,
                           stdout=subprocess.PIPE,text=True,check=True).stdout
    if 'no model found: SUCCESS' in out:return True
    if 'model found: FAIL' not in out:raise RuntimeError(out[-2000:])
    return False

if __name__=='__main__':
    results={'base: reset establishes invariants':prove(False,'rst_n 0'),
             'step: invariants survive one cycle':prove(False,'ok 1'),
             'control: missing peer check detected':not prove(True,'ok 1')}
    for name,passed in results.items(): print('PASS' if passed else 'FAIL',name)
    raise SystemExit(0 if all(results.values()) else 1)
