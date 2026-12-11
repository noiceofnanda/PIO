"""Run a targeted physical ECO with the pinned LibreLane step environment."""
from pathlib import Path
import os
from librelane.steps import Step
from librelane.common import Toolbox

root = Path(os.environ.get('PIO_BUILD_ROOT', '/home/noice/pio-asic/fetch-onehot'))
source = root / 'runs/nor4-wire500/01-openroad-repairdesignpostgrt'
out = root / 'runs/wire500-targeted'
step = Step.factory.get('OpenROAD.RepairDesignPostGRT').load(
    source / 'config.json', str(source / 'state_out.json'),
    pdk_root=os.environ.get('PDK_ROOT', '/home/noice/pio-asic/pdk'),
)
step.get_script_path = lambda: str(out / 'repair.tcl')
step.start(toolbox=Toolbox(str(out / 'tmp')), step_dir=str(out / 'eco'))
