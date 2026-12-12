"""Render protocol pin waveforms from the 64-word RTL regression's VCD."""
import argparse
from bisect import bisect_right
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


PROTOCOLS = {
    1: ("spi", "SPI mode 0 · register read",
        [("CSₙ", "uo", 0), ("SCK", "uo", 1), ("MOSI", "uo", 2), ("MISO", "ui", 0)]),
    2: ("uart", "UART TX · two 8N1 frames",
        [("TX", "uo", 0)]),
    3: ("i2c", "I²C · register write with clock stretching",
        [("SCL", "uio", 1), ("SDA", "uio", 0)]),
    4: ("usb", "USB low-speed TX · stuffed IN token",
        [("D− output", "value", 0), ("D+ output", "value", 1), ("Drive enable", "oe", 0)]),
}


def read_vcd(path):
    signals = {}
    events = defaultdict(list)
    time = 0
    for line in path.read_text(encoding="ascii").splitlines():
        if not line:
            continue
        if line.startswith("$var "):
            _, _, _, code, name, *_ = line.split()
            signals[code] = name
        elif line.startswith("#"):
            time = int(line[1:])
        elif line[0] == "b":
            value, code = line[1:].split()
            if set(value) <= set("01"):
                events[signals[code]].append((time, int(value, 2)))
    return events


def render(events, case, output):
    name, title, pins = PROTOCOLS[case]
    markers = events["capture_protocol"]
    index = next(i for i, (_, marker) in enumerate(markers) if marker == case)
    start, stop = markers[index][0], markers[index + 1][0]
    traces = []
    for label, signal, bit in pins:
        samples = events[signal]
        previous = (samples[bisect_right(samples, (start, float("inf"))) - 1][1] >> bit) & 1
        trace = [(start, previous)]
        for time, value in samples:
            level = (value >> bit) & 1
            if start < time < stop and level != trace[-1][1]:
                trace.append((time, level))
        traces.append((label, trace))

    edges = [time for _, trace in traces for time, _ in trace[1:]]
    assert edges, f"No transitions captured for {name}"
    pad = max(50_000, (max(edges) - min(edges)) // 18)
    left, right = max(start, min(edges) - pad), min(stop, max(edges) + pad)
    fig, axes = plt.subplots(len(pins), sharex=True, squeeze=False,
                             figsize=(10, 1.65 + 0.58 * len(pins)))
    fig.patch.set_facecolor("#101820")
    for ax, (label, trace) in zip(axes.flat, traces):
        times, levels = zip(*trace, (stop, trace[-1][1]))
        ax.set_facecolor("#101820")
        ax.step([(time - left) / 1e6 for time in times], levels, where="post",
                color="#9af3d9", linewidth=1.7)
        ax.set(xlim=(0, (right - left) / 1e6), ylim=(-0.24, 1.24), yticks=[0, 1])
        ax.set_ylabel(label, color="#eef2f5", rotation=0, ha="right", labelpad=12)
        ax.tick_params(colors="#a9b7c8", labelsize=9)
        ax.grid(axis="x", color="#293846")
        for spine in ax.spines.values():
            spine.set_color("#293846")
    axes[-1, 0].set_xlabel("Time within capture (µs)", color="#a9b7c8")
    fig.suptitle(title, color="#eef2f5", fontweight="bold")
    fig.tight_layout()
    fig.savefig(output / f"{name}.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vcd", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    traces = read_vcd(args.vcd)
    for protocol in PROTOCOLS:
        render(traces, protocol, args.output)
