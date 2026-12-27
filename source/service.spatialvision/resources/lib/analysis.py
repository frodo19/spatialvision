"""What is measured of a picture of the video (capture.py): its light in nits, and how far its colours go.

Each point comes as three numbers from 0 to 255: red, green and blue as the video tells them, on its own
curve. In HDR10 and Dolby Vision that is PQ: each number is a brightness in nits, whatever the display. In
HLG and in standard video it is a part of the display's own: told here as for one of 1000 nits, and of 100.

There is no numpy on the box, and a picture has 83 000 points, or 518 000 when the box's own libraries measure it
(filters.py): nothing here goes through them one by one in Python. A table for each channel (bytes.translate), additions of whole pictures at once (two bytes a point,
the picture taken as one long number) and tables looked up by map() do it, in some milliseconds each.

Only the sums are here: scopes.py draws with them. The web page does the same sums itself (picture.js).
"""

import functools
import itertools
import math
import struct
from collections import Counter
from fractions import Fraction

M1, M2, C1, C2, C3 = 0.1593017578125, 78.84375, 0.8359375, 18.8515625, 18.6875  # SMPTE ST 2084
MOST = 10000.0  # nits: the most HDR can tell
SPACES = ("Rec.709", "P3", "Rec.2020")
# Light in Rec.2020's red, green and blue, told in the others': below 0, a colour is beyond that space.
TO_709 = (1.6605, -0.5876, -0.0728, -0.1246, 1.1329, -0.0083, -0.0182, -0.1006, 1.1187)
TO_P3 = (1.3435, -0.2822, -0.0613, -0.0653, 1.0758, -0.0105, 0.0028, -0.0196, 1.0168)
FROM_709 = (0.6274, 0.3293, 0.0433, 0.0691, 0.9195, 0.0114, 0.0164, 0.0880, 0.8956)
XYZ = (0.6370, 0.1446, 0.1689, 0.2627, 0.6780, 0.0593, 0.0, 0.0281, 1.0610)
LUMA = (0.2627, 0.6780, 0.0593)
BEYOND = 0.012  # parts of the strongest by which one has to be below 0: less is the 8 bits' doing
DARK = 0.3  # nits below which a point's colour is not told: there, it is mostly the 8 bits' doing
# (parts of red and blue in the brightness): what the colours of a video are told with.
COEFFICIENTS = {"601": (0.299, 0.114), "709": (0.2126, 0.0722), "2020": (0.2627, 0.0593)}

# The heat map: nits, colour. The first is for that much or less, the last for that much or more.
SCALE = ((0.05, (8, 8, 30)), (1, (30, 50, 160)), (10, (0, 150, 190)), (50, (20, 170, 70)), (100, (150, 200, 40)),
         (203, (250, 220, 40)), (400, (250, 150, 20)), (1000, (230, 40, 30)), (4000, (255, 190, 230)),
         (10000, (255, 255, 255)))
# On the PQ curve: what is no light at all, in black. A film's black bars are not all of one black: what they hold of the
# coding's own noise goes up to there, more so beside the picture (measured in a dozen of films). Under 0.015 nits, no
# display shows a thing. From there to the scale's first colour it goes up evenly.
NOTHING = 0.025
BEYOND_709, BEYOND_P3 = (203, 132, 22), (232, 72, 200)  # « Couleurs étendues »


def from_pq(value):
    """Nits of a number from 0 to 1 on the PQ curve."""
    p = max(value, 0.0) ** (1 / M2)
    return 10000 * (max(p - C1, 0) / (C2 - C3 * p)) ** (1 / M1)


def to_pq(nits):
    p = (max(nits, 0.0) / 10000) ** M1
    return ((C1 + C2 * p) / (1 + C3 * p)) ** M2


def _from_hlg(value):
    """The scene's light, 1 at the most (BT.2100)."""
    if value <= 0.5:
        return value * value / 3
    return (math.exp((value - 0.55991073) / 0.17883277) + 0.28466892) / 12


def _to_hlg(light):
    return math.sqrt(3 * light) if light <= 1 / 12 else 0.17883277 * math.log(12 * light - 0.28466892) + 0.55991073


# kind of video: (light of a number from 0 to 1, what the brightness is raised to once it is the display's, whether
# its colours are Rec.2020's). HLG's 1.2 is the standard's for a display of 1000 nits.
KINDS = {
    "pq": (from_pq, 1.0, True),
    "hlg": (lambda value: 1000 * _from_hlg(value), 1.2, True),
    "sdr": (lambda value: 100 * value ** 2.4, 1.0, False),
}


