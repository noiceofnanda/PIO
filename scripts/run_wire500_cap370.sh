#!/usr/bin/env bash
set -euo pipefail
project=/mnt/d/Nanda/NC/asic/pio-plus
cd /home/noice/pio-asic/fetch-onehot
out=$PWD/runs/wire500-cap370
mkdir -p "$out" runs/wire500-cap370-route
exec > "$out/pipeline.log" 2>&1

# Keep the balanced checkpoint's hold buffers and change only the flagged driver.
sed -e 's/fanout389/fanout370/g' \
    -e '/^# Typical-corner/,/^repair_timing /d' \
    "$project/scripts/repair_wire500_targeted.tcl" > "$out/repair.tcl"
sed -e 's@runs/nor4-wire500/01-openroad-repairdesignpostgrt@runs/wire500-balanced/eco@' \
    -e 's@runs/wire500-targeted@runs/wire500-cap370@' \
    "$project/scripts/run_wire500_targeted.py" > "$out/run.py"

timeout --signal=TERM 3600 docker run --rm --name pio-wire500-cap370 \
    -v /home/noice/pio-asic:/home/noice/pio-asic -w "$out" \
    ghcr.io/librelane/librelane:3.1.0.dev4 python "$out/run.py" > "$out/repair.log" 2>&1

export PDK_ROOT=/home/noice/pio-asic/pdk
timeout --signal=TERM 10800 /home/noice/pio-asic/venv/bin/python -m librelane \
    --docker-no-tty --dockerized --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
    --run-tag wire500-cap370-route --force-run-dir runs/wire500-cap370-route \
    --from Odb.DiodesOnPorts --to OpenROAD.STAPostPNR \
    --with-initial-state "$out/eco/state_out.json" \
    --hide-progress-bar src/config_nor4_2.json > "$out/route.log" 2>&1

dest=$project/artifacts/wire500-cap370
mkdir -p "$dest"
cp runs/wire500-cap370-route/*-openroad-stapostpnr/{summary.rpt,state_out.json} "$dest/"
cp runs/wire500-cap370-route/*-openroad-fillinsertion/tt_um_pio_plus_v15.nl.v "$dest/tt_um_pio_plus_v15.v"
cp "$out/repair.log" "$out/route.log" "$dest/"
