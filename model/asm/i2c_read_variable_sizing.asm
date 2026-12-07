; Host-selected length sizing candidate. Fourth TX word is length minus one (16-bit).
; Emits one low-aligned RX word per byte. SCL stays low when PUSH blocks.
; Address/register NACK handling is omitted, as in the 32-word experiment.
; This candidate intentionally exceeds the one-bank budget. Do not deploy.
; side-set (1 bit, non-optional, drives SCL's direction): side 1 = SCL driven low, side 0 = SCL released.
; Y = phase counter (2: addr_w, 1: reg, 0: addr_r), X = bit counter.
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
            jmp y--, next     side 1          ; more bytes to send?
            pull block      side 1
            mov y, osr      side 1
readbyte:   set x, 7          side 1 [5]      ; ---- read one data byte (SDA released) ----
rbit:       wait 1 pin 9      side 0 [8]
            in pins, 1        side 1 [3]      ; sample SDA as SCL falls
            jmp x--, rbit     side 1 [5]
            push block      side 1 [3]
            jmp y--, ack    side 1
final:      wait 1 pin 9     side 0 [8]      ; second byte: NACK
stop:       set pindirs, 1    side 1 [5]      ; SDA low while SCL low
            wait 1 pin 9      side 0 [8]      ; SCL high, stop setup time
            set pindirs, 0    side 0          ; SDA rises while SCL high = STOP   (wrap_top)
.wrap
next:       pull block        side 1          ; next byte from host
            jmp !y, restart   side 1          ; y==0 -> addr_r needs a repeated START
            jmp txbyte        side 1          ; y==1 -> register byte
ack:        set pindirs, 1   side 1 [5]
            wait 1 pin 9     side 0 [8]
            set pindirs, 0   side 1 [5]
            jmp readbyte     side 1
