#!/bin/bash
set -uo pipefail
cd "$(dirname "$0")"
export PDK_ROOT="$PWD/pdk" PDK=ihp-sg13cmos5l
export PYTHONPATH="$PWD/precheck-python${PYTHONPATH:+:$PYTHONPATH}"
export PATH="$PWD/signoff/bin:$PWD/pinned:$PWD/bin:$PWD/precheck-python/bin:$HOME/.local/bin:$PATH"
d="$PWD/final"
deck="$PDK_ROOT/$PDK/libs.tech/klayout/tech"
base="$d/tt_um_pio_plus_v15"
(cd signoff/tt/precheck && python precheck.py --gds "$base.gds" --tech ihp-sg13cmos5l) >"$PWD/signoff/complete.log" 2>&1
echo $? >"$PWD/signoff/complete.exit"
cp -a signoff/tt/precheck/reports "$PWD/signoff/complete-reports"
