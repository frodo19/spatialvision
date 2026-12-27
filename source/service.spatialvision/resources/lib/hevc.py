"""HEVC video as a browser takes it: put in an MP4 in pieces, not one picture decoded nor changed.

A browser that plays such a video gives its pictures as red, green and blue meant for its display: made from HDR,
they would have lost their light. What tells it that they are HDR is one number in the stream's own header (its
"transfer"): said to be the ordinary curve, the numbers come out as the film has them, and the page works out the
nits itself (picture.js). Dolby Vision's second layer and its instructions are left out, as what plays HDR10 does, but
kept beside the picture (Picture): the page can put the two layers together (layers.js).

H.264 has a Stream of its own (avc.py), with the same calls as the one here.
"""

import struct
from fractions import Fraction

VPS, SPS, PPS = 32, 33, 34
LEFT_OUT = {35, 38, 39, 40, 62, 63}  # delimiters, filling, messages, and what is Dolby Vision's
TOLD, SECOND = 62, 63  # that: its instructions, and its second layer, whose units have two more bytes before them
FIRST, LAST = 16, 21  # pictures that need no other
SKIPPED = (8, 9)  # those that go with one before the first
CLEAN, BROKEN = 21, 16  # one of the first may go on from what was before, or not at all
ORDINARY = 1  # BT.709's curve
POINTS = ((1, 1), (1, 1), (12, 11), (10, 11), (16, 11), (40, 33), (24, 11), (20, 11), (32, 11), (80, 33), (18, 11), (15, 11), (64, 33), (160, 99),
          (4, 3), (3, 2), (2, 1))  # the shapes of a picture's points that have a number
RATES = [Fraction(n, d) for n, d in ((24000, 1001), (24, 1), (25, 1), (30000, 1001), (30, 1), (48000, 1001), (48, 1), (50, 1), (60000, 1001), (60, 1))]


class Unknown(Exception):
    """Not a video that can be given that way."""


# ---- its header


def _plain(data):
    """Without the bytes put in between, so that nothing looks like a start."""
    parts = data.split(b"\0\0\3")
    out = parts[0]
    for part in parts[1:]:
        out += b"\0\0" + part
    return out


def _safe(data):
    out, zeros = bytearray(), 0
    for value in data:
        if zeros >= 2 and value <= 3:
            out.append(3)
            zeros = 0
        out.append(value)
        zeros = zeros + 1 if value == 0 else 0
    return bytes(out)


class _Bits:
    def __init__(self, data):
        self._all, self._left, self.at = int.from_bytes(data, "big"), 8 * len(data), 0

    def u(self, count):
        self.at += count
        if self.at > self._left:
            raise Unknown("the header is cut short")
        return self._all >> (self._left - self.at) & ((1 << count) - 1)

    def ue(self):
        zeros = 0
        while not self.u(1):
            zeros += 1
            if zeros > 32:
                raise Unknown("the header cannot be read")
        return (1 << zeros) - 1 + (self.u(zeros) if zeros else 0)


def usual(told, wide, high):
    """(primaries, matrix) of a video that tells `told`, (primaries, transfer, matrix) or None. What tells none is taken for
    what it is nearly always, as Kodi does: BT.709 for high definition, BT.601 for less."""
    guess = (1, 1) if wide > 1024 or high >= 600 else (6, 6) if high in (240, 480, 486) else (5, 5)
    return tuple(guess[k] if told is None or told[2 * k] in (0, 2, 3) else told[2 * k] for k in (0, 1))


