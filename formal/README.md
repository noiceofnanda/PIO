# RTL pin ownership

From the project root run **python3 formal/prove_pin_ownership.py** with
Yosys on PATH or set YOSYS to its executable. This is the supplied review
harness with explicit dual selection, local copies of the three RTL sources
for sandboxed Yosys, and checks for stale substitutions and solver errors.

The base case assumes reset on the first edge. The induction step assumes
the invariant on the first cycle and proves preservation on the next.
An unconstrained 35-bit vector replaces SPI outputs. The negative control
mutates only a temporary in-memory copy. Removing one peer check must yield
a counterexample. The proof checks two lanes with ADDR_WIDTH=5 and
ENABLE_CRC=0. It does not cover optimized gate behavior, clocks, electrical
contention or host SPI decoding. See [local results](../eco10/logs/formal.log).
