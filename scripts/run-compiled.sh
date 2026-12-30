#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
cd "$BUILD"
obj/Vtb_tt +dual +waveform="$root/eco10/waves/concurrent.vcd" | tee "$root/eco10/logs/concurrent.log"
obj/Vtb_tt +stress | tee "$root/eco10/logs/stress.log"
obj/Vtb_tt +rx_depth=8 | tee "$root/eco10/logs/replay.log"
cd "$root"
python3 scripts/plot_overlap.py eco10/waves/concurrent.vcd eco10/waves/concurrent.svg
