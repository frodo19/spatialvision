"""A QR code of a short text, as the web page's address, written as a PNG picture.

Byte mode, error correction level M, versions 1 to 6: up to 106 bytes. As the standard (ISO/IEC 18004)
says, after the QR Code generator library of Project Nayuki:

Copyright (c) Project Nayuki. (MIT License)
https://www.nayuki.io/page/qr-code-generator-library

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
documentation files (the "Software"), to deal in the Software without restriction, including without limitation
the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and
to permit persons to whom the Software is furnished to do so, subject to the following conditions:
- The above copyright notice and this permission notice shall be included in all copies or substantial portions
  of the Software.
- The Software is provided "as is", without warranty of any kind, express or implied, including but not limited
  to the warranties of merchantability, fitness for a particular purpose and noninfringement. In no event shall
  the authors or copyright holders be liable for any claim, damages or other liability, whether in an action of
  contract, tort or otherwise, arising from, out of or in connection with the Software or the use or other
  dealings in the Software.
"""

import struct
import zlib

# For each version, level M: error correction bytes in each block, and how many blocks.
_ECC = (None, (10, 1), (16, 1), (26, 1), (18, 2), (24, 2), (16, 4))
_LEVEL = 0  # level M in the format bits
QUIET = 4  # modules of white around it


def _times(x, y):
    """In GF(2^8), modulo x^8 + x^4 + x^3 + x^2 + 1."""
    z = 0
    for i in reversed(range(8)):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def _divisor(degree):
    result = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for j in range(degree):
            result[j] = _times(result[j], root)
            if j + 1 < degree:
                result[j] ^= result[j + 1]
        root = _times(root, 2)
    return result


def _remainder(data, divisor):
    result = [0] * len(divisor)
    for byte in data:
        factor = byte ^ result.pop(0)
        result.append(0)
        for i, coefficient in enumerate(divisor):
            result[i] ^= _times(coefficient, factor)
    return result


def _raw_modules(version):
    """How many modules are left for the data and its error correction."""
    result = (16 * version + 128) * version + 64
    if version >= 2:
        count = version // 7 + 2
        result -= (25 * count - 10) * count - 55
    return result


def _data_bytes(version):
    each, blocks = _ECC[version]
    return _raw_modules(version) // 8 - each * blocks


def _alignments(version, size):
    if version == 1:
        return []
    count = version // 7 + 2
    step = (version * 8 + count * 3 + 5) // (count * 4 - 4) * 2
    return [6] + sorted(size - 7 - i * step for i in range(count - 1))


def _penalty(modules):
    size, score = len(modules), 0
    for lines in (modules, list(zip(*modules))):
        for line in lines:
            run, colour = 0, None
            for dark in line:
                if dark == colour:
                    run += 1
                else:
                    score += max(0, run - 2) if run >= 5 else 0
                    run, colour = 1, dark
            score += max(0, run - 2) if run >= 5 else 0
            text = "".join("1" if dark else "0" for dark in line)
            score += 40 * (text.count("1011101") and (text.count("00001011101") + text.count("10111010000")))
    for y in range(size - 1):
        for x in range(size - 1):
            if modules[y][x] == modules[y][x + 1] == modules[y + 1][x] == modules[y + 1][x + 1]:
                score += 3
    dark = sum(map(sum, modules))
    total = size * size
    score += (abs(dark * 20 - total * 10) + total - 1) // total * 10
    return score


