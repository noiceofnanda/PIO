# PIO-plus physical signoff

## Eight-word RX candidate

The final two-buffer ECO starts from the first detailed-route checkpoint.
It replaces `_21087_` and `fanout308` with `sg13cmos5l_buf_2` cells,
moves `fanout308` left by one placement site, and clears the old wiring
on those buffers' four signal nets. A DEF comparison before rerouting found
exactly two changed placement records and four changed routing records.

At 16.666 ns, extracted worst setup and hold slack are +1.697259 ns and
+0.019353 ns. The rerouted candidate has zero capacitance, slew, router DRC,
antenna and disconnected-pin violations. The exported GDS, LEF and netlist
passed all six interface checks. Netgen found a unique match when extracting
both directly from the exported GDS and from the routed DEF. The repaired
netlist passed the full functional gate regression, including the eight-word
UART RX test. All ten local Tiny Tapeout prechecks passed on the exported
files. The official hosted precheck for this revision is pending.

## Archived two-word RX verified results

| Check | Result |
| --- | --- |
| Clock period | 16.666 ns (60 MHz) |
| Worst setup / hold slack | +1.1246 ns / +0.0430 ns |
| Capacitance, slew, router DRC, antenna, disconnected pins | Zero violations |
| LVS | Unique circuit match |
| Tiny Tapeout precheck | All ten local checks and official GitHub precheck passed |
| Gate simulation | Functional regression passed; fast and slow SDF trials were partially annotated |

