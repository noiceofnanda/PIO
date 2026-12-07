#!/usr/bin/env bash
set -euo pipefail
cd /home/noice/pio-asic/fetch-onehot
python3 - <<'PY'
import json
from pathlib import Path

source = Path('src/config_merged.json')
config = json.loads(source.read_text())
config['PL_RESIZER_HOLD_SLACK_MARGIN'] = 0.01
config['GRT_RESIZER_HOLD_SLACK_MARGIN'] = 0.005
config['EXTRA_EXCLUDED_CELLS'] = ['sg13cmos5l_nor4_1']
Path('src/config_nor4_2.json').write_text(json.dumps(config, indent=2) + '\n')
PY
mkdir -p runs/nor4-drive
export PDK_ROOT=/home/noice/pio-asic/pdk
exec timeout --signal=TERM 10800 /home/noice/pio-asic/venv/bin/python -m librelane \
    --docker-no-tty --dockerized \
    --pdk-root /home/noice/pio-asic/pdk --pdk ihp-sg13cmos5l \
    --run-tag nor4-drive --force-run-dir runs/nor4-drive \
    --to OpenROAD.STAPostPNR --hide-progress-bar \
    src/config_nor4_2.json > nor4-drive.log 2>&1