class Header:
    """What an SPS says that matters here (H.265, 7.3.2.2)."""

    def __init__(self, unit):
        b = _Bits(_plain(unit[2:]))
        b.u(4)
        layers = b.u(3)
        b.u(1)
        self.level = b.at  # where the profile, the tier and the level are: 12 bytes
        self.fields = False  # each picture is whole, never one half of the lines after the other
        b.u(96)
        told = [(b.u(1), b.u(1)) for _ in range(layers)]
        if layers:
            b.u(2 * (8 - layers))
        for profile, level in told:
            b.u(88 * profile + 8 * level)
        b.ue()
        self.chroma = b.ue()
        if self.chroma == 3:
            b.u(1)
        self.wide, self.high = b.ue(), b.ue()
        if b.u(1):  # part of it only is shown
            left, right, top, bottom = (2 * b.ue() for _ in range(4))
            self.wide, self.high = self.wide - left - right, self.high - top - bottom
        self.bits, self.chroma_bits = 8 + b.ue(), 8 + b.ue()
        self.order = order = b.ue() + 4  # bits of the number that tells in what order the pictures are shown
        self.late = 0  # pictures that one may be decoded ahead of its turn
        for _ in range(layers + 1 if b.u(1) else 1):
            b.ue()
            self.late = max(self.late, b.ue())
            b.ue()
        for _ in range(6):
            b.ue()
        if b.u(1) and b.u(1):
            self._lists(b)
        b.u(2)
        if b.u(1):
            b.u(8)
            b.ue(), b.ue(), b.u(1)
        self._sets(b, b.ue())
        if b.u(1):
            for _ in range(b.ue()):
                b.u(order + 1)
        b.u(2)
        self.colours = self.transfer = None  # (primaries, transfer, matrix), and the bit the second begins at
        self.point, self.full = (1, 1), 0  # how wide and high a point is; whether the numbers go from 0 to the last
        if b.u(1):
            if b.u(1):
                kind = b.u(8)
                self.point = (b.u(16), b.u(16)) if kind == 255 else POINTS[kind] if kind < len(POINTS) else (1, 1)
            if b.u(1):
                b.u(1)
            if b.u(1):
                b.u(3)
                self.full = b.u(1)
                if b.u(1):
                    primaries = b.u(8)
                    self.transfer = b.at
                    self.colours = primaries, b.u(8), b.u(8)
            if b.u(1):
                b.ue(), b.ue()
            b.u(1)
            if b.u(1):
                raise Unknown("HEVC in fields")  # a browser would show each, half as high

    @staticmethod
    def _lists(b):
        for size in range(4):
            for _ in range(0, 6, 3 if size == 3 else 1):
                if not b.u(1):
                    b.ue()
                    continue
                for _ in range(min(64, 1 << (4 + 2 * size)) + (size > 1)):
                    b.ue()

    @staticmethod
    def _sets(b, count):
        known = []
        for number in range(count):
            if number and b.u(1):
                b.u(1)
                b.ue()
                known.append(sum(b.u(1) or b.u(1) for _ in range(known[-1] + 1)))
                continue
            some = b.ue() + b.ue()
            for _ in range(some):
                b.ue()
                b.u(1)
            known.append(some)


def ordinary(unit):
    """An SPS that says its curve is the ordinary one."""
    header = Header(unit)
    primaries, matrix = usual(header.colours, header.wide, header.high)
    if header.transfer is None or header.colours == (primaries, ORDINARY, matrix):
        return unit
    data = _plain(unit[2:])
    whole, shift = int.from_bytes(data, "big"), 8 * len(data) - header.transfer - 16
    whole = whole & ~(0xFFFFFF << shift) | (primaries << 16 | ORDINARY << 8 | matrix) << shift
    return unit[:2] + _safe(whole.to_bytes(len(data), "big"))


# ---- its pictures


def split(data, size=4):
    """The units of a picture, each told by its length on that many bytes."""
    at, end = 0, len(data)
    while at + size < end:
        after = at + size + int.from_bytes(data[at : at + size], "big")
        if after > end:
            break
        yield data[at + size : after]
        at = after


class Picture(bytes):
    """One made fit for a browser, with what Dolby Vision has `beside` it: its second layer's, as Stream.picture() tells one, or
    None, and its instructions."""

    beside = None