_MASKS = (
    lambda x, y: (x + y) % 2 == 0, lambda x, y: y % 2 == 0, lambda x, y: x % 3 == 0,
    lambda x, y: (x + y) % 3 == 0, lambda x, y: (x // 3 + y // 2) % 2 == 0,
    lambda x, y: x * y % 2 + x * y % 3 == 0, lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
    lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0,
)


def modules(text):
    """The code's squares, row by row: True where dark."""
    data = text.encode("utf-8")
    version = next((v for v in range(1, len(_ECC)) if 4 + 8 + 8 * len(data) <= 8 * _data_bytes(v)), None)
    if version is None:
        raise ValueError("too long for a small QR code")
    capacity = _data_bytes(version)
    bits = [0, 1, 0, 0] + [(len(data) >> i) & 1 for i in reversed(range(8))]
    for byte in data:
        bits += [(byte >> i) & 1 for i in reversed(range(8))]
    bits += [0] * min(4, capacity * 8 - len(bits))
    bits += [0] * (-len(bits) % 8)
    codewords = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    pad = 0xEC
    while len(codewords) < capacity:
        codewords.append(pad)
        pad ^= 0xEC ^ 0x11

    # Split into blocks, each with its error correction, then interleave them.
    each, count = _ECC[version]
    total = _raw_modules(version) // 8
    short = count - total % count
    short_length = total // count
    divisor = _divisor(each)
    blocks, k = [], 0
    for i in range(count):
        part = codewords[k:k + short_length - each + (0 if i < short else 1)]
        k += len(part)
        correction = _remainder(part, divisor)
        if i < short:
            part = part + [0]
        blocks.append(part + correction)
    stream = [block[i] for i in range(len(blocks[0])) for j, block in enumerate(blocks)
              if i != short_length - each or j >= short]

    size = version * 4 + 17
    grid = [[False] * size for _ in range(size)]
    fixed = [[False] * size for _ in range(size)]

    def put(x, y, dark):
        grid[y][x], fixed[y][x] = dark, True

    for i in range(size):
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                if 0 <= cx + dx < size and 0 <= cy + dy < size:
                    put(cx + dx, cy + dy, max(abs(dx), abs(dy)) not in (2, 4))
    places = _alignments(version, size)
    for i, ax in enumerate(places):
        for j, ay in enumerate(places):
            if (i, j) in ((0, 0), (0, len(places) - 1), (len(places) - 1, 0)):
                continue  # where the finders are
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    put(ax + dx, ay + dy, max(abs(dx), abs(dy)) != 1)

    def format_bits(mask):
        value = _LEVEL << 3 | mask
        rest = value
        for _ in range(10):
            rest = (rest << 1) ^ ((rest >> 9) * 0x537)
        value = (value << 10 | rest) ^ 0x5412
        bit = [(value >> i) & 1 == 1 for i in range(15)]
        for i in range(6):
            put(8, i, bit[i])
        put(8, 7, bit[6])
        put(8, 8, bit[7])
        put(7, 8, bit[8])
        for i in range(9, 15):
            put(14 - i, 8, bit[i])
        for i in range(8):
            put(size - 1 - i, 8, bit[i])
        for i in range(8, 15):
            put(8, size - 15 + i, bit[i])
        put(8, size - 8, True)

    format_bits(0)  # for now: where they go is set aside
    i, right = 0, size - 1
    while right >= 1:
        if right == 6:
            right = 5
        for vertical in range(size):
            for j in range(2):
                x = right - j
                upward = (right + 1) & 2 == 0
                y = size - 1 - vertical if upward else vertical
                if not fixed[y][x] and i < len(stream) * 8:
                    grid[y][x] = (stream[i >> 3] >> (7 - (i & 7))) & 1 == 1
                    i += 1
        right -= 2

    best = None
    for mask, invert in enumerate(_MASKS):
        tried = [[grid[y][x] ^ (not fixed[y][x] and invert(x, y)) for x in range(size)] for y in range(size)]
        saved = grid[:]
        grid[:] = tried
        format_bits(mask)
        score = _penalty(grid)
        if best is None or score < best[0]:
            best = (score, [row[:] for row in grid])
        grid[:] = saved
    return best[1]


def png(text, scale=10):
    """The code as a black and white PNG picture, with its white margin."""
    squares = modules(text)
    side = (len(squares) + 2 * QUIET) * scale
    rows = []
    blank = b"\x00" + b"\xff" * side
    rows += [blank] * (QUIET * scale)
    for line in squares:
        row = b"\xff" * (QUIET * scale) + b"".join((b"\x00" if dark else b"\xff") * scale for dark in line)
        row = b"\x00" + row + b"\xff" * (QUIET * scale)
        rows += [row] * scale
    rows += [blank] * (QUIET * scale)

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)

    head = struct.pack(">IIBBBBB", side, side, 8, 0, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b"")
