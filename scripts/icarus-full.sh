#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
out=$root/eco10/icarus
mkdir -p "$out"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
(cd eco10 && sha256sum -c SHA256SUMS) > "$out/inputs.log"
iverilog -V >"$out/version.log" 2>&1
PYTHONPATH=rtl python3 -c 'import run_rtl,sys,pathlib;run_rtl.write_fixtures(pathlib.Path(sys.argv[1]))' "$work"
python3 -B rtl/jtag.py > "$work/jtag.txt"
iverilog -g2012 -DGL_TEST -DSIM -DFUNCTIONAL -s tb_tt -o "$work/gates" eco10/tt_um_pio_plus_v15.v eco10/cells/*udp.v eco10/cells/*stdcell.v rtl/tb_tt.v
cd "$work"
run_case(){
  local name=$1 arg=+$1
  case "$name" in spi|spi_div1|uart_tx|i2c*|usb_*) arg="+fixture=$name.txt";; esac
  echo "$(date -Is) start $name"
  vvp gates +rx_depth=8 +progress "$arg" >"$out/$name.log" 2>&1 || return 1
  grep '^PASS' "$out/$name.log" || return 1
  grep -q 'finish called' "$out/$name.log" || return 1
  echo "$(date -Is) done $name"
}
export out
export -f run_case
cases=(ps2_only i2c i2c_nack usb_stuffed_token usb_data0 rx_only i2c_write i2c_write_nack stress crc_only spi spi_div1 uart_tx management_only dual jtag)
if (( $# )); then cases=("$@"); fi
printf '%s\n' "${cases[@]}" | xargs -P "${JOBS:-2}" -n1 bash -c 'run_case "$1"' _
