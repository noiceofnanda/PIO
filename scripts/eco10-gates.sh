#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p eco10/{logs,waves}
n=eco10/tt_um_pio_plus_v15.v
cells=(eco10/cells/*udp.v eco10/cells/*stdcell.v)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
iverilog -g2012 -DGL_TEST -DSIM -DFUNCTIONAL -s tb_tt -Ptb_tt.DUAL=1 -o "$tmp/dual" "$n" "${cells[@]}" rtl/tb_tt.v
vvp "$tmp/dual" +waveform=eco10/waves/icarus.vcd | tee eco10/logs/dual.log
vvp "$tmp/dual" +stress | tee eco10/logs/icarus-stress.log
python3 rtl/run_rtl.py --netlist "$n" --rx-depth 8 "${cells[@]}" | tee eco10/logs/protocols.log
