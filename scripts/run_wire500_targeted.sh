#!/usr/bin/env bash
set -euo pipefail
root=/home/noice/pio-asic/fetch-onehot
out=$root/runs/wire500-targeted
mkdir -p "$out"
cp /mnt/d/Nanda/NC/asic/pio-plus/scripts/repair_wire500_targeted.tcl "$out/repair.tcl"
cp /mnt/d/Nanda/NC/asic/pio-plus/scripts/run_wire500_targeted.py "$out/run.py"
timeout --signal=TERM 3600 docker run --rm --name pio-wire500-targeted \
  -v /home/noice/pio-asic:/home/noice/pio-asic -w "$out" \
  ghcr.io/librelane/librelane:3.1.0.dev4 \
  python "$out/run.py" > "$out/repair.log" 2>&1
