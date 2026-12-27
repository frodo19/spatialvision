"""H.264 video as a browser takes it, with the calls of hevc.Stream: not one picture decoded nor changed.

Its header is told anew here with its colours in full: said by none, a browser guesses them, and a curve that is not the
ordinary one would have it change the numbers for its display, as with HDR (see hevc.py).

Such a video may be made of fields: a picture's even lines, then its odd ones, each coded as a picture of its own. Two of
them go together to a browser, as what puts films in files does (joined()).
"""

from hevc import ORDINARY, POINTS, Unknown, _Bits, _plain, _safe, split, usual

SLICE, IDR, MESSAGE, SPS, PPS = 1, 5, 6, 7, 8
KEPT = {SLICE, IDR, MESSAGE, SPS, PPS}  # not the delimiters, what fills up, the second eye's pictures, Dolby Vision's
CHROMA = {100, 110, 122, 244, 44, 83, 86, 118, 128, 138, 139, 134, 135}  # the profiles that tell how the colours are kept
# Macroblocks that a decoder keeps at each level, for the pictures that wait for their turn
KEEPS = {9: 396, 10: 396, 11: 900, 12: 2376, 13: 2376, 20: 2376, 21: 4752, 22: 8100, 30: 8100, 31: 18000, 32: 20480, 40: 32768, 41: 32768,
         42: 34816, 50: 110400, 51: 184320, 52: 184320, 60: 696320, 61: 696320, 62: 696320}
WHOLE_AGAIN = b"\x06\x06\x01\xc4\x80"  # a message: the film can begin with this picture


# ---- its headers


def _se(b):
    value = b.ue()
    return (value + 1) // 2 if value & 1 else -(value // 2)


