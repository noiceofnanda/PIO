#!/usr/bin/env bash
set -euo pipefail
cd /home/noice/pio-asic/fetch-onehot
mkdir -p nor4-precheck
cp runs/nor4-gds/03-klayout-streamout/tt_um_pio_plus_v15.gds nor4-precheck/
cp runs/nor4-gds/05-magic-writelef/tt_um_pio_plus_v15.lef nor4-precheck/
cp runs/nor4-drive/52-openroad-fillinsertion/tt_um_pio_plus_v15.nl.v nor4-precheck/tt_um_pio_plus_v15.v
cd tt/precheck
export PATH="/home/noice/pio-asic/precheck-bin:$PATH"
export PDK=ihp-sg13cmos5l
export PDK_ROOT=/home/noice/pio-asic/pdk/ciel/ihp-sg13/versions/89d42ee6d2fd9b50b86a1aada6fee6673c3e6008
exec timeout --signal=TERM 7200 /home/noice/pio-asic/precheck-venv/bin/python \
    precheck.py \
    --gds /home/noice/pio-asic/fetch-onehot/nor4-precheck/tt_um_pio_plus_v15.gds \
    --tech ihp-sg13cmos5l > /home/noice/pio-asic/fetch-onehot/nor4-precheck.log 2>&1
