; Bank 1 extension. Python assembly harness supplies the original bank-0 labels.
.org 32
            set pindirs, 0    side 1 [5] ; finish master ACK and release SDA
            set x, readbyte   side 1
            mov pc, x        side 1
target_error:
            mov isr, ~y      side 1 ; 0xfffd=write addr, 0xfffe=register, 0xffff=read addr
drain:      pull block       side 1 ; discard other words of this fixed four-TX-word request
            jmp y--, drain   side 1 ; Y+1 words remained at the time of target NACK
            push block       side 1
            set x, stop      side 1
            mov pc, x        side 1
