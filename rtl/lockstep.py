"""Seeded lane test at the decoded host interface. Run with python rtl/lockstep.py."""
from pathlib import Path
import random
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'model'))
from isa import Cfg, Engine, assemble

def vectors(seed, f):
    rng = random.Random(seed)
    cfg = Cfg(mem_words=64, wrap_top=63, autopush=True, autopull=True,
              push_threshold=8, pull_threshold=8, in_shift_right=bool(seed & 1),
              out_shift_right=bool(seed & 2))
    ops = ['pull block', 'push block', 'push noblock', 'in osr, 8',
           'out x, 8', 'mov isr, x', 'mov crcpoly, osr', 'crc step x, 8',
           'mov y, crc', 'mov osr, ~y', 'in y, 4', 'out y, 4', 'set x, 13']
    image = assemble('\n'.join(f'{rng.choice(ops)} [{rng.randrange(3)}]'
                               for _ in range(64)), cfg)[0]
    e = Engine(image, cfg, fifo_depth=8)
    for word in image:
        print(f'{word:x}', file=f)
    print(12 | (seed & 3), file=f)
    for i in range(3000):
        action = rng.randrange(12) if i else 2
        addr = 4 if action == 0 and len(e.tx)<4 else 5 if action == 1 and e.rx else 0
        data = rng.randrange(65536)
        e.step(0)
        if addr == 4:
            e.tx.append(data)
        if addr == 5:
            e.rx.popleft()
        state = (e.pc,e.x,e.y,e.isr,e.osr,e.crc,e.crc_poly,e.delay,
                 e.isr_cnt,e.osr_shifted,int(e.in_prog),len(e.tx),len(e.rx),
                 e.rx[0] if e.rx else 0)
        print(addr, f'{data:x}', ''.join(f'{v:04x}' for v in state), file=f)

with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp)/'lock'
    subprocess.run(['iverilog','-g2012','-s','tb_lock','-o',exe,
                    *sorted((ROOT/'src').glob('*.v')),ROOT/'rtl/tb_lock.v'],check=True)
    for seed in range(4):
        with open(Path(tmp)/'vectors','w') as f:
            vectors(seed,f)
        print('seed', seed, flush=True)
        subprocess.run(['vvp',exe],cwd=tmp,check=True)
