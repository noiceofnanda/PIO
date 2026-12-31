# Parallel programmable CRC experiment

PIO-plus Optimized uses the parallel CRC architecture. The original single-engine layout remains in layout/.

The instruction encoding, count semantics (zero encodes sixteen), state
width, reflected polynomial, source selection and retirement timing remain
unchanged. A MOV to CRCPOLY updates both the programmable polynomial and a
cached inverse coefficient vector on the same edge.

For state S, source D and reflected polynomial P, define the feedback bits
f[i] = S[i] xor D[i] xor sum(P[i-j-1] * f[j], j < i) over GF(2).
Let Q(z) = 1 + z P(z) mod z^16. The first sixteen feedback bits are
((S xor D) * Q^-1) mod z^16. The inverse exists for every polynomial
because Q has constant coefficient one. In characteristic two,
Q^-1 = Q * (Q^-1)^2. Coefficient k therefore depends only on inverse
coefficients through floor(k/2). This admits a tree of XOR reductions.

The cached inverse is computed from MOV's fully transformed source
(including inversion and reversal). CRC STEP masks feedback to count n,
forms the GF(2) product P * feedback, and returns the low sixteen bits
of (S xor (product << 1)) >> n. This is exactly the bitwise reflected
recurrence after n iterations. No intermediate CRC state or extra cycle
is visible to firmware.

The low-bit mask is decoded directly from the encoded count.

Tests:

    iverilog -g2012 -s tb_crc_parallel -o /tmp/crc-test src/*.v rtl/tb_crc_parallel.v
    vvp /tmp/crc-test
    python rtl/lockstep.py
    python rtl/run_rtl.py
    iverilog -g2012 -s tb_tt -Ptb_tt.DUAL=1 -o /tmp/dual-test src/*.v rtl/tb_tt.v
    vvp /tmp/dual-test

The CRC comparison uses real MOV retirement for the cache update,
then compares actual combinational STEP results with a serial reference for
all sixteen counts. Test vectors include zero, all-ones and standard
reflected polynomial examples plus seeded random values.
