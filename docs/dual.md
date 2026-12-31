# Two-engine host interface

PIO-plus Optimized uses DUAL=1, the default in this reconstruction. The archived patch uses an explicit parameter override. The original single-engine files remain under layout/.

Management SPI register 0x0B selects lane 0 or 1 for subsequent transactions.
It reads back the selection and resets to zero. Other values set ACCESS_ERROR
on the currently selected lane. A host must serialize select and access.
The existing address map including program RAM is local to each lane.
Both memories scrub simultaneously. Allow 64 system clocks after reset.

Each lane has private execution state, divider, CRC, 64 words of program,
four TX and eight RX entries. Management bandwidth is shared. RUN commands
are sequential, with no simultaneous start guarantee. Both lanes see the
same inputs. APPLY checks the peer's live claims even when stopped.
To transfer ownership, stop the old owner and APPLY a configuration releasing
the pins first. Only open-drain claims can overlap. Each lane contributes
zero outside its enabled output mask, so OR combines outputs and enables.
Abort and sticky faults are lane-local. Board-level contention is not detected.

From the project root, with Python 3 and Icarus Verilog on PATH, run

    python model/verify.py
    python rtl/run_rtl.py
    python rtl/lockstep.py
    iverilog -g2012 -s tb_tt -Ptb_tt.DUAL=1 -o /tmp/dual.vvp src/*.v rtl/tb_tt.v
    vvp /tmp/dual.vvp

The dual test loads SPI mode 0 and UART TX over management SPI. It checks
MOSI and fixed-high MISO, samples a UART frame within SPI CS, then exercises
isolation, conflicting claims, shared drain release and STOP/fault ordering.
The seeded test uses a single lane at its decoded host boundary with four
random straight-line images and randomized valid FIFO traffic. It compares
selected registers, PC, shift counts, delay, retry, levels and RX head.
It does not cover all opcodes, the SPI synchronizer or random dual arbitration.

For generic counts run this with N set to 0 then 1.

    yosys -p "read_verilog src/*.v; chparam -set DUAL $N tt_um_pio_plus_v15; synth -top tt_um_pio_plus_v15 -flatten -noabc; check -assert; stat"

Generic counts do not predict routed area or timing. DUAL defaults to 1.

## Ownership and recovery

STOP, a fault, ABORT and a lane CONTROL reset retain the live claims.
Stop the owner, clear its claim and associated idle/safe masks in shadow
registers, then successfully APPLY before transferring ownership. A chip
reset also clears claims.

Clear stale ACCESS_ERROR (write 2 to EVENTS at 0x07), issue APPLY, then
read EVENTS bit 1. If a configuration-only APPLY fails, the previous live
configuration remains active and RUN can still start it. Program writes
instead set PROGRAM_DIRTY, which blocks RUN until a successful APPLY.

Open-drain sharing lets either engine pull a shared line low. It provides
no I²C bus arbitration. Coordinate bus access in software.

The [pin proof](../formal/prove_pin_ownership.py) uses arbitrary decoded
host inputs, two 32-word lanes and CRC disabled. Its reset base and
inductive step cover RTL ownership and safe masks. A deliberately removed
peer check must break the proof. It does not check SPI decoding, optimized
gate connectivity or external electrical behavior.
