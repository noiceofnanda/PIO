#!/usr/bin/env bash
set -euo pipefail
cd /home/noice/pio-asic/fetch-onehot
project=/mnt/d/Nanda/NC/asic/pio-plus
dest=$project/artifacts/wire500-cap370
stem=tt_um_pio_plus_v15
export PDK_ROOT=/home/noice/pio-asic/pdk
export PDK=ihp-sg13cmos5l
venv=/home/noice/pio-asic/precheck-venv/bin
exec > "$dest/signoff.log" 2>&1
for ((attempt=0; attempt<60; attempt++)); do
    if [[ -s "$dest/$stem.gds" && -s "$dest/$stem.lef" ]]; then break; fi
    sleep 30
done
test -s "$dest/$stem.gds"
test -s "$dest/$stem.lef"
mkdir -p cap370-precheck runs/wire500-cap370-lvs
cp "$dest/$stem."{gds,lef,v} cap370-precheck/
snapshot=$PWD/cap370-precheck/$stem
state=(runs/wire500-cap370-gds/*-magic-writelef/state_out.json)
test -s "${state[0]}"

# Run independently so the full DRC deck cannot delay interface and LVS results.
"$venv/python" "$project/scripts/check_layout_interfaces.py" "$snapshot" \
    "$dest/interface_checks.json" > "$dest/interface-checks.log" 2>&1 &
interfaces=$!
(
    cd tt/precheck
    export PATH="$venv:/home/noice/pio-asic/precheck-bin:$PATH"
    export PDK_ROOT="$PDK_ROOT/ciel/ihp-sg13/versions/89d42ee6d2fd9b50b86a1aada6fee6673c3e6008"
    timeout --signal=TERM 21600 "$venv/python" precheck.py --gds "$snapshot.gds" --tech "$PDK"
) > "$dest/full-precheck.log" 2>&1 &
precheck=$!
timeout --signal=TERM 7200 /home/noice/pio-asic/venv/bin/python -m librelane \
    --docker-no-tty --dockerized --pdk-root "$PDK_ROOT" --pdk "$PDK" \
    --run-tag wire500-cap370-lvs --force-run-dir runs/wire500-cap370-lvs \
    --from Magic.SpiceExtraction --to Checker.LVS --with-initial-state "${state[0]}" \
    --hide-progress-bar src/config_nor4_2.json > "$dest/lvs.log" 2>&1 &
lvs=$!
status=0
for pid in "$interfaces" "$lvs" "$precheck"; do
    wait "$pid" || status=1
done
exit "$status"