def by(m, r, g, b):
    return m[0] * r + m[1] * g + m[2] * b, m[3] * r + m[4] * g + m[5] * b, m[6] * r + m[7] * g + m[8] * b


def lit(code):
    """How far that is, on the PQ curve, from no light at all to the scale's first colour: 0 to 1."""
    return min(1.0, max(0.0, (code - NOTHING) / (to_pq(SCALE[0][0]) - NOTHING)))


def ink(nits):
    """The heat map's colour of that much light: red, green and blue, 255 at the most, with all that is between two numbers."""
    if nits <= SCALE[0][0]:
        return tuple(value * lit(to_pq(nits)) for value in SCALE[0][1])
    for (a, low), (b, high) in zip(SCALE, SCALE[1:]):
        if nits <= b:
            t = math.log(nits / a) / math.log(b / a)
            return tuple(c + (d - c) * t for c, d in zip(low, high))
    return SCALE[-1][1]


def heat(nits):
    """That one as a picture has it."""
    return tuple(map(round, ink(nits)))


def _to_rgb(matrix):
    """Red, green and blue of one brightness and two differences, by that standard: 9 numbers."""
    kr, kb = COEFFICIENTS[matrix]
    kg = 1 - kr - kb
    return (1, 0, 2 * (1 - kr), 1, -2 * kb * (1 - kb) / kg, -2 * kr * (1 - kr) / kg, 1, 2 * (1 - kb), 0)


def from_own(made_with):
    """What makes red, green and blue of a video's own numbers, from 0 to 1, black at 16 and white at 235, as the chip does it
    by that standard: 9 numbers, once 16, 128 and 128 are taken away."""
    m, wider = _to_rgb(made_with), (255 / 219, 255 / 224, 255 / 224)
    return tuple(m[3 * row + column] * wider[column] for row in range(3) for column in range(3))


def _inverse(m):
    a, b, c, d, e, f, g, h, i = m
    t = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    return tuple(v / t for v in (e * i - f * h, c * h - b * i, b * f - c * e, f * g - d * i, a * i - c * g, c * d - a * f,
                                 d * h - e * g, b * g - a * h, a * e - b * d))


def fix(made_with, kind, own=False):
    """What sets the copy's colours right, 9 numbers, or None if they are: the chip made red, green and
    blue by the standard `made_with`, the video has its own. `own`: that was done with the video's own numbers, black at
    16 and white at 235, as if they went from 0 to 255: a tenth one is then to be added to each."""
    if made_with is None:  # exact red, green and blue of the video's numbers (capture.LIVE): nothing to set right
        return None
    right = "2020" if KINDS[kind][2] else "709"
    good, undo = _to_rgb(right), _inverse(_to_rgb(made_with))
    if own:
        wider = 255 / 219, 255 / 224, 255 / 224
        return (*(sum(good[3 * row + k] * wider[k] * undo[3 * k + column] for k in range(3)) for row in range(3) for column in range(3)), -16 / 219)
    if made_with == right:
        return None
    return tuple(sum(good[3 * row + k] * undo[3 * k + column] for k in range(3)) for row in range(3) for column in range(3))


# ---- whole pictures at once


def _pair(values):
    """A table of 256 numbers from 0 to 65535, as two tables of bytes: the low ones, the high ones."""
    whole = [min(65535, max(0, round(value))) for value in values]
    return bytes(value & 255 for value in whole), bytes(value >> 8 for value in whole)


def _added(count, *channels):
    """The sum, point by point, of (channel, its table as _pair() made it): two bytes a point. The sums
    never go over 65535, or they would spill into the next point: whoever makes the tables sees to it."""
    total = 0
    for channel, (low, high) in channels:
        both = bytearray(2 * count)
        both[0::2], both[1::2] = channel.translate(low), channel.translate(high)
        total += int.from_bytes(both, "little")
    return memoryview(total.to_bytes(2 * count, "little")).cast("H")


class _Cut:
    """What _added() gave of a number told in 128ths of a step, 128 steps up: the number itself, 0 to 255, what is
    below or over cut off. Whole pictures at once too: a look-up of each point takes seven times as long."""

    def __init__(self):
        each = [2 * high - 128 for high in range(256)]  # the number but its last bit, which the low byte has
        self._most = bytes(min(255, max(0, number)) for number in each)
        self._inside = bytes(1 if 0 <= number < 256 else 0 for number in each)
        self._last = bytes(low >> 7 for low in range(256))

    def __call__(self, values):
        both = values.tobytes()
        low, high = both[0::2], both[1::2]
        last = int.from_bytes(low.translate(self._last), "little") & int.from_bytes(high.translate(self._inside), "little")
        return (int.from_bytes(high.translate(self._most), "little") + last).to_bytes(len(high), "little")


