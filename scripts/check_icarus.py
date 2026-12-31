"""Check archived Icarus cases against the expected simulation markers."""
from pathlib import Path
import re

logs = Path(__file__).resolve().parents[1] / "eco10" / "icarus"
expected = {
    "jtag": ["JTAG DR scan: 27 TCK edges, 16 shifts, target=96b3 host=a53d, idle"],
    "dual": ["concurrent SPI and UART", "shared open drain", "pending STOP"],
    "stress": ["interleaved two-lane", "lane 1 illegal instruction"],
    "rx_only": ["UART RX overrun"],
    "ps2_only": ["PS/2 RX valid bytes"],
    "crc_only": ["CRC-16/USB check word"],
    "management_only": ["management cancellation"],
}
for name in ("spi", "spi_div1", "uart_tx", "i2c", "i2c_nack", "i2c_write",
             "i2c_write_nack", "usb_data0", "usb_stuffed_token"):
    expected[name] = [name + ".txt ("]

failed = []
for case, markers in expected.items():
    path = logs / (case + ".log")
    text = path.read_text() if path.exists() else ""
    passed = re.findall(r"^PASS (.*)$", text, re.M)
    ok = (len(passed) == len(markers)
          and all(line.startswith(prefix) for line, prefix in zip(passed, markers))
          and "$finish called" in text.splitlines()[-1]
          and not re.search(r"(?im)\b(fatal|error|fail)\b", text))
    if not ok:
        failed.append(case)
    print("PASS" if ok else "INCOMPLETE OR FAILED", case, len(passed))
if failed:
    raise SystemExit("Check logs for " + ", ".join(failed))
print(f"{len(expected)} cases, {sum(map(len, expected.values()))} PASS markers")
