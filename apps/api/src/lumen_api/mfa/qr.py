"""Minimal QR Code encoder (byte mode, error correction level L, versions 1 to 15).

Pure Python so enrollment needs no extra dependency and no third-party QR service ever sees
the TOTP secret. Output is rows of "0"/"1" without the quiet zone; the UI draws the modules.
"""

ECC_PER_BLOCK_L = (7, 10, 15, 20, 26, 18, 20, 24, 30, 18, 20, 24, 26, 30, 22)
BLOCKS_L = (1, 1, 1, 1, 1, 2, 2, 2, 2, 4, 4, 4, 4, 4, 6)
MAX_VERSION = len(BLOCKS_L)
FORMAT_L = 1
MAX_BYTES = 400


def _raw_modules(version: int) -> int:
    result = (16 * version + 128) * version + 64
    if version >= 2:
        count = version // 7 + 2
        result -= (25 * count - 10) * count - 55
        if version >= 7:
            result -= 36
    return result


def _data_codewords(version: int) -> int:
    return _raw_modules(version) // 8 - ECC_PER_BLOCK_L[version - 1] * BLOCKS_L[version - 1]


def _gf_multiply(x: int, y: int) -> int:
    result = 0
    for bit in range(7, -1, -1):
        result = (result << 1) ^ ((result >> 7) * 0x11D)
        result ^= ((y >> bit) & 1) * x
    return result


def _generator(degree: int) -> list[int]:
    coefficients = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for index in range(degree):
            coefficients[index] = _gf_multiply(coefficients[index], root)
            if index + 1 < degree:
                coefficients[index] ^= coefficients[index + 1]
        root = _gf_multiply(root, 2)
    return coefficients


def reed_solomon_remainder(data: list[int], degree: int) -> list[int]:
    generator = _generator(degree)
    result = [0] * degree
    for byte in data:
        factor = byte ^ result.pop(0)
        result.append(0)
        for index, coefficient in enumerate(generator):
            result[index] ^= _gf_multiply(coefficient, factor)
    return result


def _bits(value: int, length: int) -> list[int]:
    return [(value >> shift) & 1 for shift in range(length - 1, -1, -1)]


def _codewords(payload: bytes, version: int) -> list[int]:
    capacity = _data_codewords(version) * 8
    bits = _bits(0b0100, 4) + _bits(len(payload), 8 if version <= 9 else 16)
    for byte in payload:
        bits += _bits(byte, 8)
    bits += [0] * min(4, capacity - len(bits))
    bits += [0] * (-len(bits) % 8)
    pad = 0xEC
    while len(bits) < capacity:
        bits += _bits(pad, 8)
        pad ^= 0xEC ^ 0x11
    data = [int("".join(map(str, bits[i : i + 8])), 2) for i in range(0, len(bits), 8)]
    blocks_count = BLOCKS_L[version - 1]
    ecc_length = ECC_PER_BLOCK_L[version - 1]
    raw = _raw_modules(version) // 8
    short_blocks = blocks_count - raw % blocks_count
    short_length = raw // blocks_count
    blocks: list[list[int]] = []
    ecc_blocks: list[list[int]] = []
    offset = 0
    for index in range(blocks_count):
        length = short_length - ecc_length + (0 if index < short_blocks else 1)
        block = data[offset : offset + length]
        offset += length
        blocks.append(block)
        ecc_blocks.append(reed_solomon_remainder(block, ecc_length))
    result: list[int] = []
    for position in range(max(len(block) for block in blocks)):
        for block in blocks:
            if position < len(block):
                result.append(block[position])
    for position in range(ecc_length):
        for ecc in ecc_blocks:
            result.append(ecc[position])
    return result


