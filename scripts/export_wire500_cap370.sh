#!/usr/bin/env bash
set -euo pipefail
cd /home/noice/pio-asic/fetch-onehot
dest=/mnt/d/Nanda/NC/asic/pio-plus/artifacts/wire500-cap370
export PDK_ROOT=/home/noice/pio-asic/pdk
mkdir -p runs/wire500-cap370-gds
if [[ ${1:-} == gates ]]; then
    models=$PDK_ROOT/ciel/ihp-sg13/versions/89d42ee6d2fd9b50b86a1aada6fee6673c3e6008/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog
    exec python3 rtl/run_rtl.py --netlist "$dest/tt_um_pio_plus_v15.v" \
        "$models/sg13cmos5l_stdcell.v" "$models/sg13cmos5l_udp.v" > "$dest/gate-regression.log" 2>&1
fi
timeout --signal=TERM 3600 /home/noice/pio-asic/venv/bin/python -m librelane \
    --docker-no-tty --dockerized --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
    --run-tag wire500-cap370-gds --force-run-dir runs/wire500-cap370-gds \
    --from OpenROAD.IRDropReport --to Magic.WriteLEF \
    --with-initial-state runs/wire500-cap370-route/15-openroad-stapostpnr/state_out.json \
    --hide-progress-bar src/config_nor4_2.json > "$dest/layout-export.log" 2>&1
cp runs/wire500-cap370-gds/*-klayout-streamout/tt_um_pio_plus_v15.gds "$dest/"
cp runs/wire500-cap370-gds/*-magic-writelef/tt_um_pio_plus_v15.lef "$dest/"