def _looked_up(table, values):
    return bytes(map(table.__getitem__, values))


def _together(one, other):
    """Two pictures of bytes added, point by point (never over 255)."""
    return (int.from_bytes(one, "little") + int.from_bytes(other, "little")).to_bytes(len(one), "little")


class Tables:
    """What does not change from one picture to the next, for a kind of video (KINDS) and the copy's matrix."""

    FINE, TURN = 120.0, 25.0  # nits counted apart, finely; from where on the others are taken
    LEVELS = 255  # steps of the heat map: those of the brightness, but the last one, for the black bars
    GREYS = 80  # and of brightness in « Couleurs étendues »
    OCTAVE = 24.0  # steps for twice the light, where colours are told by how much red and blue there is for the green

    def __init__(self, kind="pq", matrix=None):
        self.kind, self.made_with = kind if kind in KINDS else "pq", matrix or "709"
        curve, power, wide = KINDS[self.kind]
        self.power, self.wide = power, wide
        self.nits = [curve(code / 255) for code in range(256)]  # of each number, before `power`
        self.told = [self._shown(value) for value in self.nits]  # and after, for a grey
        self.right = fix(matrix, self.kind) if matrix else None
        if self.right:
            # In 128ths of a step, 128 steps up: what is below 0 or over 255 is cut off after.
            self._fixes = [[_pair(self.right[3 * row + k] * code * 128 + shift for code in range(256))
                            for k, shift in self._shifts(row)] for row in range(3)]
            self._cut = _Cut()
        luma = LUMA if wide else (XYZ_709[3], XYZ_709[4], XYZ_709[5])
        # The brightness of a point, told as its step on the PQ curve, 0 to 255: as fine as the video's own. Two
        # bytes cannot count from nothing to 10000 nits as finely: up to FINE nits they are counted apart, and what
        # is over that is added.
        most = max(self.nits)
        fine, whole = 65000 / self.FINE, 65000 / most
        self._dark = [_pair(min(part * value, self.FINE / 3) * fine for value in self.nits) for part in luma]
        self._light = [_pair(part * value * whole for value in self.nits) for part in luma]
        step = lambda nits: min(255, int(to_pq(self._shown(nits)) * 255 + 0.5))  # noqa: E731
        least = step(self.TURN)
        self._steps_dark = bytes(min(least, step(value / fine)) for value in range(65536))
        self._steps_light = bytes(max(0, step(value / whole) - least) for value in range(65536))
        each = [from_pq(code / 255) for code in range(256)]
        self._levels = bytes(min(self.LEVELS - 1, code) for code in range(256))
        # The picture's own brightness, in grey: as the page's « Image », darker.
        self._greys = bytes(min(self.GREYS - 1, int(self.GREYS * _seen(nits) * lit(code / 255))) for code, nits in enumerate(each))
        self.heat = [heat(nits) for nits in each[: self.LEVELS]]
        self._spread = self._raised = None

    def _shifts(self, row):
        """(channel, what is added to keep its table above 0): 128 steps in all for the three, and half a one."""
        parts = [self.right[3 * row + k] for k in range(3)]
        least = [max(0, math.ceil(-part * 255 * 128)) for part in parts]
        least[row] += 128 * 128 + 64 - sum(least)
        return list(enumerate(least))

    def _shown(self, nits):
        return nits if self.power == 1.0 else 1000 * (nits / 1000) ** self.power

    def strongest(self, codes, curve):
        """Each point's strongest channel, 0 to 255, by its number in the video and how light the point is on the PQ curve:
        that number, but in HLG, where how light the whole point is raises all three alike (BT.2100) and not each by itself.
        There it is the number of a grey as light as that channel, so that `told` tells it for all of them."""
        if self.power == 1.0:
            return codes
        if self._raised is None:
            own = [(nits / 1000) ** (1 / self.power) for nits in self.nits]
            by = [(max(from_pq(code / 255), 0.0) / 1000) ** ((self.power - 1) / self.power ** 2) for code in range(256)]
            self._raised = bytes(min(255, int(255 * _to_hlg(one * more) + 0.5)) for more in by for one in own)
        both = bytearray(2 * len(codes))
        both[0::2], both[1::2] = codes, curve
        return _looked_up(self._raised, memoryview(both).cast("H"))

    def colours(self):
        """By how much red there is for the green, and how much blue, 65536 of them: (how far that colour
        goes: 0 Rec.709, 1 P3, 2 beyond; its place on the CIE diagram)."""
        if self._spread is None:
            beyond, places = bytearray(65536), [None] * 65536
            for number in range(65536):
                r, b = 2 ** (((number & 255) - 128) / self.OCTAVE), 2 ** (((number >> 8) - 128) / self.OCTAVE)
                r, g, b = (r, 1.0, b) if self.wide else by(FROM_709, r, 1.0, b)
                least = -BEYOND * max(r, g, b)
                beyond[number] = 2 if min(by(TO_P3, r, g, b)) < least else 1 if min(by(TO_709, r, g, b)) < least else 0
                x, y, z = by(XYZ, r, g, b)
                places[number] = x / (x + y + z), y / (x + y + z)
            beyond[0], places[0] = 0, None  # a point too dark to tell, see Picture.ratios()
            self._spread = bytes(beyond), places
        return self._spread


