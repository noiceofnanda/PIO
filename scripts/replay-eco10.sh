#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
export BUILD=${BUILD:-$(mktemp -d)}
mkdir -p "$BUILD" eco10/logs eco10/waves
(cd eco10 && sha256sum -c SHA256SUMS)
PYTHONPATH=rtl python3 -c 'import run_rtl,sys,pathlib; run_rtl.write_fixtures(pathlib.Path(sys.argv[1]))' "$BUILD"
cp rtl/tb_tt.v "$BUILD/test.v"
# Only unconnected filler instances, which have no Verilog ports.
sed -E '/^ sg13cmos5l_fill_[1248] FILLER_[0-9_]+ \(\);$/d' eco10/tt_um_pio_plus_v15.v > "$BUILD/logic.v"
bash scripts/compile-eco.sh
bash scripts/run-compiled.sh
