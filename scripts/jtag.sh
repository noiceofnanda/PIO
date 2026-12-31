#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
python3 -B rtl/jtag.py > "$work/jtag.txt"
case "${1:-rtl}" in
  rtl) args=(-Ptb_tt.DUAL=1 src/*.v);;
  gates)
    (cd eco10 && sha256sum -c SHA256SUMS)
    args=(-DGL_TEST -DSIM -DFUNCTIONAL eco10/tt_um_pio_plus_v15.v eco10/cells/*udp.v eco10/cells/*stdcell.v);;
  *) echo 'Usage: bash scripts/jtag.sh [rtl|gates]' >&2; exit 2;;
esac
iverilog -g2012 -s tb_tt -o "$work/sim" "${args[@]}" rtl/tb_tt.v
cd "$work"
vvp sim +jtag +rx_depth=8 +progress
