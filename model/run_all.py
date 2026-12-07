"""Run every test suite plus the legacy tick-level scripts.  Usage: python3 run_all.py"""
import subprocess, sys
steps = [
    ("unit + system tests (all test*.py)", [sys.executable, "-W", "error::ResourceWarning", "-m", "unittest", "discover", "-p", "test*.py", "-q"]),
    ("legacy I2C harness (run_tests.py)", [sys.executable, "run_tests.py"]),
    ("legacy SPI harness (run_spi.py)", [sys.executable, "run_spi.py"]),
]
ok = True
for title, cmd in steps:
    p = subprocess.run(cmd, capture_output=True, text=True)
    out = (p.stdout + p.stderr).strip().splitlines()
    print(f"== {title}: {'OK' if p.returncode == 0 else 'FAILED'}")
    print('\n'.join('   ' + l for l in out[-3:])); ok &= p.returncode == 0
sys.exit(0 if ok else 1)
