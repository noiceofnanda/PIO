; UO0 TMS, UO1 TCK, UO2 TDI, UI0 TDO. Side value = 2*TCK + TMS.
; Reset selects a target-specific 16-bit data register. Shift right both ways.
.wrap_target
        pull block       side 0
        set x, 4         side 1
reset:  nop              side 3
        jmp x--, reset   side 1
        nop              side 0
        nop              side 2 ; Idle
        nop              side 1
        nop              side 3 ; Select-DR
        nop              side 0
        nop              side 2 ; Capture-DR
        set x, 14        side 0
        nop              side 2 ; Shift-DR
bits:   out pins, 1      side 0
        in pins, 1       side 2
        jmp x--, bits    side 0
        out pins, 1      side 1
        in pins, 1       side 3 ; last bit and Exit1-DR
        nop              side 1
        nop              side 3 ; Update-DR
        nop              side 0
        nop              side 2 ; Idle
        push block       side 0
.wrap
