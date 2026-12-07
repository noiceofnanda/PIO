; USB low-speed TX. UIO0=D-, UIO1=D+. J=1, K=2, SE0=0.
; Full image, 60 MHz system clock, CLKDIV=2, 20 ticks per bit.
; Idle at 0. Preload two LSB-first words for every 32-raw-bit packet.
; Assemble each .org block separately, then merge into one 64-word image.
; CRC register is a one-bit "second word pending" flag.
.org 0
idle:
    pull block
    set y, 5
    set x, 1
    mov crc, x
    set x, 9
    mov pc, ~x

j_emit:
    set pins, 1 [9]
j_fetch:
    jmp !osre, j_fast
    mov x, crc
    jmp !x, j_end_pad
    mov crc, null
    pull block
j_bit:
    out x, 1
    jmp !x, j_zero
    jmp y--, j_one
    jmp j_sixth [1]
j_one:
    jmp j_emit [1]
j_fast:
    jmp j_bit [3]
j_sixth:
    set pins, 1 [16]
j_zero:
    set y, 5
    set x, 31
    mov pc, ~x
j_end_pad:
    jmp j_eop [6]
j_eop:
    set pins, 0 [31]
    nop [7]
    set pins, 1 [19]
    set pindirs, 0
    jmp idle

.org 32
k_emit:
    set pins, 2 [9]
k_fetch:
    jmp !osre, k_fast
    mov x, crc
    jmp !x, k_end_pad
    mov crc, null
    pull block
k_bit:
    out x, 1
    jmp !x, k_zero
    jmp y--, k_one
    jmp k_sixth [1]
k_one:
    jmp k_emit [1]
k_fast:
    jmp k_bit [3]
k_sixth:
    set pins, 2 [16]
k_zero:
    set y, 5
    set x, 6
    mov pc, x
k_end_pad:
    jmp k_eop [6]
k_eop:
    set pins, 0 [31]
    nop [7]
    set pins, 1 [19]
    set pindirs, 0
    mov pc, null

; PC 54. Consume the known-zero first SYNC bit and drive K as OE turns on.
k_start:
    set pins, 2
    out x, 1
    set pindirs, 3 [8]
    jmp k_fetch
