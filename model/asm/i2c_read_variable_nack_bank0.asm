; Bank 0, exactly 32 words. ACK handler falls through to address 32.
; Host TX words: write address, register, read address, length minus one.
; Address/register bytes in high lane; length spans all 16 bits.
.wrap_target
            pull block        side 0          ; idle bus: wait for addr_w
            set y, 2          side 0
            jmp go            side 0          ; first START: bus idle, skip release steps
restart:    set pindirs, 0    side 1 [2]      ; repeated START: release SDA while SCL low
go:         wait 1 pin 9      side 0 [8]      ; release SCL, honor stretching, then setup time
            set pindirs, 1    side 0 [8]      ; SDA falls while SCL high = START; hold time
txbyte:     mov osr, ~osr     side 1          ; SCL low. invert: bit 1 -> release, bit 0 -> drive low
            set x, 7          side 1 [2]      ; pad SCL-low time of the first bit after START
bitloop:    out pindirs, 1    side 1 [5]      ; SDA change while SCL low
            wait 1 pin 9      side 0 [8]      ; SCL high (stretch-aware)
            jmp x--, bitloop  side 1 [3]      ; SCL falls
            set pindirs, 0    side 1 [5]      ; release SDA for ACK
            wait 1 pin 9      side 0 [8]      ; ACK clock high
            jmp pin, target_nack side 1 [3] ; sample target ACK before changing phase
            jmp y--, next     side 1          ; more bytes to send?
            out y, 16       side 1   ; autopull threshold 8 refills after address
readbyte:   set x, 7          side 1 [5]      ; ---- read one data byte (SDA released) ----
rbit:       wait 1 pin 9      side 0 [8]
            in pins, 1        side 1 [3]      ; sample SDA as SCL falls
            jmp x--, rbit     side 1 [5]
            push block      side 1 [3]
            jmp y--, ack    side 1
final:      wait 1 pin 9     side 0 [8]      ; last byte: NACK
stop:       set pindirs, 1    side 1 [5]      ; SDA low while SCL low
            wait 1 pin 9      side 0 [8]      ; SCL high, stop setup time
            set pindirs, 0    side 0          ; SDA rises while SCL high = STOP   (wrap_top)
.wrap
next:       pull block        side 1          ; next byte from host
            jmp !y, restart   side 1          ; y==0 -> addr_r needs a repeated START
            jmp txbyte        side 1          ; y==1 -> register byte
target_nack: mov pc, x       side 1 ; X=0xffff after the transmit loop, entry at 63
ack:        set pindirs, 1   side 1 [5]
            wait 1 pin 9     side 0 [8]
