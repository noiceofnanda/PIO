"""Run a named subset of official TT checks; this is not full DRC/LVS."""
import json
import os
from pathlib import Path
import sys
import traceback

root = Path('/home/noice/pio-asic/fetch-onehot')
os.environ['PATH'] = '/home/noice/pio-asic/precheck-venv/bin:/home/noice/pio-asic/precheck-bin:' + os.environ.get('PATH', '')
os.chdir(root / 'tt/precheck')
sys.path.insert(0, str(root / 'tt/precheck'))
os.environ['PDK'] = 'ihp-sg13cmos5l'
os.environ['PDK_ROOT'] = '/home/noice/pio-asic/pdk/ciel/ihp-sg13/versions/89d42ee6d2fd9b50b86a1aada6fee6673c3e6008'
import precheck as p

stem = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else root / 'nor4-precheck/tt_um_pio_plus_v15'
gds, lef, netlist = (str(stem) + suffix for suffix in ('.gds', '.lef', '.v'))
tech = 'ihp-sg13cmos5l'
template = '../tech/ihp-sg13cmos5l/def/tt_block_8x4_pgvdd.def'
checks = {
    'top_cell': lambda: p.klayout_checks(gds, stem.name, tech, False),
    'pins': lambda: p.pin_check(gds, lef, template, stem.name, False, tech, False),
    'boundary': lambda: p.boundary_check(gds, template, tech),
    'layers': lambda: p.layer_check(gds, tech),
    'cell_names': lambda: p.cell_name_check(gds),
    'verilog_syntax': lambda: p.verilog_syntax_check(netlist),
}
results = {}
for name, check in checks.items():
    try:
        check()
        results[name] = 'PASS'
    except Exception as error:
        results[name] = f'FAIL: {error}'
        traceback.print_exc()
    print(name, results[name], flush=True)
out = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else Path('/mnt/d/Nanda/NC/asic/pio-plus/artifacts/nor4-drive/interface_checks.json')
out.write_text(json.dumps({'scope': 'Interface checks only; full DRC/LVS not included', 'results': results}, indent=2) + '\n')
sys.exit(any(value != 'PASS' for value in results.values()))
