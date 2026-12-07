; CRC accelerator demo: reflected (LSB-first) CRC over N bytes, any width <= 16.
; Needs Cfg(out_shift_right=True).  Host words, in order:
;   1) polynomial in reflected form (CRC-16/USB, MODBUS: 0xA001;  CRC-5/USB: 0x14)
;   2) initial register value        (CRC-16/USB: 0xFFFF;         CRC-5/USB: 0x1F)
;   3) N-1                           (loop counter)
;   4..) N data words, byte in bits 7:0
; Result pushed to the RX FIFO: ~crc (16-bit complement).  For xorout=0 use `mov isr, crc`.
.wrap_target
            pull block                        ; idle point (wrap_bottom == idle_pc)
            mov crcpoly, osr
            pull block
            mov crc, osr
            pull block
            mov y, osr
loop:       pull block
            out x, 8
            crc step x, 8
            jmp y--, loop
            mov isr, ~crc
            push block
.wrap
