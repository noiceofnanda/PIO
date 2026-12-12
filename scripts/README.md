# Physical build scripts

## Regenerate the demo waveforms

With Icarus Verilog and Python's Matplotlib installed, run these commands
from the repository root. The capture uses the 64-word, CRC-enabled RTL
configuration and records testbench pin activity at a 60 MHz system clock.

```sh
python rtl/run_rtl.py --waveform /tmp/pio-protocols.vcd
python scripts/plot_protocol_waveforms.py /tmp/pio-protocols.vcd site/waveforms
```

## Eight-word RX capacitance repair

In the pinned LibreLane 3.1.0.dev4 environment, use the original eight-word
RX run's `resolved.json` and detailed-routing `state_out.json`. Mount the
paths referenced by both files in the container and set `PDK_ROOT`.

```sh
python scripts/run_rx_capacitance_repair.py /path/to/resolved.json \
  /path/to/detailed-routing/state_out.json /path/to/repair-output
```

Resume the original configuration from `OpenROAD.DetailedRouting` with
`repair-output/eco/state_out.json` as the initial state. Run through
`OpenROAD.STAPostPNR` before exporting and checking the repaired layout.

## Archived two-word RX layout

These scripts record the sequence used to produce and verify the local IHP
layout. They use the pinned WSL environment and saved LibreLane checkpoints.
The `wire500` and `cap370` names identify physical repair runs in the
[signoff record](../docs/physical.md).

## Replay the final repair from a saved checkpoint

Run these commands in Bash on Linux or WSL with Docker, GNU `timeout`,
LibreLane 3.1.0.dev4, and IHP SG13CMOS5L installed. Set these paths for your
machine:

```sh
export PIO_BUILD_ROOT=/absolute/path/to/librelane-project
export PDK_ROOT=/absolute/path/to/ciel-pdk-root
# Optional overrides shown with their defaults:
export PIO_CONFIG="$PIO_BUILD_ROOT/src/config_nor4_2.json"
export PIO_LIBRELANE_PYTHON=python3
export PIO_OUTPUT_DIR="$PIO_BUILD_ROOT/runs/wire500-cap370-output"

bash scripts/run_wire500_cap370.sh
bash scripts/export_wire500_cap370.sh
bash scripts/signoff_wire500_cap370.sh
```

The build project must contain `runs/wire500-balanced/eco/state_out.json`, its
referenced views, and the merged LibreLane configuration. Saved LibreLane
states can contain absolute paths, so all referenced paths must resolve on
the host and in the container. These entry points replay the final repair
from that state. They do not regenerate the checkpoint from a fresh clone.

For signoff, use `PIO_TT_ROOT` to select the Tiny Tapeout support-tools
checkout (default `$PIO_BUILD_ROOT/tt`), `PIO_PRECHECK_PYTHON` for its Python
environment, and `PIO_PRECHECK_BIN` if KLayout and Magic wrappers need to be
added to `PATH`. The checked-in evidence is protected from these entry points;
new outputs and logs go to `PIO_OUTPUT_DIR`. Earlier experimental scripts are
retained as historical records of the original workspace.

To package the released layout, use the manual
[Package verified local GDS workflow](../.github/workflows/local-gds.yaml).
It reads the existing GDS, LEF and netlist and verifies their checksums. It
does not require the local checkpoint directory. The separate source-build
workflow uses Tiny Tapeout's standard RTL flow. Both physical workflows
require manual dispatch and share a concurrency group, so only one can run
at a time. The regression and project-page workflows also require manual
dispatch.
