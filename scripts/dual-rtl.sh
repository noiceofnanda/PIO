#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
PYTHONPATH=rtl python3 -c 'import run_rtl,sys,pathlib;run_rtl.write_fixtures(pathlib.Path(sys.argv[1]))' "$work"
iverilog -g2012 -s tb_tt -Ptb_tt.DUAL=1 -o "$work/sim" src/*.v rtl/tb_tt.v
cd "$work"
vvp sim +stress | tee "$root/eco10/logs/stress-rtl.log"
vvp sim +waveform="$root/eco10/waves/rtl.vcd" | tee "$root/eco10/logs/dual-rtl.log"
vvp sim +protocols | tee "$root/eco10/logs/protocols-rtl.log"