Verified submission candidate: `artifacts/wire500-cap370/`. It passes all
ten Tiny Tapeout prechecks, LVS, the routed functional regression, and
extracted setup and hold at 16.666 ns with +1.1246 ns and +0.0430 ns worst
slack, respectively. Capacitance, slew, router DRC, antenna and disconnected
pin counts are zero. The manual `Package verified local GDS` workflow checks
the artifact hashes and packages the saved GDS, LEF and gate netlist. The
standard source-build workflow uses `src/config.json` and does not replay
the checkpoint repairs. The GitHub packaging workflow passed both artifact
checksum checks and Tiny Tapeout precheck. Its precheck job took 51 minutes
28 seconds. [Passing workflow run](https://github.com/noise-of-nanda/pio-plus/actions/runs/47795502149).

The fast-corner fanout report contains 150 flags against a limit of eight.
147 are clock-buffer outputs. The other three are buffer outputs `_15413_/X`
(14 loads), `_13443_/X` (9) and `fanout778/X` (9). They are still listed as
fanout violations even though capacitance and slew pass. OpenSTA reported
116 unannotated drivers, all named `clkload*` in the raw list, and zero
partially unannotated drivers. LibreLane's filtering left zero entries.
The raw [fanout report](https://github.com/noiceofnanda/PIO/blob/43742e49aab3e62d85e146d6682f194c0f13c365/artifacts/wire500-cap370/fast-fanout.rpt) and
[annotation filter log](https://github.com/noiceofnanda/PIO/blob/43742e49aab3e62d85e146d6682f194c0f13c365/artifacts/wire500-cap370/fast-annotation.log) are archived.

## Build history

The sections below describe intermediate runs. Status statements there refer to those runs. Only the final `wire500-cap370` artifacts are distributed.

The precheck on the earlier NOR4 GDS ended with SIGHUP and produced no
final result. Its log is `/home/noice/pio-asic/fetch-onehot/nor4-precheck.log`.
The signal alone does not establish the interruption's cause.
The 40% capacitance-margin trial completed with five capacitance violations,
zero slew violations, +0.242 ns setup and +0.0287 ns hold worst slack. Its
repair step inserted zero buffers and resized zero cells, producing the same
timing result as the earlier repair trial. It is not selected.
A repair-only experiment at `runs/nor4-wire500` completed with a 500 micrometre
maximum-wire-length setting. It inserted 539 buffers in 408 nets, adding
3.1% cell area. A subsequent estimated typical-corner timing check measured
+7.543 ns setup and +0.099 ns hold slack. These are pre-route estimates.
The `runs/wire500-route` job was interrupted during detailed routing before
extracted STA. On 5 December it resumed from the saved pre-route checkpoint
under `runs/wire500-resume` and completed extracted STA. Worst setup slack is
+1.219538 ns and worst hold slack is +0.005984 ns, with zero setup/hold TNS
and zero slew violations across the three nominal extraction corners. One
capacitance violation remains: `fanout389/X`, a `sg13cmos5l_buf_1`, drives
0.330801 pF against a 0.300000 pF fast-corner limit. Router DRC, antenna,
and disconnected-pin counts are all zero. Reports and routed netlist are
saved in `artifacts/wire500/`. This variant is not selected: its hold margin
is smaller and electrical signoff remains incomplete.
The worst fast-corner hold path is the feedback path at program-memory bit
`program_words[37][5]` (`_24702_`), through `_24140_` and `_24141_`.
The next physical correction should target the remaining buffer load and
recheck this short feedback path, rather than relax the clock or library
limits. Any cell change requires placement/routing, extraction, and STA again.
The wire500 routed cell netlist passed the functional gate regression for
SPI, I2C, I2C address NACK, CRC-16/USB, and management cancellation, dirty
protection, and fault/reset. The saved log is
`artifacts/wire500/gate-regression.log`. This simulation uses IHP cell models
without routed delay annotation; it is not a substitute for STA.

The selected NOR4 artifact passed the official precheck functions for top
cell, pins, boundary, layers, cell names, and Verilog syntax. Results are in
`artifacts/nor4-drive/interface_checks.json`. The syntax check initially
failed to locate `yowasp-yosys`; adding the installed precheck virtual
environment to PATH fixed the environment issue and the rerun passed.
These six checks do not constitute full foundry DRC or LVS signoff.

The targeted ECO at `runs/wire500-targeted/eco` completed: `fanout389` was
upsized from `sg13cmos5l_buf_1` to `sg13cmos5l_buf_2`, and hold repair at a
0.12 ns estimated margin inserted 70 buffers. Its final estimated slacks
were +0.09 ns hold and +2.80 ns setup. Global routing reported congestion;
these estimates do not establish post-route timing closure. On 7 December,
detailed routing and extraction were launched in `runs/wire500-targeted-route`
from this saved checkpoint. The selected artifact remains unchanged.
The modified pre-route netlist passed the functional gate regression for SPI,
I2C, I2C address NACK, CRC-16/USB, and management cancellation, dirty
protection, and fault/reset. See `artifacts/wire500-targeted/gate-regression.log`.
The targeted route completed extracted STA at 16.666 ns. Worst hold slack
improved from +0.005984 ns to +0.1175 ns, and capacitance and slew violations
are zero across the three measured corners. Router DRC, antenna and
disconnected-pin counts are also zero. Slow-corner setup fell from +1.219538 ns
to -0.4450 ns (10 failing paths, -0.9465 ns TNS), so this candidate remains
unselected. Routed netlist, STA summary and worst setup path are archived in
`artifacts/wire500-targeted/`. Foundry DRC and LVS are still open.

The worst setup path from `fetch_select[18]` traverses three inserted hold
delay cells (`hold5295`, `hold5110`, `hold5218`). A follow-up run retains the
`fanout389` upsize and reduces the repair hold target to 0.035 ns with a
0.6 ns estimated setup reserve. These are repair settings, not changes to
the 16.666 ns clock constraint. `scripts/run_wire500_balanced.sh` runs the
ECO and routes through extracted STA. Its logs are in `runs/wire500-balanced/`
and reports will be written under `runs/wire500-balanced-route/` in WSL.
The repair inserted 15 hold buffers and saved `runs/wire500-balanced/eco`.
Its pre-route worst slacks were +3.22 ns setup and about -0.01 ns hold.
The subsequent routing flow started. Extracted timing remains pending.
Detailed routing reached its first cleanup pass. A gate regression on the
pre-route ECO netlist is running independently. The D: archive contains the
repair log; `scripts/archive_wire500_balanced.sh` copies the extracted STA
summary, state, and routed netlist once the STA checkpoint exists.

The 15-buffer candidate completed routing and extracted STA. Worst setup is
+1.0285 ns and worst hold is +0.0441 ns at 16.666 ns. Slew, router DRC,
antenna and disconnected-pin counts are zero. The remaining capacitance
violation is `fanout370/X`: 0.368496 pF against a 0.300000 pF fast-corner
limit. The pre-route netlist passed the functional gate regression. The
reports, routed netlist and regression log are in `artifacts/wire500-balanced/`.
Full foundry DRC and LVS remain open.

The follow-up repair starts from the balanced checkpoint and changes
`fanout370` from `sg13cmos5l_buf_1` to `sg13cmos5l_buf_2`, carrying forward the
15 hold buffers. `scripts/run_wire500_cap370.sh` saved the modified checkpoint
under `runs/wire500-cap370/eco`. The replacement is present in its netlist.
The downstream route has started, and extracted results will be archived
under `artifacts/wire500-cap370/` when STA finishes.
The reroute completed and met the 16.666 ns clock constraint. Extracted worst
setup slack is +1.1246 ns and worst hold slack is +0.0430 ns. Capacitance,
slew, router DRC, antenna and disconnected-pin violations are all zero.
Layout export and the final routed netlist regression were launched through
`scripts/export_wire500_cap370.sh`. Foundry DRC and LVS remain pending.
The final routed netlist passed the functional SPI, I2C, I2C NACK, CRC-16/USB
and management regression without routed delay annotation. The log is
`artifacts/wire500-cap370/gate-regression.log`. The signoff runner waits for
the GDS and LEF, then launches the Tiny Tapeout interface checks, full precheck,
and LibreLane LVS independently for this candidate.
Export completed. The GDS, LEF and layout preview are saved in
`artifacts/wire500-cap370/`. All six Tiny Tapeout interface checks passed.
Magic extraction and Netgen LVS completed with a unique circuit match and
the LVS error checker passed. Full Tiny Tapeout precheck then passed all ten
checks, including KLayout SG13CMOS5L DRC, on the exported cap370 GDS. The
official summary is archived as `precheck-results.md` next to
`interface_checks.json`, `lvs.log`, and `full-precheck.log`. This candidate
is the locally verified artifact for submission review. Its physical ECO
is reproduced by the checkpoint scripts; a plain build of `src/config.json`
does not recreate this exact GDS.

## Earlier measurements

The 64-word, CRC-enabled RTL was built with LibreLane 3.1.0.dev4 and IHP
PDK revision `89d42ee6d2fd9b50b86a1aada6fee6673c3e6008`. The build
uses the Tiny Tapeout 8x4 floorplan and a 16.666 ns system clock period.
The detailed-route run resumed from the saved global-route state.

| Post-route metric | Result |
| --- | ---: |
| Allocated die area | 1.2253 mm² |
| Standard-cell area, excluding fill | 0.2668 mm² |
| Standard-cell count, excluding fill | 17,737 |
| Detailed-router DRC violations | 0 |
| Antenna-violating nets | 0 |
| Disconnected pins | 0 |

| Nominal extraction corner | Setup worst slack | Hold worst slack |
| --- | ---: | ---: |
| Fast, 1.32 V, −40 °C | +7.428 ns | +0.116 ns |
| Typical, 1.20 V, 25 °C | +4.027 ns | +0.299 ns |
| Slow, 1.08 V, 125 °C | −3.516 ns | +0.635 ns |

The baseline misses 60 MHz setup at the slow corner. Slow-corner setup
TNS is −255.915 ns. The worst path starts at `engine.pc[1]` and ends at
`engine.pin_values[5]`. The clock and pin path remains present in a
CRC-disabled build.

The post-global-route timing-repair experiment improved the extracted
slow-corner setup worst slack to −2.849 ns, with hold worst slack +0.655 ns.
It still misses the 60 MHz target.

## Registered one-hot fetch

The current RTL stores a one-hot fetch select alongside the architectural PC.
It passed all four pin-level RTL regressions. A routed 64-word, CRC-enabled
build measured −0.297 ns slow-corner setup worst slack, +0.641 ns slow-corner
hold worst slack, and −4.097 ns setup TNS. The remaining setup violations
start at `fetch_select[46]` and end at other fetch-select registers. A separate
post-global-route timing-repair run measured −0.345 ns setup worst slack and
+0.638 ns hold worst slack, so the original one-hot route is the better result.
Neither run meets the 16.666 ns period at the slow corner.

With both hold-repair margins set to zero, the routed one-hot design meets
the 16.666 ns timing period in the extracted reports. Worst setup slack is
+0.280 ns at the slow corner; worst hold slack is +0.0085 ns at the fast
corner. Setup and hold TNS are both zero at every measured corner. This is a
small hold margin. The STA report also lists three maximum-capacitance and
eight maximum-slew violations, so electrical signoff remains open. The
matching report is under
`/home/noice/pio-asic/fetch-onehot/runs/hold-route-resume/12-openroad-stapostpnr`.
This route has zero router DRC, antenna, and disconnected-pin violations.
Its routed IHP cell netlist passed the SPI, I2C, I2C address NACK, CRC-16/USB,
and management fault/reset pin-level regression in Icarus 13.0. This
functional gate simulation does not annotate routed delays.

A 20 ps placement and 10 ps global-route hold-margin trial raised fast-corner
hold worst slack to +0.0285 ns but gave −0.0180 ns slow-corner setup worst
slack. It does not meet the 16.666 ns period.

The selected 10 ps placement and 5 ps global-route hold-margin trial gives
+0.326 ns slow-corner setup worst slack and +0.0098 ns fast-corner hold worst
slack. Setup and hold TNS are zero across the measured corners. Its routed
report lists two maximum-capacitance and ten maximum-slew violations. The
report is under
`/home/noice/pio-asic/fetch-onehot/runs/hold-margin-10ps/19-openroad-stapostpnr`.
The hold margin and electrical violations still need signoff resolution.
The selected GDS, LEF, and routed cell netlist are copied to
`artifacts/hold-10ps/` on the D-backed project drive. The routed cell
netlist passed the pin-level regression with IHP cell models.

Enabling LibreLane post-global-route design repair improved slow-corner setup
worst slack to +0.520 ns, but reduced fast-corner hold worst slack to +0.0078
ns and increased maximum-slew violations to twelve. The selected artifact
therefore remains the 10 ps/5 ps hold-margin route. Tiny Tapeout GDS precheck
is running on that artifact; it has not yet produced a final pass/fail report.

Excluding `sg13cmos5l_nor4_1` from synthesis produced a separate routed trial
with +0.289 ns slow-corner setup and +0.0298 ns fast-corner hold. Its post-route
STA reports zero maximum-slew violations but six maximum-capacitance violations.
The trial is under `/home/noice/pio-asic/fetch-onehot/runs/nor4-drive/55-openroad-stapostpnr`.
Its routed IHP cell netlist passed the full pin-level regression. GDS, LEF,
and routed netlist are copied to `artifacts/nor4-drive/` on the D-backed drive.
The project config now selects this mapping because it removes all reported
maximum-slew violations and increases fast-corner hold margin.

Enabling post-global-route design repair on this mapping reduced capacitance
violations from six to five, but worsened slow-corner setup to +0.242 ns and
fast-corner hold to +0.0287 ns. The extra repair step is not selected.

The one-hot source is in `src/`. Its physical reports are under
`/home/noice/pio-asic/fetch-onehot/runs/fetch-resume/19-openroad-stapostpnr`
and `/home/noice/pio-asic/fetch-onehot/runs/fetch-timing-repair/14-openroad-stapostpnr`.

The source reports are under
`/home/noice/pio-asic/baseline/runs/route-resume/12-openroad-stapostpnr`
in Ubuntu. The timing-repair reports are under
`/home/noice/pio-asic/baseline/runs/timing-repair/14-openroad-stapostpnr`.
The experiment uses the original global-route checkpoint and enables
LibreLane post-global-route timing repair without changing the RTL.

The routed netlist passed the pin-level regression under Tiny Tapeout's
Icarus Verilog 13.0 build. The run covered SPI, I2C, I2C address NACK,
CRC-16/USB, and the management cancellation and fault/reset checks.