XYZ_709 = (0.4124, 0.3576, 0.1805, 0.2126, 0.7152, 0.0722, 0.0193, 0.1192, 0.9505)


def _seen(nits):
    """How light a brightness is on the page's « Image », from 0 to 1 (picture.js seen())."""
    return min(1.0, 1.16 * nits / (nits + 42) + max(0.0, nits - 250) / 1500) ** (1 / 2.2)


class Side:
    """The lines of a picture, or its columns, as Edges looks at them: `points(k)`, those of one; `size`, how many; `dark`, how many
    of the first and of the last are black, of all that may be bars (_dark_lines(), _dark_columns()). No one is looked through twice."""

    _dim, _over = (bytes(value > least for value in range(256)) for least in (6, 12))  # Edges.DARK, Edges.SEEN

    def __init__(self, points, size, dark):
        self._points, self.size, self.dark, self._had = points, size, dark, {}

    def _look(self, k):
        """(how many numbers it has, how many of them are not dark)"""
        if k not in self._had:
            points = self._points(k)
            self._had[k] = len(points), points.translate(self._dim).count(1)
        return self._had[k]

    def black(self, k):
        return k < self.dark[0] or k >= self.size - self.dark[1] or not self._look(k)[1]

    def seen(self, k):
        size, lit = self._look(k)
        return Edges.PART * lit >= size and Edges.PART * self._points(k).translate(self._over).count(1) >= size

    def lit(self, k):
        size, lit = self._look(k)
        return 2 * lit >= size

    def light(self, k):
        return sum(self._points(k))