class Stream:
    """The video's headers, and each of its pictures made fit for a browser."""

    KIND, ENTRY, BOX = "hevc", b"hvc1", b"hvcC"  # its name here, and those an MP4 has for it and for its headers
    TURNS = 1  # by how much the number that tells a picture's turn grows from one to the next

    def __init__(self, private=b""):
        """`private`: what a file keeps of them, an "hvcC"; nothing where they come with the pictures only (learn())."""
        self.header, self._made, self._second = None, {}, None
        self._units = {VPS: [], SPS: [], PPS: []}
        self.size, self._rest, self._told, at = 4, 15, b"", 23  # bytes that tell how long a unit is, and what the "hvcC" begins with
        if not private:
            return
        if len(private) < 23 or private[0] != 1:
            raise Unknown("no headers of its own")
        self.size, self._rest = (private[21] & 3) + 1, private[21]
        self._told = bytes(private[1:21])
        for _ in range(private[22]):
            kind, count = private[at] & 63, int.from_bytes(private[at + 1 : at + 3], "big")
            at += 3
            for _ in range(count):
                size = int.from_bytes(private[at : at + 2], "big")
                if kind in self._units and not private[at + 2] & 1 and not private[at + 3] >> 3:  # the first layer's
                    self._units[kind].append(bytes(private[at + 2 : at + 2 + size]))
                at += 2 + size
        if self._units[SPS]:
            self._know()

    def _know(self):
        first = self._units[SPS][0]
        self.header = header = Header(first)
        if not self._told:  # the profile and the level, then how its points are told
            self._told = _plain(first[2:])[1:13] + bytes((0xF0, 0, 0xFC, 0xFC | header.chroma, 0xF8 | header.bits - 8, 0xF8 | header.chroma_bits - 8, 0, 0))

    def learn(self, picture):
        """Take the headers from a picture that has them, where the file keeps none; whether they are known now."""
        for unit in split(picture, self.size):
            kind = unit[0] >> 1 & 63
            if kind in self._units and not unit[0] & 1 and not unit[1] >> 3 and unit not in self._units[kind]:
                self._units[kind].append(bytes(unit))
        if self._units[SPS] and self.header is None:
            self._know()
        return self.header is not None

    @property
    def colours(self):
        """(primaries, matrix, whether the numbers go from 0 to the last), as they are told."""
        header = self.header
        return usual(header.colours, header.wide, header.high) + (header.full,)

    @property
    def codec(self):
        """As a browser is asked whether it can play it (ISO 14496-15, annex E)."""
        first, fits = self._told[0], int.from_bytes(self._told[1:5], "big")
        backwards = int("{:032b}".format(fits)[::-1], 2)
        rest = self._told[5:11].rstrip(b"\0")
        return "hvc1.%s%d.%X.%s%d%s" % (("", "A", "B", "C")[first >> 6], first & 31, backwards, "H" if first & 32 else "L", self._told[11],
                                        "".join(".%X" % value for value in rest))

    def box(self):
        """The "hvcC" of what is given."""
        out = b"\1" + self._told + bytes((self._rest | 3, len(self._units)))
        for kind, units in self._units.items():
            out += struct.pack(">BH", 0x80 | kind, len(units))
            for unit in units:
                unit = self._ordinary(unit) if kind == SPS else unit
                out += struct.pack(">H", len(unit)) + unit
        return out

    def _ordinary(self, unit):
        if unit not in self._made:
            self._made[bytes(unit)] = ordinary(bytes(unit))
        return self._made[unit]

    def picture(self, data, anew=False):
        """(whether the film can begin with it, whether it is left out after such a beginning, being shown before it: None
        where only their times tell; the picture without what a browser has no use for, nothing if there is none). `anew`:
        it does not go on from what was before."""
        kept, slices, second, told = [], None, [], b""
        for unit in split(data, self.size):
            if len(unit) < 3:
                continue
            kind = unit[0] >> 1 & 63
            if kind == SECOND:
                second += struct.pack(">I", len(unit) - 2), unit[2:]
            elif kind == TOLD:
                told = bytes(unit)
            if kind in LEFT_OUT or unit[0] & 1 or unit[1] >> 3:  # nor another layer's
                continue
            if kind == SPS:
                unit = self._ordinary(bytes(unit))
            elif kind < 32:
                slices = kind if slices is None else slices
                if anew and kind == CLEAN:  # told as one that ends all that was before, else the decoder counts on from there
                    unit = bytes((BROKEN << 1 | unit[0] & 1,)) + unit[1:]
            kept.append(struct.pack(">I", len(unit)))
            kept.append(unit)
        if slices is None:
            return False, True, b""
        made = b"".join(kept)
        if told:
            self._second = self._second or Stream()
            made = Picture(made)
            made.beside = self._second.picture(b"".join(second), anew) if second else None, told
        return FIRST <= slices <= LAST, slices in SKIPPED, made

    @staticmethod
    def joined(pictures):
        """avc.Stream's: each is whole here."""
        return pictures

    def turn(self, data):
        """(the number that tells its turn to be shown, after how many it starts again, whether that one is counted anew from
        this picture on), None where that cannot be told."""
        for unit in split(data, self.size):
            kind = unit[0] >> 1 & 63
            if kind < 32 and unit[2] & 0x80:
                b = _Bits(_plain(unit[2:26]))
                b.u(1 + (16 <= kind <= 23))
                number, rest = b.ue(), None
                for told in self._units[PPS]:
                    p = _Bits(_plain(told[2:12]))
                    if p.ue() == number:
                        p.ue(), p.u(1)
                        rest = p.u(1), p.u(3)
                if rest is None:
                    return None
                b.u(rest[1])
                b.ue()
                b.u(rest[0])
                anew = kind in (19, 20)
                return 0 if anew else b.u(self.header.order), 1 << self.header.order, anew
        return None


