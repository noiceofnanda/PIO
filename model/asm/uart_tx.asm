; UART TX, 8N1, 12 engine ticks per bit. UO0 is TX, reset high.
; Host words hold a byte in bits [7:0].
.wrap_target
            pull block
            set x, 7
            set pins, 0 [11]
bits:       out pins, 1 [10]
            jmp x--, bits
            set pins, 1 [11]
.wrap
