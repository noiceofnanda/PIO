"""Run a named subset of official TT checks; this is not full DRC/LVS."""
import json
import os
from pathlib import Path
import sys
import traceback

if len(sys.argv) != 3:
    sys.exit('Usage: check_layout_interfaces.py GDS_STEM RESULTS_JSON')
stem, out = (Path(arg).resolve() for arg in sys.argv[1:])
precheck_dir = Path(os.environ['PIO_TT_ROOT']).resolve() / 'precheck'
os.chdir(precheck_dir)
sys.path.insert(0, str(precheck_dir))
os.environ['PDK'] = 'ihp-sg13cmos5l'
import precheck as p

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
out.write_text(json.dumps({'scope': 'Interface checks only; full DRC/LVS not included', 'results': results}, indent=2) + '\n')
sys.exit(any(value != 'PASS' for value in results.values()))
