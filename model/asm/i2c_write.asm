; I2C single-register write. Preload three TX words with address+W, register,
; and data in bits 15:8. RX returns 0 on ACK or 0xFFFF on NACK after STOP.
; Same open-drain pin configuration as i2c_read.asm.
.wrap_target
            pull block        side 0
            set y, 2          side 0
            wait 1 pin 9      side 0 [8]
            set pindirs, 1    side 0 [8]
txbyte:     mov osr, ~osr     side 1
            set x, 7          side 1 [2]
bitloop:    out pindirs, 1    side 1 [5]
            wait 1 pin 9      side 0 [8]
            jmp x--, bitloop  side 1 [3]
            set pindirs, 0    side 1 [5]
            wait 1 pin 9      side 0 [8]
            jmp pin, nack     side 1 [3]
            jmp y--, next     side 1
            mov isr, null     side 1
stop:       set pindirs, 1    side 1 [5]
            wait 1 pin 9      side 0 [8]
            set pindirs, 0    side 0
            push block        side 0
.wrap
next:       pull block        side 1
            jmp txbyte        side 1
nack:       mov isr, ~null    side 1
discard:    jmp y--, dropword side 1
            jmp stop          side 1
dropword:   pull block        side 1
            jmp discard       side 1
