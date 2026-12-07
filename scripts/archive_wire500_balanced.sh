#!/usr/bin/env bash
set -euo pipefail
cd /home/noice/pio-asic/fetch-onehot
dest=/mnt/d/Nanda/NC/asic/pio-plus/artifacts/wire500-balanced
mkdir -p "$dest"
shopt -s nullglob
for ((attempt=0; attempt<180; attempt++)); do
    for sta in runs/wire500-balanced-route/*-openroad-stapostpnr; do
        if [[ -s "$sta/state_out.json" && -s "$sta/summary.rpt" ]]; then
            cp "$sta/summary.rpt" "$sta/state_out.json" "$dest/"
            for fill in runs/wire500-balanced-route/*-openroad-fillinsertion; do
                cp "$fill/tt_um_pio_plus_v15.nl.v" "$dest/tt_um_pio_plus_v15.v"
            done
            cp runs/wire500-balanced/route.log "$dest/route.log"
            exit 0
        fi
    done
    sleep 60
done
exit 1