class Header:
    """What an SPS says that matters here (H.264, 7.3.2.1.1)."""

    def __init__(self, unit):
        b = _Bits(_plain(unit[1:]))
        self.profile, limits, self.level = b.u(8), b.u(8), b.u(8)
        self.number = b.ue()
        self.chroma, self.bits, bits = 1, 8, 8
        if self.profile in CHROMA:
            self.chroma = b.ue()
            if self.chroma == 3:
                b.u(1)
            self.bits, bits = 8 + b.ue(), 8 + b.ue()
            b.u(1)
            if b.u(1):
                self._lists(b, 12 if self.chroma == 3 else 8)
        self.frame_bits = b.ue() + 4  # of the number each picture has
        self.kind, self.order = b.ue(), 0  # how it is told in what order they are shown, and bits of that number
        if self.kind == 0:
            self.order = b.ue() + 4
        elif self.kind == 1:
            b.u(1)
            _se(b), _se(b)
            for _ in range(b.ue()):
                _se(b)
        b.ue()
        b.u(1)
        wide, high = b.ue() + 1, b.ue() + 1  # in macroblocks
        self.fields = not b.u(1)  # whether some pictures may be told as two fields
        high *= 1 + self.fields
        if self.fields:
            b.u(1)
        b.u(1)
        self.wide, self.high = 16 * wide, 16 * high
        if b.u(1):  # part of it only is shown
            across, down = 1 + (self.chroma in (1, 2)), (1 + (self.chroma == 1)) * (1 + self.fields)
            left, right, top, bottom = (b.ue() for _ in range(4))
            self.wide, self.high = self.wide - across * (left + right), self.high - down * (top + bottom)
        # Pictures that one may be decoded ahead of its turn: as told, else as many as a decoder may keep.
        late = 0 if self.kind == 2 or limits & 16 and self.profile in (44, 86, 100, 110, 122, 244) else min(16, KEEPS.get(self.level, 696320) // (wide * high))
        self.point, self.told, self.full = (1, 1), None, 0
        self.places = [b.at, None, None]  # the bits that say whether there is more to know, about the signal, about the colours
        if b.u(1):
            if b.u(1):
                kind = b.u(8)
                self.point = (b.u(16), b.u(16)) if kind == 255 else POINTS[kind] if kind < len(POINTS) else (1, 1)
            if b.u(1):
                b.u(1)
            self.places[1] = b.at
            if b.u(1):
                b.u(3)
                self.full = b.u(1)
                self.places[2] = b.at
                if b.u(1):
                    self.told = b.u(8), b.u(8), b.u(8)  # primaries, transfer, matrix
            if b.u(1):
                b.ue(), b.ue()
            if b.u(1):
                b.u(65)
            rates = [self._rates(b) for _ in range(2) if b.u(1)]
            b.u(2 if rates else 1)
            if b.u(1):
                b.u(1)
                b.ue(), b.ue(), b.ue(), b.ue()
                late = min(16, b.ue())
        self.late = late
        if self.chroma != 1:
            raise Unknown("H.264 with its colours in %s" % {0: "none", 2: "4:2:2", 3: "4:4:4"}.get(self.chroma, "an odd way"))
        if self.bits != 8 or bits != 8:
            raise Unknown("H.264 in %d bits" % max(self.bits, bits))
        self.colours = usual(self.told, self.wide, self.high)

    @staticmethod
    def _lists(b, count):
        for number in range(count):
            if b.u(1):
                last = after = 8
                for _ in range(16 if number < 6 else 64):
                    if after:
                        after = (last + _se(b)) % 256
                        last = after or last

    @staticmethod
    def _rates(b):
        count = b.ue() + 1
        b.u(8)
        for _ in range(count):
            b.ue(), b.ue(), b.u(1)
        b.u(20)
        return True


def ordinary(unit):
    """An SPS that tells its colours, and that its curve is the ordinary one."""
    header = Header(unit)
    primaries, matrix = header.colours
    if header.told == (primaries, ORDINARY, matrix):
        return unit
    colours, bits = 1 << 24 | primaries << 16 | ORDINARY << 8 | matrix, 25  # told, and each
    more, signal, own = header.places
    at, gone = own, 25 if header.told else 1
    if own is None:
        at, colours, bits = signal, 1 << 29 | 5 << 26 | colours, 30  # told, no kind of video, not from 0 to the last
    if signal is None:
        at, colours, bits = more, 1 << 38 | colours << 6, 39  # told, neither its points nor what is cut off; and nothing further
    data = _plain(unit[1:]).rstrip(b"\0")
    whole, size = int.from_bytes(data, "big"), 8 * len(data)
    rest = size - at - gone
    whole = (whole >> size - at << bits | colours) << rest | whole & (1 << rest) - 1
    size += bits - gone
    spare = -size % 8
    return unit[:1] + _safe((whole << spare).to_bytes((size + spare) // 8, "big"))


# ---- its pictures


def _begins(data):
    """Whether a message says that the film can begin with its picture, all right from there on (H.264, D.2.8)."""
    data, at = _plain(data), 1
    while at + 2 < len(data):
        kind = size = 0
        while data[at] == 255 and at + 1 < len(data):
            kind, at = kind + 255, at + 1
        kind, at = kind + data[at], at + 1
        while at + 1 < len(data) and data[at] == 255:
            size, at = size + 255, at + 1
        if at + 1 >= len(data):
            return False
        size, at = size + data[at], at + 1
        if kind == 6:
            return data[at] >= 0x80  # no picture more until all is right
        at += size
    return False


class Stream:
    """The video's headers, and each of its pictures made fit for a browser."""

    KIND, ENTRY, BOX = "avc", b"avc1", b"avcC"  # its name here, and those an MP4 has for it and for its headers
    TURNS = 2  # by how much the number that tells a picture's turn grows from one to the next: one for each field

    def __init__(self, private=b""):
        """`private`: what a file keeps of them, an "avcC"; nothing where they come with the pictures only (learn())."""
        self.header, self._made, self._known = None, {}, {}
        self._units = {SPS: [], PPS: []}
        self.size, at = 4, 6  # bytes that tell how long a unit is
        if not private:
            return
        if len(private) < 7 or private[0] != 1:
            raise Unknown("no headers of its own")
        self.size = (private[4] & 3) + 1
        for kind, count in ((SPS, private[5] & 31), (PPS, None)):
            if count is None:
                count, at = private[at] if at < len(private) else 0, at + 1
            for _ in range(count):
                size = int.from_bytes(private[at : at + 2], "big")
                unit = bytes(private[at + 2 : at + 2 + size])
                if unit and unit[0] & 31 == kind:
                    self._units[kind].append(unit)
                at += 2 + size
        if self._units[SPS]:
            self.header = Header(self._units[SPS][0])

    def learn(self, picture):
        """Take the headers from a picture that has them, where the file keeps none; whether they are known now."""
        for unit in split(picture, self.size):
            kind = unit[0] & 31
            if kind in self._units and unit not in self._units[kind]:
                self._units[kind].append(bytes(unit))
        if self._units[SPS] and self.header is None:
            self.header = Header(self._units[SPS][0])
        return self.header is not None

    @property
    def codec(self):
        """As a browser is asked whether it can play it (RFC 6381)."""
        return "avc1.%s" % self._units[SPS][0][1:4].hex().upper()

    @property
    def colours(self):
        """(primaries, matrix, whether the numbers go from 0 to the last), as they are told."""
        return self.header.colours + (self.header.full,)

    def box(self):
        """The "avcC" of what is given."""
        sets = [[self._ordinary(unit) for unit in self._units[SPS]], self._units[PPS]]
        told = [b"".join(len(unit).to_bytes(2, "big") + unit for unit in units) for units in sets]
        out = b"\1" + sets[0][0][1:4] + bytes((0xFF, 0xE0 | len(sets[0]))) + told[0] + bytes((len(sets[1]),)) + told[1]
        return out + (b"\xfd\xf8\xf8\0" if self.header.profile in (100, 110, 122, 244) else b"")

    def _ordinary(self, unit):
        if unit not in self._made:
            self._made[bytes(unit)] = ordinary(bytes(unit))
        return self._made[unit]

    def picture(self, data, anew=False):
        """(whether the film can begin with it, whether it is left out after such a beginning, being shown before it: None
        where only their times tell; the picture without what a browser has no use for, nothing if there is none). `anew`:
        it does not go on from what was before."""
        kept, slices, first, headers, plain = [], 0, False, False, True
        for unit in split(data, self.size):
            kind = unit[0] & 31
            if kind not in KEPT:
                continue
            if kind == IDR:
                slices, first = slices + 1, True
            elif kind == SLICE:
                slices, plain = slices + 1, plain and _intra(unit)
            elif kind == MESSAGE:
                first = first or _begins(unit)
            elif kind == SPS:
                headers, unit = True, self._ordinary(bytes(unit))
            kept.append(len(unit).to_bytes(4, "big"))
            kept.append(unit)
        if not slices:
            return False, True, b""
        if not first and headers and plain:  # as good as said: it needs no other, and the headers come again with it
            first = True
            kept[:0] = [len(WHOLE_AGAIN).to_bytes(4, "big"), WHOLE_AGAIN]
        return first, None, b"".join(kept)

    # ---- fields, and turns

    def _place(self, unit):
        """(its number, whether a field, whether the one of the odd lines) of the picture that a slice is of; then what
        follows that in the slice."""
        b = _Bits(_plain(unit[1:24]))
        b.ue(), b.ue(), b.ue()
        number = b.u(self.header.frame_bits)
        field = self.header.fields and b.u(1)
        return (number, field, field and b.u(1)), b

    def turn(self, data):
        """(the number that tells its turn to be shown, after how many it starts again, whether that one is counted anew from
        this picture on), None where there is none: they are shown as they come."""
        for unit in split(data, self.size):
            if unit[0] & 31 in (SLICE, IDR) and self.header.kind == 0:
                b, anew = self._place(unit)[1], unit[0] & 31 == IDR
                if anew:
                    b.ue()
                return b.u(self.header.order), 1 << self.header.order, anew
        return None

    def _alone(self, data):
        """The number and the lines of a field that comes without the other, None for a whole picture."""
        seen = None
        for unit in split(data, self.size):
            if unit[0] & 31 in (SLICE, IDR):
                place = self._place(unit)[0]
                if not place[1] or seen and seen != place:
                    return None
                seen = place
        return seen

    def joined(self, pictures):
        """`pictures`, (when, bytes), those told as two fields one after the other made one."""
        if not self.header.fields:
            yield from pictures
            return
        held = None
        for when, data in pictures:
            field = data and self._alone(data)
            if held:
                if field and field[0] == held[0][0] and field[2] != held[0][2]:
                    yield held[1], held[2] + data
                    held = None
                    continue
                yield held[1:]
                held = None
            if field:
                held = field, when, data
            else:
                yield when, data
        if held:
            yield held[1:]


def _intra(unit):
    """Whether a slice needs no other picture."""
    b = _Bits(bytes(unit[1:9]))
    b.ue()
    return b.ue() % 5 in (2, 4)
