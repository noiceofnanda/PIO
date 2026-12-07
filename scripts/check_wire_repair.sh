#!/usr/bin/env bash
set -euo pipefail
cd /home/noice/pio-asic/fetch-onehot
mkdir -p runs/nor4-wire500
export PDK_ROOT=/home/noice/pio-asic/pdk
exec timeout --signal=TERM 3600 /home/noice/pio-asic/venv/bin/python -m librelane \
  --docker-no-tty --dockerized --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
  --run-tag nor4-wire500 --force-run-dir runs/nor4-wire500 \
  --only OpenROAD.RepairDesignPostGRT \
  --with-initial-state runs/nor4-drive/39-openroad-globalrouting/state_out.json \
  -c RUN_POST_GRT_DESIGN_REPAIR=true -c GRT_DESIGN_REPAIR_MAX_CAP_PCT=40 \
  -c GRT_DESIGN_REPAIR_MAX_WIRE_LENGTH=500 \
  --hide-progress-bar src/config_nor4_2.json > nor4-wire500.log 2>&1
