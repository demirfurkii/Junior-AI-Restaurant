"""QR codes. Only the part that the address of the restaurant needs: versions 1 to 6, error correction level L, one mask."""
from __future__ import annotations

from ..i18n import tr_core

_BLOCKS = (19, 7, 1), (34, 10, 1), (55, 15, 1), (80, 20, 1), (108, 26, 1), (68, 18, 2)  # By version: data bytes, correction bytes, blocks.
_FORMAT = 0b111011111000100  # "Level L, mask 0" as the standard writes it.


def _product(a: int, b: int) -> int:
    """In GF(256) with x⁸ + x⁴ + x³ + x² + 1."""
    result = 0
    while b:
        result ^= a if b & 1 else 0
        a, b = a << 1 ^ (0x11D if a & 128 else 0), b >> 1
    return result


def _correction(data: list[int], count: int) -> list[int]:
    """The bytes of Reed-Solomon."""
    generator, root, rest = [1], 1, [0] * count
    for _ in range(count):
        generator, root = [a ^ _product(b, root) for a, b in zip([*generator, 0], [0, *generator])], _product(root, 2)
    for byte in data:
        head = byte ^ rest[0]
        rest = [a ^ _product(head, factor) for a, factor in zip([*rest[1:], 0], generator[1:])]
    return rest


def matrix(text: str) -> list[str]:
    """The rows: "1" is black. Around it four white squares have to stay free."""
    data = text.encode()
    version = next((number for number, (size, _, blocks) in enumerate(_BLOCKS, 1) if len(data) + 2 <= size * blocks), None)
    if not version:
        raise ValueError(tr_core("The address doesn't fit in a QR code."))
    side, (size, extra, blocks) = 17 + 4 * version, _BLOCKS[version - 1]
    bits = f"0100{len(data):08b}" + "".join(f"{byte:08b}" for byte in data) + "0000"  # 0100: the text is made of bytes.
    content = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    content += ([236, 17] * size)[:size * blocks - len(content)]
    parts = [content[i * size:i * size + size] for i in range(blocks)]
    ordered = [byte for group in (parts, [_correction(part, extra) for part in parts]) for row in zip(*group) for byte in row]

    grid: list[list[int | None]] = [[None] * side for _ in range(side)]
    for i in range(side):  # The timing lines; where they meet the corners they are painted over below.
        grid[6][i] = grid[i][6] = 1 - i % 2
    for y in range(-4, 5):  # The three big corner squares and the small one at the bottom right.
        for x in range(-4, 5):
            ring = max(abs(y), abs(x))
            for center_y, center_x in ((3, 3), (3, side - 4), (side - 4, 3)):
                if 0 <= center_y + y < side and 0 <= center_x + x < side:
                    grid[center_y + y][center_x + x] = int(ring not in (2, 4))
            if version > 1 and ring < 3:
                grid[side - 7 + y][side - 7 + x] = int(ring != 1)
    first = [(i, 8) for i in (0, 1, 2, 3, 4, 5, 7, 8)] + [(8, i) for i in (7, 5, 4, 3, 2, 1, 0)]
    second = [(8, side - 1 - i) for i in range(8)] + [(side - 15 + i, 8) for i in range(8, 15)]
    for i in range(15):
        for y, x in (first[i], second[i]):
            grid[y][x] = _FORMAT >> i & 1
    grid[side - 8][8] = 1

    stream = iter("".join(f"{byte:08b}" for byte in ordered) + "0" * 7)
    for number, right in enumerate([*range(side - 1, 6, -2), 5, 3, 1]):  # Two columns at a time, up and down; column 6 belongs to the timing.
        for y in range(side) if number % 2 else range(side - 1, -1, -1):
            for x in (right, right - 1):
                if grid[y][x] is None:
                    grid[y][x] = int(next(stream)) ^ (y + x + 1) % 2
    return ["".join(map(str, row)) for row in grid]


def for_terminal(rows: list[str], colours: bool = False) -> str:
    """Two rows in one line of text, white on black, with the white edge a camera needs. Without colours it takes those of the terminal, which has
    to be dark then."""
    side = len(rows) + 4
    padded = ["0" * side, "0" * side, *(f"00{row}00" for row in rows), "0" * side, "0" * side]
    if len(padded) % 2:
        padded.append("0" * side)
    signs = {"00": "█", "01": "▀", "10": "▄", "11": " "}
    lines = ("".join(signs[a + b] for a, b in zip(upper, lower)) for upper, lower in zip(padded[::2], padded[1::2]))
    return "\n".join(f"\x1b[38;5;231;48;5;16m{line}\x1b[0m" if colours else line for line in lines)
