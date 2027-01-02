# Reproducing PIO-plus Optimized

The [timing patch](../eco10/V2-timing.patch) applies to original commit 644c3c5d31a03ff069694e3a0c139d45f38b6e6c and already includes the dual prototype. The original local Git history could not be recovered. The top now defaults to DUAL=1, matching the physical build. No other RTL logic changed after patch recovery. The new tests, documentation and packaging workflow are local additions.

## Example programs

| Lane | Assembly | Divider | Exclusive mask | TX word |
|---|---|---:|---:|---:|
| 0 | [SPI mode 0](../model/asm/spi_read.asm) | 100 | 0x0007 | 0x8F00 |
| 1 | [UART TX](../model/asm/uart_tx.asm) | 32 | 0x0008 | 0x00A5 |

SPI uses two side-set bits. The UART program's configurable output base is relocated to UO3. MISO is tied high in the fixture, so SPI RX must return 0xFFFF. This checks a known input level. The host starts the engines with two separate commands.

~~~asm
; Lane 0, excerpt from spi_read.asm
bitloop: out pins, 1      side 0 [1]
         in pins, 1       side 2 [2]
         jmp x--, bitloop side 0

; Lane 1, excerpt from uart_tx.asm
bits:    out pins, 1 [10]
         jmp x--, bits
~~~

Use register 0x0B to select an engine before accessing its registers, FIFOs or instruction memory. A stopped engine keeps its claims until APPLY releases them. The single management port serializes requests. See [dual operation](dual.md) and the [host map](host.md).

## Source regression

Run from the repo root with Python 3 and Icarus Verilog 13.

~~~sh
(cd eco10 && sha256sum -c SHA256SUMS)
(cd layout && sha256sum -c SHA256SUMS)
python3 scripts/check_programs.py
python3 model/verify.py
python3 rtl/lockstep.py
python3 rtl/run_rtl.py
iverilog -g2012 -s tb_crc_parallel -o /tmp/pio-crc src/*.v rtl/tb_crc_parallel.v
vvp /tmp/pio-crc
iverilog -g2012 -s tb_tt -Ptb_tt.DUAL=1 -o /tmp/pio-dual src/*.v rtl/tb_tt.v
vvp /tmp/pio-dual +stress
vvp /tmp/pio-dual +waveform=eco10/waves/rtl.vcd
~~~

The configuration sweep selects one lane. The dual and stress tests use two. The Python lockstep test checks selected lane state across four seeds of 3,000 cycles each. It does not prove system equivalence.

## Physical evidence

The [local precheck](../eco10/precheck/results.md) used the IHP SG13CMOS5L main deck in KLayout 0.30.4 tiled mode. The archived hierarchical LVS comparison matched 36 circuit pairs. A CLI version mismatch required a separate strict check of all 45 ports with KLayout Python 0.30.14 after restoring the case of schematic names from the CDL.

The manual custom GDS workflow packages the optimized layout. Rehardening can produce a different layout. The original layout directory is retained only as a fallback.

## Routed functional simulation

Use Bash, Python 3, a C++20 compiler, Make and Verilator 5.054 on PATH. From the repo root run

~~~sh
bash scripts/dual-rtl.sh
bash scripts/replay-eco10.sh
python3 scripts/plot_overlap.py eco10/waves/concurrent.vcd eco10/waves/concurrent.svg
~~~

The replay checks the archived file digests before building. The Verilator path omits 64,757 empty, unconnected filler instances and retains the logic connectivity. [Cell adaptation](../scripts/eco_cells.py) lowers the IHP flip-flop UDP to a positive-edge register with active-low asynchronous reset and implements the 2:1 and 4:1 UDP multiplexers with binary selects. This is a two-state, functional replay. It cannot establish X propagation, metastability or SDF timing. Inspect [routed protocol output](../eco10/logs/replay.log), [concurrency](../eco10/logs/concurrent.log), [FIFO and fault isolation](../eco10/logs/stress.log), and [dual RTL output](../eco10/logs/protocols-rtl.log).

### Icarus four-state regression

Run the following commands with Icarus Verilog 13, Python 3 and GNU xargs.

```sh
JOBS=2 bash scripts/icarus-full.sh
python3 scripts/check_icarus.py
```

The runner checks the optimized input hashes and compiles the complete routed netlist once. Each case starts a new simulator process with an independent reset. To repeat selected cases, append their names to the shell command, for example `dual stress ps2_only`. The checker always evaluates the entire log directory. It requires case-specific messages and a final simulator finish record.

The [16 archived cases](../eco10/icarus/) combine 14 protocol and stress runs, the [dual-engine run](../eco10/icarus/dual.log) and the [JTAG scan](../eco10/icarus/jtag.log) on the same routed netlist. The [hosted regression](https://github.com/noiceofnanda/PIO/actions/runs/52938427550) generated all 16 logs from scratch. Machine-specific prefixes in the local simulation logs under `eco10/logs/` have been shortened for readability. The earlier bench predates the fixture selectors, so its finish line number differs. Its trace was archived as [icarus.vcd](../eco10/waves/icarus.vcd). The 16.666 ns clock period models approximately 60 MHz. The tests exercise digital functionality without extracted delays.

The Icarus path uses the complete netlist and original IHP models from IHP-Open-PDK revision 89d42ee6d2fd9b50b86a1aada6fee6673c3e6008. The functional simulation does not load an SDF file. The published Verilator results stand separately.

The two-engine test exercises an overlapping exclusive claim by issuing the second APPLY while the first claim remains live. The host is serial, so two management writes cannot arrive on the same cycle. The echo stress program runs PULL, MOV ISR from OSR and PUSH on each engine. It checks the two FIFO orders before inducing an illegal instruction on lane 1. The earlier test checks abort isolation separately.
