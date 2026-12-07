; WS2812 one-wire transmitter
; UO0 = data output
; 24 bits per pixel, MSB first
; Each host word contains one byte in bits [15:8].
;
; Configuration:
;   out_shift_right = false
;   autopull = true
;   pull_threshold = 8
;   set_base = 0, set_count = 1
;   idle_pc = 0
;   clkdiv = 1 (60 MHz target)

.wrap_target
idle:       pull block       ; only reached between complete pixels
            set x, 23

bitloop:    out y, 1
            set pins, 1 [18]
            jmp !y, zero
            nop [18]
            set pins, 0 [18]
            nop [13]
            jmp done

zero:       set pins, 0 [31]
            nop [20]

done:       jmp x--, bitloop

            ; Reset/latch interval: line remains low
            set pins, 0
            set y, 2

r_outer:    set x, 31
r_inner:    nop [31]
            jmp x--, r_inner
            jmp y--, r_outer
.wrap
