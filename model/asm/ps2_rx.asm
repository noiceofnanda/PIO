; Device-to-host PS/2, UI0=data and UI1=clock. Push valid bytes only.
; Shift data right, JMP pin=UI0. Y alternates between zero and all ones.
.wrap_target
idle:       wait 1 pin 1
            wait 0 pin 1
            jmp pin, idle
            mov isr, null
            set y, 0
            set x, 8
bits:       wait 1 pin 1
            wait 0 pin 1
            jmp pin, one
            jmp sample
one:        mov y, ~y
sample:     in pins, 1
            jmp x--, bits
            wait 1 pin 1
            wait 0 pin 1
            jmp pin, stop_high
            jmp idle
stop_high:  jmp !y, idle
            mov osr, isr
            out null, 7
            out isr, 8
            push noblock
.wrap
