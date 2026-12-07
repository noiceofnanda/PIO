#!/usr/bin/env bash
set -euo pipefail
cd /home/noice/pio-asic/fetch-onehot
mkdir -p runs/wire500-targeted-route
export PDK_ROOT=/home/noice/pio-asic/pdk
exec timeout --signal=TERM 10800 /home/noice/pio-asic/venv/bin/python -m librelane \
  --docker-no-tty --dockerized --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
  --run-tag wire500-targeted-route --force-run-dir runs/wire500-targeted-route \
  --from Odb.DiodesOnPorts --to OpenROAD.STAPostPNR \
  --with-initial-state runs/wire500-targeted/eco/state_out.json \
  --hide-progress-bar src/config_nor4_2.json > wire500-targeted-route.log 2>&1
