; UART RX, 8N1, 12 engine ticks per bit. UI0 is RX.
; RX word 0..255 on success or 0x8000 on bad stop (including break).
.wrap_target
idle:       wait 0 pin 0 [5]
            jmp pin, idle
            set x, 7 [10]
bits:       in pins, 1 [10]
            jmp x--, bits
            jmp pin, good
            set x, 1
            mov isr, ::x
            push block
            wait 1 pin 0
            jmp idle
good:       mov osr, isr
            out null, 8
            out isr, 8
            push block
.wrap
