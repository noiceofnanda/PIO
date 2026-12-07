"""Run the original regression suite, the ISA audit tests, and finding reproducers."""
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parent
checks = (
    ('run_all.py',),
    ('audit_v14.py', '--findings'),
    ('audit_v14.py',),
    ('audit_encoding.py',),
    ('audit_v15.py',),
    ('audit_i2c_nack.py',),
    ('audit_uart_overrun.py',),
    ('audit_execution_scope.py',),
    ('audit_v15_faults.py',),
    ('audit_host_v15.py',),
    ('audit_protocol_host.py',),
)
for args in checks:
    subprocess.run([sys.executable, *args], cwd=root, check=True)