def _dark_lines(data, planes, high, had=(0, 0)):
    """How many lines are black, first and last: up to one more than a bar may have. `had`: how many the last picture had: as many
    are looked at together first, most often they are all the same number. `planes`: of each kind of numbers it is made of,
    (where they begin, how many of a line, one line for how many, one number for how many columns or, below 0, how
    many for one, which are not dark)."""
    found = []
    for last in (0, 1):
        most = int(high * Edges.MOST) + 1
        for at, across, part, _, dim in planes:
            done, some = 0, 8  # lines of this kind
            same = min(had[last], most) // part
            if same:
                first = at + (high // part - same) * across if last else at
                if not dim[data[first]] and data.startswith(_alike(data[first], same * across), first):
                    done = same
            while done * part < most:
                if last:
                    end = at + (high // part - done) * across
                    where = data[max(at, end - some * across) : end].translate(dim).rfind(1)
                    where = -1 if where < 0 else (min(some, high // part - done) * across - 1 - where) // across
                else:
                    where = data[at + done * across : at + (done + some) * across].translate(dim).find(1)
                    where = -1 if where < 0 else where // across
                if where >= 0:
                    most = min(most, int((done + where) * part))
                    break
                done, some = done + some, 2 * some
        found.append(most)
    return tuple(found)


@functools.lru_cache(16)
def _alike(number, count):
    return bytes((number,)) * count


def _dark_columns(data, planes, wide, high, had=(0, 0)):
    """The same of the columns, told by some 270 lines."""
    found, step = [], max(1, high // 270)
    for last in (0, 1):
        most = int(wide * Edges.MOST) + 1
        # By a few lines, then all of them: most often there is light at the very side, which the first ones tell.
        for few, (at, across, part, each, dim) in itertools.product((9, 1), planes):
            per, one = (-each, 1) if each < 0 else (1, each)  # numbers of a column beside one another, how many columns one is for
            lines, done, some = range(at, at + across * (high // part), across * max(1, step // part) * few), 0, max(8, min(had[last], most) // one)
            while done * one < most:
                size = min(some * per, across - done * per)
                first = across - done * per - size if last else done * per
                strip = b"".join([data[line + first : line + first + size] for line in lines]).translate(dim)
                if strip.find(1) < 0:
                    where = -1
                elif last:
                    best = 0  # how far into the strip the last one is that is not dark, plus one
                    for row in range(0, len(strip), size):
                        best = max(best, strip.rfind(1, row + best, row + size) + 1 - row)
                    where = (size - best) // per
                else:
                    best = size
                    for row in range(0, len(strip), size):
                        to = strip.find(1, row, row + best)
                        best = best if to < 0 else to - row
                    where = best // per
                if where >= 0:
                    most = min(most, int((done + where) * one))
                    break
                done, some = done + some, min(2 * some, 2 * done + 8)
        found.append(most)
    return tuple(found)


def sides(data, wide, high, had=((0, 0), (0, 0))):
    """(its lines, its columns) of a picture, Camera.take()'s. A column is told by some 270 lines. Of a line, some thousand
    points are enough: every other number is one of each colour in turn. `had`: how many were dark in the last one, of both."""
    line, each, step = 3 * wide, 2 if wide > 960 else 1, max(1, high // 270) * 3 * wide
    planes = ((0, line, 1, -3, Side._dim),)
    return (Side(lambda k: data[line * k : line * (k + 1) : each], high, _dark_lines(data, planes, high, had[0])),
            Side(lambda k: b"".join(data[3 * k + c :: step] for c in range(3)), wide, _dark_columns(data, planes, wide, high, had[1])))


def own_sides(data, wide, high, had=((0, 0), (0, 0)), colours=None):
    """The same of one in the video's own numbers (straight.py planes()): the brightness of each point, then how much more blue
    and red have, of every other one, or of `colours` across and down."""
    count, step, (across, down) = wide * high, max(1, high // 270), colours or (wide // 2, high // 2)
    beside, under = (2, 2) if not colours else (Fraction(wide, across), Fraction(high, down))
    planes = (0, wide, 1, 1, _BRIGHTER), (count, across, under, beside, _BLUER), (count + across * down, across, under, beside, _REDDER)
    dim = [(at, line, part, one, more.translate(Side._dim)) for at, line, part, one, more in planes]
    return (Side(lambda k: b"".join(data[at + k // part * line : at + (k // part + 1) * line].translate(more) for at, line, part, _, more in planes),
                 high, _dark_lines(data, dim, high, had[0])),
            Side(lambda k: b"".join(data[at + k // one : at + line * (high // part) : line * max(1, step // part)].translate(more)
                                    for at, line, part, one, more in planes), wide, _dark_columns(data, dim, wide, high, had[1])))


# Of a video's own numbers: how much light 0 to 255, and how much more its strongest channel has by the two others.
_BRIGHTER = bytes(min(255, max(0, round((value - 16) * 255 / 219))) for value in range(256))
_BLUER, _REDDER = (bytes(min(255, max(0, round((value - 128) * 255 / 224 * more))) for value in range(256)) for more in (1.772, 1.402))


class Edges:
    """The black bars of a video, above and below its picture or at its sides: how many lines each, how many columns.
    They are no part of the picture, and neither measured nor coloured.

    What is coloured goes by each picture alone (`hidden`), so that nothing is ever late when a film's bars change: a
    point without light is black by itself (heat()), wherever it is; here, only what is left of the bars is told: the
    noise they may have, and the line that has some of both, in a picture made smaller.

    What is measured needs to know for sure (look()). The two of a pair are about as wide. One ends where something is
    clearly seen in it, for more than a moment: a few points barely lit, or one wrong picture, do not count. One is only
    made wider after a second, or a moment if the video had those bars before, and next to a picture seen all along
    it: a dark scene has no bars, nor has a black one, nor titles. The page does the same (picture.js edges())."""

    DARK = 6  # a black point's strongest channel, at most
    SEEN, PART = 12, 32  # what is seen has more, 0.05 nits in HDR, in one part in so many of a line at least
    MOST = 0.36  # of the picture, each
    APART = 3  # lines one may have more than the other
    MOMENT, WAIT = 0.3, 1.0  # seconds
    BOTH = 0.9  # a line with some of a bar has less light than the next: at most that part of it

    def __init__(self, fine=1, own=False, colours=None):
        """`fine`: how many times more lines there are than the 540 these numbers are for; `own`: whether it looks at pictures
        in the video's own numbers, and of how many `colours` if that is not half of their points each way."""
        self.film, self._fine, self._sides = None, fine, functools.partial(own_sides, colours=colours) if own else sides
        self._start()

    def _start(self):
        self._kept, self._had = [None, None], [set(), set()]  # what they are, all they were before they ended
        self._other = [None, None]  # what they seem to be, (since when, that, whether wider)
        self.hidden = self._dark = (0, 0), (0, 0)  # as many lines and columns of the last picture to be shown in black; that were

    def look(self, data, wide, high, film, at):
        """((lines above, below), (columns at the left, at the right)) in this picture, Camera.take()'s; `at`: now,
        in seconds."""
        if film != self.film:
            self.film = film
            self._start()
        hidden, both = [], self._sides(data, wide, high, self._dark)
        self._dark = tuple(side.dark for side in both)
        for k, side in enumerate(both):
            kept = self._kept[k]
            self._kept[k] = self._pair(k, side, at)
            hidden.append(self._hide(side, kept or self._kept[k] or (0, 0)))
        self.hidden = tuple(hidden)
        return tuple(pair or (0, 0) for pair in self._kept)

    def _hide(self, side, kept):
        """How many are black on each side of this picture: up to where something is seen, and the next if it has some
        of both."""
        both, most = [], int(side.size * self.MOST)
        for last, bar in enumerate(kept):
            at = lambda n, last=last: side.size - 1 - n if last else n  # noqa: E731
            n = next((n for n in range(side.dark[last], bar) if side.seen(at(n))), bar)
            n = next((n for n in range(max(n, side.dark[last]), most + 1) if not side.black(at(n))), most + 1)
            if n > most:  # no bar, a black picture
                n = 0
            both.append(n + 1 if n and side.light(at(n)) < self.BOTH * side.light(at(n + 1)) else n)
        return tuple(both)

    def _pair(self, k, side, at):
        kept, most = self._kept[k], int(side.size * self.MOST)
        black = tuple(min(each, min(side.dark) + self.APART * self._fine) for each in side.dark)
        if min(black) > most:
            self._other[k] = None
            return kept  # all of it is black: nothing to learn
        if kept is None:
            return black
        other, wait = self._both(side.size, kept, side.seen, side.dark), self.MOMENT
        wider = other == kept
        if wider:
            other, beside = tuple(map(max, black, kept)), min(black) + 2  # past the line that has some of both
            if other == kept or not (side.lit(beside) or side.lit(side.size - 1 - beside)):
                self._other[k] = None
                return kept
            if not any(all(0 <= now - before <= self._fine for now, before in zip(other, had)) for had in self._had[k]):
                wait = self.WAIT
        since, least, was = self._other[k] or (at, other, wider)
        if was != wider:
            since, least = at, other
        least = tuple(map(min, least, other))
        if at - since < wait:
            self._other[k] = since, least, wider
            return kept
        self._other[k] = None
        if not wider:
            self._had[k].add(kept)
        return least

    def _both(self, size, most, ends, dark):
        """How many lines there are on each side before one that `ends` says so of, `most` at most; the first ones are `dark`."""
        both = [next((n for n in range(dark[last], most[last]) if ends(size - 1 - n if last else n)), most[last]) for last in (0, 1)]
        return tuple(min(each, min(both) + self.APART * self._fine) for each in both)


def _top(points):
    """The highest of them: max() in a tenth of its time over a whole picture."""
    high = max(points[:: 1 + len(points) // 4000])
    over = points.translate(None, bytes(range(high + 1)))
    return max(over) if over else high


class Picture:
    """One picture, measured: `data` as Camera.take() gives it. Each thing is worked out when first asked."""

    bars = hidden = (0, 0), (0, 0)  # Edges.look()'s, and Edges.hidden
    _inside = _few = _peak = _extended = None
    _least = False  # whether it is its own half(): not kept in itself, or it would stay in memory long after its last use

    def __init__(self, data, wide, high, tables):
        self.wide, self.high, self.count, self.t = wide, high, wide * high, tables
        self.b, self.g, self.r = data[0::3], data[1::3], data[2::3]
        if tables.right:
            channels = self.r, self.g, self.b
            self.r, self.g, self.b = (tables._cut(_added(self.count, *zip(channels, parts))) for parts in tables._fixes)
        self._curve = self._small = self._ratios = self._strongest = self._beyond = None

    def curve(self):
        """Each point's brightness on the PQ curve, 0 to 255."""
        if self._curve is None:
            channels = self.r, self.g, self.b
            self._curve = _together(_looked_up(self.t._steps_dark, _added(self.count, *zip(channels, self.t._dark))),
                                    _looked_up(self.t._steps_light, _added(self.count, *zip(channels, self.t._light))))
        return self._curve

    def levels(self):
        """The heat map: for each point its step of Tables.heat, the next one in the black bars."""
        return self._barred(self.curve().translate(self.t._levels), self.t.LEVELS)

    def _barred(self, points, black, first=None):
        """Those points with the bars in a colour of their own; `first`: where they begin in `points`, to be changed there."""
        ((above, below), (left, right)), wide = self.hidden, self.wide
        if above or below or left or right:
            points, ink = bytearray(points) if first is None else points, bytes((black,))
            first = first or 0
            points[first : first + above * wide] = ink * (above * wide)
            points[len(points) - below * wide :] = ink * (below * wide)
            for at in range(first, len(points) if left or right else 0, wide):
                points[at : at + left] = ink * left
                points[at + wide - right : at + wide] = ink * right
        return points

    def inside(self):
        """half() without the black bars, nor the line beside each, which has some of both: what is measured."""
        if self._inside is None:
            whole = self._inside = self.half()
            if any(map(any, self.bars)):
                (top, bottom), (left, right) = (((before + 2) // 2 if before else 0, (size - after) // 2)
                                                for (before, after), size in zip(self.bars, (self.high, self.wide)))
                part = self._inside = Picture.__new__(Picture)
                part.t, part.wide, part.high = self.t, right - left, bottom - top
                part.count, part._small, part._least = part.wide * part.high, None, True
                for name in ("r", "g", "b", "_curve", "_strongest", "_beyond", "_ratios"):
                    points = getattr(whole, name)
                    if points is not None:
                        points = b"".join(points[y * whole.wide + left : y * whole.wide + right] for y in range(top, bottom))
                        points = memoryview(points).cast("H") if name == "_ratios" else points
                    setattr(part, name, points)
        return self._inside

    def few(self):
        """The same with fewer points when there are many, each counted once: some 30 000 are enough for that."""
        if self.count <= 65000:
            return self
        if self._few is None:
            self._few = made(self.wide // 2, self.high // 2, self.t, **{
                name[name[0] == "_" :]: getattr(self, name) and self.every_other(getattr(self, name))
                for name in ("r", "g", "b", "_curve", "_strongest", "_beyond")})
        return self._few

    def every_other(self, points):
        """Of what is told of each point: every other one of every other line."""
        wide, two = self.wide, 2 * self.wide
        lines = b"".join(points[at : at + wide // 2 * 2] for at in range(0, self.high // 2 * two, two))
        return lines[::2]

    def half(self):
        """The same with every other point of every other line: enough for the tools."""
        if self._least:
            return self
        if self._small is None:
            small = Picture.__new__(Picture)
            small.wide, small.high, small.t = self.wide // 2, self.high // 2, self.t
            small.count = small.wide * small.high
            for name in "rgb":
                whole = getattr(self, name)
                setattr(small, name, b"".join(
                    whole[y * self.wide : (y + 1) * self.wide : 2] for y in range(0, 2 * small.high, 2)))
            small._ratios = small._strongest = small._beyond = None
            small._curve = self._curve and self.every_other(self._curve)
            small._small, small._least = None, True
            self._small = small
        return self._small

    def ratios(self):
        """For each point, how much red and blue there is for the green: its number in Tables.colours(), 0 for
        one too dark to tell."""
        if self._ratios is None:
            if not hasattr(self.t, "_logs"):
                logs = [min(760.0, max(0.0, 420 + self.t.OCTAVE * math.log2(max(value, 1e-5)))) for value in self.t.nits]
                self.t._logs = _pair(logs), _pair(1000 - value for value in logs)
                self.t._near = bytes(min(255, max(0, value - 1000 + 128)) for value in range(2048))
            more, less = self.t._logs
            both = bytearray(2 * self.count)
            both[0::2] = _looked_up(self.t._near, _added(self.count, (self.r, more), (self.g, less)))
            both[1::2] = _looked_up(self.t._near, _added(self.count, (self.b, more), (self.g, less)))
            mask = bytearray(2 * self.count)
            mask[0::2] = mask[1::2] = self._bright()
            told = int.from_bytes(both, "little") & int.from_bytes(mask, "little")
            self._ratios = memoryview(told.to_bytes(2 * self.count, "little")).cast("H")
        return self._ratios

    def _bright(self):
        """For each point 255 if its colour can be told, else 0."""
        least = next(code for code, nits in enumerate(self.t.told) if nits > DARK)
        table = bytes(255 if code >= least else 0 for code in range(256))
        n = int.from_bytes(self.r.translate(table), "little") | int.from_bytes(self.g.translate(table), "little")
        return (n | int.from_bytes(self.b.translate(table), "little")).to_bytes(self.count, "little")

    def beyond(self):
        """How far each point's colour goes: 0 Rec.709, 1 P3, 2 beyond."""
        if self._beyond is None:
            self._beyond = _looked_up(self.t.colours()[0], self.ratios())
        return self._beyond

    def extended(self):
        """« Couleurs étendues »: for each point how far it goes times Tables.GREYS, and how light it is."""
        if self._extended is None:
            step = bytes(min(2, k) * self.t.GREYS for k in range(256))
            self._extended = _together(self.curve().translate(self.t._greys), self.beyond().translate(step))
        return self._barred(self._extended, 3 * self.t.GREYS)

    def strongest(self):
        """Each point's strongest channel, 0 to 255: what MaxCLL and MaxFALL are made of."""
        if self._strongest is None:
            self._strongest = self.t.strongest(bytes(map(max, self.r, self.g, self.b)), b"" if self.t.power == 1.0 else self.curve())
        return self._strongest

    def peak(self):
        """(the strongest channel of all the points, the first that has it): what MaxCLL and Dolby Vision's level 1 tell."""
        if self._peak is None:
            channels = (self.strongest(),) if self._strongest or self.t.power != 1.0 else (self.r, self.g, self.b)
            top = max(map(_top, channels))
            self._peak = top, min(at for at in (channel.find(top) for channel in channels) if at >= 0)
        return self._peak

    def measure(self, colours=True):
        """{"peak", "mean", "low": nits, "at": where the peak is (point, line). The peak is that of each
        point's strongest channel, as MaxCLL is told, the mean that of how light they are; "fall": the strongest channel's, as
        MaxFALL is told, "even": the same as Dolby Vision's level 1 has it, made on the PQ curve, "p3", "more": parts of the picture beyond Rec.709 but within P3, and beyond P3}."""
        (top, at), small = self.peak(), self.inside().few()
        light, strong = Counter(small.curve()), Counter(small.strongest())
        found = {"peak": self.t.told[top], "at": divmod(at, self.wide)[::-1],
                 "mean": sum(from_pq(code / 255) * n for code, n in light.items()) / small.count,
                 "low": from_pq(min(light) / 255),
                 "fall": sum(self.t.told[code] * n for code, n in strong.items()) / small.count,
                 "even": from_pq(sum(to_pq(self.t.told[code]) * n for code, n in strong.items()) / small.count)}
        if colours:
            far = Counter(small.beyond())
            found["p3"], found["more"] = far[1] / small.count, far[2] / small.count
        return found

    def told(self, colours, far):
        """All that is asked of a picture, worked out, as a list of bytes: for a part of it, some of its lines, done by
        another process (joined()). `colours`: how far they go, of half the points; `far`: of all of them."""
        self.curve()
        small = self.half()
        top, at = self.peak()
        return [struct.pack("<BI", top, at), self.curve(), small.r, small.g, small.b, small.strongest(),
                small.ratios().tobytes() if colours else b"", small.beyond() if colours else b"", self.beyond() if far else b""]


def glanced(points, most, table=None):
    """About how high these are, from 0 to 1, by some of them: enough to see that a picture is of another scene."""
    some = points[::211]
    return sum(some.translate(table) if table else some) / len(some) / most


def made(wide, high, tables, r=None, g=None, b=None, curve=None, strongest=None, beyond=None):
    """A picture of what was worked out of it elsewhere, for all its points."""
    whole = Picture.__new__(Picture)
    whole.wide, whole.high, whole.count, whole.t = wide, high, wide * high, tables
    whole.r, whole.g, whole.b, whole._curve, whole._strongest, whole._beyond = r, g, b, curve, strongest, beyond
    whole._small = whole._ratios = None
    return whole


def joined(wide, high, tables, parts):
    """A whole picture of what told() gave for each of its parts, from the first lines to the last."""
    peak, before = (0, 0), 0
    for each in parts:
        top, at = struct.unpack("<BI", each[0])
        if top > peak[0] or not before:
            peak = top, before + at
        before += len(each[1])
    _, curve, red, green, blue, strongest, ratios, near, far = (b"".join(each) for each in zip(*parts))
    whole = made(wide, high, tables, curve=curve, beyond=far or None)
    small = made(wide // 2, high // 2, tables, red, green, blue, whole.every_other(curve), strongest, near or None)
    whole._small, small._least = small, True
    whole._peak = peak
    small._ratios = memoryview(ratios).cast("H") if ratios else None
    return whole