class _Matrix:
    def __init__(self, version: int) -> None:
        self.version = version
        self.size = version * 4 + 17
        self.modules = [[False] * self.size for _ in range(self.size)]
        self.function = [[False] * self.size for _ in range(self.size)]
        self._draw_patterns()

    def _set(self, x: int, y: int, dark: bool) -> None:
        self.modules[y][x] = dark
        self.function[y][x] = True

    def _finder(self, cx: int, cy: int) -> None:
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                x, y = cx + dx, cy + dy
                if 0 <= x < self.size and 0 <= y < self.size:
                    distance = max(abs(dx), abs(dy))
                    self._set(x, y, distance not in (2, 4))

    def _alignment(self, cx: int, cy: int) -> None:
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                self._set(cx + dx, cy + dy, max(abs(dx), abs(dy)) != 1)

    def _alignment_positions(self) -> list[int]:
        if self.version == 1:
            return []
        count = self.version // 7 + 2
        step = (self.version * 4 + count * 2 + 1) // (count * 2 - 2) * 2
        return [6] + [self.size - 7 - index * step for index in range(count - 2, -1, -1)]

    def _draw_patterns(self) -> None:
        for index in range(self.size):
            self._set(6, index, index % 2 == 0)
            self._set(index, 6, index % 2 == 0)
        self._finder(3, 3)
        self._finder(self.size - 4, 3)
        self._finder(3, self.size - 4)
        positions = self._alignment_positions()
        last = len(positions) - 1
        for i, x in enumerate(positions):
            for j, y in enumerate(positions):
                if not ((i == 0 and j == 0) or (i == 0 and j == last) or (i == last and j == 0)):
                    self._alignment(x, y)
        self.draw_format(0)
        if self.version >= 7:
            remainder = self.version
            for _ in range(12):
                remainder = (remainder << 1) ^ ((remainder >> 11) * 0x1F25)
            bits = self.version << 12 | remainder
            for index in range(18):
                dark = bool((bits >> index) & 1)
                a, b = self.size - 11 + index % 3, index // 3
                self._set(a, b, dark)
                self._set(b, a, dark)

    def draw_format(self, mask: int) -> None:
        data = FORMAT_L << 3 | mask
        remainder = data
        for _ in range(10):
            remainder = (remainder << 1) ^ ((remainder >> 9) * 0x537)
        bits = (data << 10 | remainder) ^ 0x5412

        def bit(index: int) -> bool:
            return bool((bits >> index) & 1)

        for index in range(6):
            self._set(8, index, bit(index))
        self._set(8, 7, bit(6))
        self._set(8, 8, bit(7))
        self._set(7, 8, bit(8))
        for index in range(9, 15):
            self._set(14 - index, 8, bit(index))
        for index in range(8):
            self._set(self.size - 1 - index, 8, bit(index))
        for index in range(8, 15):
            self._set(8, self.size - 15 + index, bit(index))
        self._set(8, self.size - 8, True)

    def place(self, codewords: list[int]) -> None:
        index = 0
        total = len(codewords) * 8
        for column in range(self.size - 1, 0, -2):
            right = column - 1 if column <= 6 else column
            for vertical in range(self.size):
                for offset in range(2):
                    x = right - offset
                    upward = ((right + 1) & 2) == 0
                    y = self.size - 1 - vertical if upward else vertical
                    if not self.function[y][x] and index < total:
                        self.modules[y][x] = bool((codewords[index >> 3] >> (7 - (index & 7))) & 1)
                        index += 1

    def apply_mask(self, mask: int) -> None:
        for y in range(self.size):
            for x in range(self.size):
                if self.function[y][x]:
                    continue
                invert = (
                    (x + y) % 2 == 0,
                    y % 2 == 0,
                    x % 3 == 0,
                    (x + y) % 3 == 0,
                    (x // 3 + y // 2) % 2 == 0,
                    x * y % 2 + x * y % 3 == 0,
                    (x * y % 2 + x * y % 3) % 2 == 0,
                    ((x + y) % 2 + x * y % 3) % 2 == 0,
                )[mask]
                self.modules[y][x] ^= invert

    def penalty(self) -> int:
        size = self.size
        score = 0
        lines = ["".join("1" if cell else "0" for cell in row) for row in self.modules]
        lines += ["".join(lines[y][x] for y in range(size)) for x in range(size)]
        for line in lines:
            run = 1
            for index in range(1, size):
                if line[index] == line[index - 1]:
                    run += 1
                else:
                    score += run - 2 if run >= 5 else 0
                    run = 1
            score += run - 2 if run >= 5 else 0
            for pattern in ("10111010000", "00001011101"):
                start = line.find(pattern)
                while start != -1:
                    score += 40
                    start = line.find(pattern, start + 1)
        for y in range(size - 1):
            for x in range(size - 1):
                if (
                    self.modules[y][x]
                    == self.modules[y][x + 1]
                    == self.modules[y + 1][x]
                    == self.modules[y + 1][x + 1]
                ):
                    score += 3
        dark = sum(row.count(True) for row in self.modules)
        total = size * size
        score += ((abs(dark * 20 - total * 10) + total - 1) // total - 1) * 10
        return score


def encode(text: str, *, mask: int | None = None) -> list[str]:
    payload = text.encode("utf-8")
    if not 1 <= len(payload) <= MAX_BYTES:
        raise ValueError("QR payload bounds")
    version = next(
        (
            candidate
            for candidate in range(1, MAX_VERSION + 1)
            if len(payload) * 8 + 4 + (8 if candidate <= 9 else 16)
            <= _data_codewords(candidate) * 8
        ),
        None,
    )
    if version is None:
        raise ValueError("QR payload is too long")
    codewords = _codewords(payload, version)
    best: list[list[bool]] | None = None
    best_score = -1
    for candidate in range(8) if mask is None else (mask,):
        matrix = _Matrix(version)
        matrix.place(codewords)
        matrix.apply_mask(candidate)
        matrix.draw_format(candidate)
        score = matrix.penalty() if mask is None else 0
        if best is None or score < best_score:
            best, best_score = matrix.modules, score
    assert best is not None
    return ["".join("1" if cell else "0" for cell in row) for row in best]
