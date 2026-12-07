"""Encode and exercise the USB program using only the supplied ISA documents."""
from pathlib import Path
import random
import re

ROOT = Path(__file__).resolve().parent
J, K, SE0, RELEASED = 1, 2, 0, None
REG = {"pins": 0, "x": 1, "y": 2, "null": 3, "crc": 7}
COND = {"!x": 1, "y--": 4, "!osre": 7}


def assemble():
    labels, instructions = {}, {}
    pc = 0
    for line in (ROOT / "usb_ls_tx.asm").read_text().splitlines():
        line = line.split(";")[0].strip()
        if not line:
            continue
        if line.startswith(".org "):
            pc = int(line.split()[1])
        elif line.endswith(":"):
            labels[line[:-1]] = pc
        else:
            match = re.fullmatch(r"(.*?)(?: \[(\d+)\])?", line)
            assert pc not in instructions and 0 <= pc < 64
            instructions[pc] = (re.split(r"[ ,]+", match[1]), int(match[2] or 0))
            pc += 1

    image = [0xA042] * 64  # MOV Y,Y fills unused words.
    for pc, ((op, *args), delay) in instructions.items():
        assert 0 <= delay < 32
        if op == "jmp":
            target = labels[args[-1]]
            assert pc // 32 == target // 32
            opcode, operand = 0, (COND[args[0]] << 5 if len(args) == 2 else 0) | (target & 31)
        elif op == "set":
            opcode, operand = 6, ({"pindirs": 4}.get(args[0], REG.get(args[0], 0)) << 5) | int(args[1])
        elif op == "mov":
            dest = {"pc": 3, "crc": 6, "x": 1}[args[0]]
            src = args[1]
            opcode, operand = 5, (dest << 5) | (8 if src.startswith("~") else 0) | REG[src.lstrip("~")]
        elif op == "pull":
            assert args == ["block"]
            opcode, operand = 4, 0xA0
        elif op == "out":
            assert args == ["x", "1"]
            opcode, operand = 3, 0x21
        else:
            assert op == "nop"
            opcode, operand = 5, 0x42
        image[pc] = (opcode << 13) | (delay << 8) | operand
    return image, labels, len(instructions)


def simulate(image, words, packet_count=1):
    fifo = list(words[:2])
    pending = list(words[2:])
    x = y = crc = osr = pc = pins = dirs = 0
    consumed = 16
    tick, releases = 0, 0
    trace = []
    for _ in range(1200 * packet_count):
        word = image[pc]
        op, delay, arg = word >> 13, (word >> 8) & 31, word & 255
        dest, src = arg >> 5, arg & 7
        next_pc = (pc + 1) & 63
        if op == 0:
            take = {0: True, 1: x == 0, 4: y != 0, 7: consumed < 16}[dest]
            if dest == 4:
                y = (y - 1) & 0xFFFF
            if take:
                next_pc = (pc & 32) | (arg & 31)
        elif op == 4:
            assert arg == 0xA0
            if not fifo:
                assert pc == 0, "FIFO underrun during packet"
                if pending:
                    fifo, pending = pending[:2], pending[2:]
                else:
                    break
            osr, consumed = fifo.pop(0), 0
        elif op == 3:
            assert arg == 0x21 and consumed < 16
            x, osr, consumed = osr & 1, osr >> 1, consumed + 1
        elif op == 5:
            value = {1: x, 2: y, 3: 0, 7: crc}[src]
            if arg & 8:
                value ^= 0xFFFF
            if dest == 3:
                next_pc = value & 63
            elif dest == 6:
                crc = value
            elif dest == 1:
                x = value
            else:
                assert dest == 2
                y = value
        else:
            assert op == 6
            value = arg & 31
            if dest == 0:
                pins = value
            elif dest == 4:
                if dirs and not value:
                    releases += 1
                dirs = value
            elif dest == 1:
                x = value
            else:
                assert dest == 2
                y = value
        trace.extend([pins if dirs else RELEASED] * (delay + 1))
        tick += delay + 1
        pc = next_pc
    assert releases == packet_count and pc == 0 and len(trace) == tick
    return trace


def expected(raw):
    level, ones = J, 0
    levels = []
    for i in range(32):
        bit = (raw >> i) & 1
        if bit:
            ones += 1
        else:
            level = K if level == J else J
            ones = 0
        levels.append(level)
        if ones == 6:
            level = K if level == J else J
            levels.append(level)
            ones = 0
    return [level for level in levels + [SE0, SE0, J] for _ in range(20)]


def crc5_token(field):
    crc = 31
    for i in range(11):
        feedback = (crc ^ (field >> i)) & 1
        crc = (crc >> 1) ^ (0x14 if feedback else 0)
    return crc ^ 31


def packet(pid, tail):
    return 0x80 | (pid << 8) | (tail << 16)


def words(raw):
    return [raw & 0xFFFF, raw >> 16]


def check(image, raw):
    trace = simulate(image, words(raw))
    sop = trace.index(K)
    assert trace[:sop] == [None] * 8
    wave = expected(raw)
    assert trace[sop:sop + len(wave)] == wave
    assert all(level is None for level in trace[sop + len(wave):])
    return len(wave) // 20 - 35


def main():
    image, labels, size = assemble()
    assert (labels["idle"], labels["j_emit"], labels["k_emit"]) == (0, 6, 32)
    assert crc5_token(0) == 0x02
    assert crc5_token(0x7FF) == 0x08
    tokens = [packet(pid, field | (crc5_token(field) << 11))
              for pid in (0xE1, 0x69, 0x2D) for field in range(2048)]
    data = [packet(pid, 0) for pid in (0xC3, 0x4B)]
    rng = random.Random(15)
    stress = [0xFFFFFFFE, 0xFC000000, 0x0007E000, 0x00007E00, 0]
    stress += [rng.getrandbits(32) & ~1 for _ in range(1024)]
    for raw in tokens + data + stress:
        check(image, raw)
    assert check(image, 0xFC000000) == 1  # terminal stuffed bit before EOP
    assert check(image, 0x0007E000) == 1  # run spans the FIFO-word boundary
    consecutive = [tokens[0], data[1]]
    trace = simulate(image, sum(map(words, consecutive), []), 2)
    pos = 0
    for raw in consecutive:
        pos = trace.index(K, pos)
        wave = expected(raw)
        assert trace[pos:pos + len(wave)] == wave
        pos += len(wave)
        assert trace[pos] is None
    (ROOT / "usb_ls_tx.hex").write_text("".join(f"{word:04X}\n" for word in image))
    print(f"PASS: {size} instructions, {len(tokens)} token vectors, {len(data)} ZLPs, "
          f"{len(stress)} synthetic bitstreams, and two consecutive submissions")


if __name__ == "__main__":
    main()
