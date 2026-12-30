#!/bin/bash
set -eu
mkdir -p "$BUILD"
python3 scripts/eco_cells.py >"$BUILD/cells.v"
verilator -CFLAGS "-std=c++20" --binary --timing --trace --trace-depth 1 -j 4 --Mdir "$BUILD/obj" -Wno-fatal -Wno-WIDTHEXPAND -Wno-WIDTHTRUNC -Wno-TIMESCALEMOD -Wno-PINMISSING -DGL_TEST -DSIM -DFUNCTIONAL --top-module tb_tt "$BUILD/logic.v" "$BUILD/cells.v" "$BUILD/test.v"
