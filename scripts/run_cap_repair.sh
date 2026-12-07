#!/usr/bin/env bash
set -euo pipefail
cd /home/noice/pio-asic/fetch-onehot
mkdir -p runs/nor4-cap40
export PDK_ROOT=/home/noice/pio-asic/pdk
exec timeout --signal=TERM 10800 /home/noice/pio-asic/venv/bin/python -m librelane \
  --docker-no-tty --dockerized --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
  --run-tag nor4-cap40 --force-run-dir runs/nor4-cap40 \
  --from OpenROAD.RepairDesignPostGRT --to OpenROAD.STAPostPNR \
  --with-initial-state runs/nor4-drive/39-openroad-globalrouting/state_out.json \
  -c RUN_POST_GRT_DESIGN_REPAIR=true -c GRT_DESIGN_REPAIR_MAX_CAP_PCT=40 \
  --hide-progress-bar src/config_nor4_2.json > nor4-cap40.log 2>&1
