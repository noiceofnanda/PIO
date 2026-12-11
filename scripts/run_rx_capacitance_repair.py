"""Apply the two-buffer OpenROAD ECO to the original RX FIFO routed checkpoint."""
import argparse
import os
from pathlib import Path

from librelane.common import Toolbox
from librelane.steps import Step


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("resolved_config", type=Path)
    parser.add_argument("routed_state", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    output = args.output.resolve()
    script = Path(__file__).resolve().with_name("repair_rx_capacitance.tcl")
    step = Step.factory.get("OpenROAD.RepairDesignPostGRT").load(
        args.resolved_config.resolve(), str(args.routed_state.resolve()),
        pdk_root=os.environ["PDK_ROOT"],
    )
    step.get_script_path = lambda: str(script)
    step.start(toolbox=Toolbox(str(output / "tmp")), step_dir=str(output / "eco"))


if __name__ == "__main__":
    main()
