#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/checkpoint_env.sh"
mkdir -p runs/wire500-cap370-gds
if [[ ${1:-} == gates ]]; then
    models=$pdk_version_root/$PDK/libs.ref/sg13cmos5l_stdcell/verilog
    exec python3 "$project/rtl/run_rtl.py" --netlist "$dest/tt_um_pio_plus_v15.v" \
        "$models/sg13cmos5l_stdcell.v" "$models/sg13cmos5l_udp.v" > "$dest/gate-regression.log" 2>&1
fi
test -s "$config"
timeout --signal=TERM 3600 "$librelane_python" -m librelane \
    --docker-no-tty --dockerized --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
    --run-tag wire500-cap370-gds --force-run-dir runs/wire500-cap370-gds \
    --from OpenROAD.IRDropReport --to Magic.WriteLEF \
    --with-initial-state runs/wire500-cap370-route/15-openroad-stapostpnr/state_out.json \
    --hide-progress-bar "$config" > "$dest/layout-export.log" 2>&1
cp runs/wire500-cap370-gds/*-klayout-streamout/tt_um_pio_plus_v15.gds "$dest/"
cp runs/wire500-cap370-gds/*-magic-writelef/tt_um_pio_plus_v15.lef "$dest/"
