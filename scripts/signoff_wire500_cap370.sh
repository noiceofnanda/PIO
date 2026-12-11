#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/checkpoint_env.sh"
stem=tt_um_pio_plus_v15
precheck_python=${PIO_PRECHECK_PYTHON:-python3}
precheck_python=$(command -v -- "$precheck_python")
export PATH="$(dirname -- "$precheck_python"):$PATH"
export PIO_TT_ROOT=${PIO_TT_ROOT:-$PIO_BUILD_ROOT/tt}
if [[ -n ${PIO_PRECHECK_BIN:-} ]]; then export PATH="$PIO_PRECHECK_BIN:$PATH"; fi
test -s "$config"
test -s "$PIO_TT_ROOT/precheck/precheck.py"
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
PDK_ROOT="$pdk_version_root" "$precheck_python" \
    "$project/scripts/check_layout_interfaces.py" "$snapshot" \
    "$dest/interface_checks.json" > "$dest/interface-checks.log" 2>&1 &
interfaces=$!
(
    cd -- "$PIO_TT_ROOT/precheck"
    export PDK_ROOT="$pdk_version_root"
    timeout --signal=TERM 21600 "$precheck_python" precheck.py --gds "$snapshot.gds" --tech "$PDK"
) > "$dest/full-precheck.log" 2>&1 &
precheck=$!
timeout --signal=TERM 7200 "$librelane_python" -m librelane \
    --docker-no-tty --dockerized --pdk-root "$PDK_ROOT" --pdk "$PDK" \
    --run-tag wire500-cap370-lvs --force-run-dir runs/wire500-cap370-lvs \
    --from Magic.SpiceExtraction --to Checker.LVS --with-initial-state "${state[0]}" \
    --hide-progress-bar "$config" > "$dest/lvs.log" 2>&1 &
lvs=$!
status=0
for pid in "$interfaces" "$lvs" "$precheck"; do
    wait "$pid" || status=1
done
exit "$status"
