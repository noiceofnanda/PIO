# Physical build scripts

These scripts record the sequence used to produce and verify the local IHP
layout. They use the pinned WSL environment and saved LibreLane checkpoints.
The `wire500` and `cap370` names identify physical repair runs in the
[signoff record](../docs/physical.md).

To package the released layout, use the manual
[Package verified local GDS workflow](../.github/workflows/local-gds.yaml).
It reads the existing GDS, LEF and netlist and verifies their checksums. It
does not require the local checkpoint directory. The separate source-build
workflow uses Tiny Tapeout's standard RTL flow.
