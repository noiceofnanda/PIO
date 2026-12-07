#!/usr/bin/env bash
set -euo pipefail
project=/mnt/d/Nanda/NC/asic/pio-plus
cd /home/noice/pio-asic/fetch-onehot
out=$PWD/runs/wire500-balanced
mkdir -p "$out" runs/wire500-balanced-route
exec > "$out/pipeline.log" 2>&1
# Reuse the original ECO, with less added hold delay and a setup reserve.
sed 's/-hold_margin 0.12 -setup_margin 0.0/-hold_margin 0.035 -setup_margin 0.6/' \
  "$project/scripts/repair_wire500_targeted.tcl" > "$out/repair.tcl"
sed "s@runs/wire500-targeted@runs/wire500-balanced@" \
  "$project/scripts/run_wire500_targeted.py" > "$out/run.py"
timeout --signal=TERM 3600 docker run --rm --name pio-wire500-balanced \
  -v /home/noice/pio-asic:/home/noice/pio-asic -w "$out" \
  ghcr.io/librelane/librelane:3.1.0.dev4 python "$out/run.py" > "$out/repair.log" 2>&1
export PDK_ROOT=/home/noice/pio-asic/pdk
timeout --signal=TERM 10800 /home/noice/pio-asic/venv/bin/python -m librelane \
  --docker-no-tty --dockerized --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
  --run-tag wire500-balanced-route --force-run-dir runs/wire500-balanced-route \
  --from Odb.DiodesOnPorts --to OpenROAD.STAPostPNR \
  --with-initial-state "$out/eco/state_out.json" \
  --hide-progress-bar src/config_nor4_2.json > "$out/route.log" 2>&1