# ---- the MP4


def _box(name, *parts):
    size = 8 + sum(map(len, parts))
    return b"".join((struct.pack(">I4s", size, name),) + parts)


def _full(name, version, flags, *parts):
    return _box(name, struct.pack(">I", version << 24 | flags), *parts)


_AS_IT_IS = struct.pack(">9I", 0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000)


def beginning(stream, scale):
    """What an MP4 in pieces starts with: one video, `scale` steps of time a second."""
    wide, high = stream.header.wide, stream.header.high
    primaries, matrix, full = stream.colours
    points = _box(b"pasp", struct.pack(">II", *stream.header.point)) if 0 not in stream.header.point and stream.header.point != (1, 1) else b""
    entry = _box(stream.ENTRY, bytes(6), struct.pack(">H", 1), bytes(16), struct.pack(">HHIIIH", wide, high, 0x480000, 0x480000, 0, 1), bytes(32),
                 struct.pack(">Hh", 24, -1), _box(stream.BOX, stream.box()),
                 _box(b"colr", b"nclx", struct.pack(">HHHB", primaries, ORDINARY, matrix, 0x80 * full)), points)
    table = _box(b"stbl", _full(b"stsd", 0, 0, struct.pack(">I", 1), entry), _full(b"stts", 0, 0, bytes(4)), _full(b"stsc", 0, 0, bytes(4)),
                 _full(b"stsz", 0, 0, bytes(8)), _full(b"stco", 0, 0, bytes(4)))
    media = _box(b"mdia", _full(b"mdhd", 0, 0, struct.pack(">IIIIHH", 0, 0, scale, 0, 0x55C4, 0)), _full(b"hdlr", 0, 0, bytes(4), b"vide", bytes(12), b"video\0"),
                 _box(b"minf", _full(b"vmhd", 0, 1, bytes(8)), _box(b"dinf", _full(b"dref", 0, 0, struct.pack(">I", 1), _full(b"url ", 0, 1))), table))
    track = _box(b"trak", _full(b"tkhd", 0, 3, struct.pack(">IIIII", 0, 0, 1, 0, 0), bytes(16), _AS_IT_IS, struct.pack(">II", wide << 16, high << 16)), media)
    movie = _full(b"mvhd", 0, 0, struct.pack(">IIIIIH", 0, 0, scale, 0, 0x10000, 0x100), bytes(10), _AS_IT_IS, bytes(24), struct.pack(">I", 2))
    more = _box(b"mvex", _full(b"trex", 0, 0, struct.pack(">IIIII", 1, 1, 0, 0, 0)))
    return _box(b"ftyp", b"iso6", struct.pack(">I", 1), b"iso6msdh" + stream.ENTRY) + _box(b"moov", movie, track, more)


def piece(number, since, pictures, each):
    """A piece of it: `pictures` [(how much later than decoded it is shown, whether it needs no other, its bytes)], the
    first decoded at `since`, `each` apart."""
    rows = b"".join(struct.pack(">IIi", len(data), 0x02000000 if key else 0x01010000, later) for later, key, data in pictures)
    size = 8 + 16 + 8 + 20 + 20 + 20 + len(rows)  # of the "moof"
    run = _full(b"trun", 1, 0xE01, struct.pack(">Ii", len(pictures), size + 8), rows)
    where = _full(b"tfhd", 0, 0x020008, struct.pack(">II", 1, each)), _full(b"tfdt", 1, 0, struct.pack(">Q", since))
    moof = _box(b"moof", _full(b"mfhd", 0, 0, struct.pack(">I", number)), _box(b"traf", *where, run))
    assert len(moof) == size
    data = [data for _, _, data in pictures]
    return b"".join([moof, struct.pack(">I4s", 8 + sum(map(len, data)), b"mdat")] + data)


def rate(each):
    """(steps of time a second, how many a picture lasts) of pictures so many seconds apart."""
    near = min(RATES, key=lambda one: abs(float(1 / one) - each))
    if abs(float(1 / near) - each) < 0.0004:
        many = 1 if near.denominator == 1001 else 1000
        return near.numerator * many, near.denominator * many
    return 90000, max(1, round(each * 90000))
