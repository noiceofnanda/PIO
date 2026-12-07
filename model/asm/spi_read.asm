; SPI master, mode 0, 16-bit full-duplex register read: host word = cmd<<8; result word = (junk<<8)|data.
; Pins: CS = uo[0], SCK = uo[1], MOSI = uo[2], MISO = ui[0].
; side-set (2 bits, non-optional): bit0 -> CS, bit1 -> SCK.  side 1 = CS high, 2 = SCK high + CS low, 0 = CS low.
.wrap_target
            pull block        side 1          ; idle: CS high, SCK low
            set x, 15         side 0 [1]      ; CS low, setup time
bitloop:    out pins, 1       side 0 [1]      ; MOSI bit, SCK low
            in  pins, 1       side 2 [2]      ; SCK rises; sample MISO
            jmp x--, bitloop  side 0          ; SCK falls
            push block        side 0 [1]      ; hand received word to host
            nop               side 1 [3]      ; CS high (wrap_top)
.wrap
