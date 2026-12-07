"""Canonical ISA encoding check with an independent operand table from ISA_REFERENCE.md."""
import unittest

from pioplus_v14 import Cfg, enc_line


def decode_operand(opcode, operand):
    field, low = divmod(operand, 32)
    width = low or 16
    if opcode == 0:
        cond = ('always', '!x', 'x--', '!y', 'y--', 'x!=y', 'pin', '!osre')[field]
        return f'jmp {cond}, {low}'
    if opcode == 1:
        if field in (0, 4) and low < 16:
            return f'wait {field >> 2} pin {low}'
        return None
    if opcode == 2:
        name = ('pins', 'x', 'y', 'null', None, 'osr', None, None)[field]
        return f'in {name}, {width}' if name and low < 16 else None
    if opcode == 3:
        name = ('pins', 'x', 'y', 'null', 'pindirs', 'pc', None, 'isr')[field]
        return f'out {name}, {width}' if name and low < 16 else None
    if opcode == 4:
        return {0: 'push noblock', 32: 'push block',
                128: 'pull noblock', 160: 'pull block'}.get(operand)
    if opcode == 5:
        dst = ('pins', 'x', 'y', 'pc', 'isr', 'osr', 'crc', 'crcpoly')[field]
        src = ('pins', 'x', 'y', 'null', None, 'isr', 'osr', 'crc')[low & 7]
        modifier = ('', '~', '::', None)[low >> 3]
        return f'mov {dst}, {modifier}{src}' if src and modifier is not None else None
    if opcode == 6:
        name = ('pins', 'x', 'y', None, 'pindirs', None, None, None)[field]
        return f'set {name}, {low}' if name else None
    name = ('pins', 'x', 'y', 'null', 'isr', None, None, None)[field]
    return f'crc step {name}, {width}' if name and low < 16 else None


class Encoding(unittest.TestCase):
    def test_canonical_word_round_trip_at_default_cfg(self):
        checked = 0
        config = Cfg()
        for raw in range(65536):
            source = decode_operand(raw >> 13, raw & 255)
            if source is None:
                continue
            delay = (raw >> 8) & 31
            self.assertEqual(enc_line(f'{source} [{delay}]', {}, config), raw, hex(raw))
            checked += 1
        self.assertEqual(checked, 27520)


if __name__ == '__main__':
    unittest.main()
