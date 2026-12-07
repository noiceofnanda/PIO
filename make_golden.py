"""Regenerate golden/*.csv: per-engine-tick traces of the reference model, for lock-step comparison
with RTL (cocotb) or for detecting unintended model changes.

Row format (CycleAdapter.trace): cycle,pc,out_lat,dirs,sync_in
  cycle    system-clock cycle count at which the engine ticked
  pc       program counter AFTER the tick; out_lat / dirs: pin latch and direction registers AFTER the tick
  sync_in  synchronized input vector the tick sampled (2-flop synchronizer output, 16 logical bits)
Run `python3 make_golden.py` only when a model change is intentional, and review the diff.
"""
import os, sys
import models, protocols
from cycle_v14 import CycleAdapter

HERE = os.path.dirname(os.path.abspath(__file__))
GOLDEN = os.path.join(HERE, 'golden')

def _rows(trace): return [','.join(str(v) for v in t) for t in trace]

def scenarios():
    out = {}
    rx, _, a, f = models.run_spi_read(clkdiv=3, delay=0)
    assert rx == 0xA7; out['spi_read_clkdiv3'] = _rows(a.trace)
    r = models.run_i2c_read(clkdiv=3, stretch=0, stop_on_rx=True)
    assert r['rx'] == [0xC3]; out['i2c_read_clkdiv3'] = _rows(r['adapter'].trace)
    cfg, words, labels, claim = protocols.crc_engine()
    a = CycleAdapter(words, cfg, clkdiv=1)
    a.engine.tx.extend([0xA001, 0xFFFF, 8] + [ord(c) for c in '123456789'])
    for _ in range(400):
        a.cycle(0)
        if a.engine.rx: break
    assert a.engine.rx[0] == 0xB4C8; out['crc16_usb_123456789'] = _rows(a.trace)
    return out

def main():
    os.makedirs(GOLDEN, exist_ok=True)
    for name, rows in scenarios().items():
        with open(os.path.join(GOLDEN, name + '.csv'), 'w') as fh:
            fh.write('cycle,pc,out_lat,dirs,sync_in\n' + '\n'.join(rows) + '\n')
        print(f'{name}: {len(rows)} engine ticks')

if __name__ == '__main__': main()
