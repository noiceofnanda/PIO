"""Run the original regression suite, the ISA audit tests, and finding reproducers."""
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parent
checks = (
    ('run_all.py',),
    ('audit_instruction_timing.py', '--findings'),
    ('audit_instruction_timing.py',),
    ('audit_encoding.py',),
    ('audit_engine.py',),
    ('audit_i2c_nack.py',),
    ('audit_uart_overrun.py',),
    ('audit_execution_scope.py',),
    ('audit_faults.py',),
    ('audit_host.py',),
    ('audit_protocol_host.py',),
)
for args in checks:
    subprocess.run([sys.executable, *args], cwd=root, check=True)
