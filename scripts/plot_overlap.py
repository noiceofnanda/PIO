"""Decode the first 16-clock CS window from the public pad trace, time in ps."""
import bisect,sys
from pathlib import Path
src=Path(sys.argv[1])
trace={}
ids=set()
t=0
with src.open() as f:
 for line in f:
  p=line.split()
  if not p:continue
  if p[0]=='$var' and p[4]=='uo' and p[2]=='8':ids.add(p[3])
  if line.startswith('#'):t=int(line[1:])
  if line.startswith('b') and p[1] in ids:
   b=p[0][1:][-4:]
   if set(b)<=set('01'):trace[t]=int(b,2)
assert ids
ts=list(trace)
def val(t):return trace[ts[bisect.bisect_right(ts,t)-1]]
def bit(t,i):return val(t)>>i&1
def edges(i,v):return [t for t in ts[1:] if bit(t,i)==v and bit(t-1,i)!=v]
for a in edges(0,0):
 z=next((t for t in edges(0,1) if t>a),None)
 if not z:continue
 rises=[t for t in edges(1,1) if a<t<z]
 if len(rises)==16:break
else:raise ValueError('missing 16-clock frame')
spi=int(''.join(str(bit(t,2)) for t in rises),2)
u=next(t for t in edges(3,0) if a<t<z)
period=384*16666
samples=[u+period//2+i*period for i in range(10)]
bits=[bit(t,3) for t in samples]
uart=sum(b<<i for i,b in enumerate(bits[1:-1]))
assert (spi,uart,bits[0],bits[-1])==(0x8f00,0xa5,0,1)
assert u+10*period<=z
print(f'{src.name}  SPI 0x{spi:04X} CS 0..{(z-a)/1e6:.3f} us | UART TX 0x{uart:02X} {(u-a)/1e6:.3f}..{(u+period*10-a)/1e6:.3f} us')
if len(sys.argv)<3:sys.exit()
s=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1100 365" font-family="DejaVu Sans,sans-serif"><rect width="1100" height="365" fill="#101f33"/>']
def text(x,y,v,size=14,c='#ebf4ff'):
 s.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{c}">{v}</text>')
text(27,36,'SPI mode 0   /   0x8F00                       UART TX   /   0xA5  ·  8N1',21)
def x(t):return round(150+890*(t-a)/(z-a),2)
s.append(f'<rect x="{x(u)}" y="56" width="{x(u+10*period)-x(u)}" height="248" fill="#1b3649"/>')
for d in range(0,int((z-a)/1e6)+1,20):
 xx=x(a+d*1000000)
 s.append(f'<path d="M{xx} 55v249" stroke="#385065"/>')
 text(xx-5,328,d,13)
text(27,328,'Time (µs)')
for i,label in enumerate(['CS (active low)','SCLK','MOSI','UART TX']):
 y=99+i*64
 c='#64dbd2' if i<3 else '#ffc46b'
 text(26,y-6,label,15,c)
 path=f'M125 {y-bit(a-1,i)*25}'
 for t in ts:
  if a<=t<=z and bit(t,i)!=bit(t-1,i):path+=f'H{x(t)}V{y-bit(t,i)*25}'
 s.append(f'<path d="{path}H1065" fill="none" stroke="{c}" stroke-width="2.5"/>')
for t in rises:text(x(t)-4,189,bit(t,2),12)
for t,b in zip(samples,['S',*bits[1:-1],'P']):text(x(t)-4,254,b,13,'#ffc46b')
text(150,352,'Time relative to CS assertion   ·   S = start, P = stop   ·   shaded region = UART frame',13,'#b4c7dd')
Path(sys.argv[2]).write_text('\n'.join(s+['</svg>']))
