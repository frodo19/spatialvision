"""The picture analysis' windows over the video, drawn: the heat map with its scale, and the measuring tools.

Each is a PNG of at most 256 colours, made in pure Python: its points are numbers of colours in a bytearray,
the letters and the smooth shapes come ready made from resources/media/picture.bin (tools/make_picture_media.py).
What does not change is drawn once; what does, over a copy of it. All is as large as it is at 1080 lines: Kodi makes it
larger or smaller (arrangement()).

The web page draws the same tools itself (picture.js), larger.
"""

import bisect
import collections
import functools
import json
import math
import operator
import os
import re
import struct
import time
import zlib

import analysis as a
from words import SPACED, figures, units

PANEL, LINE, GRID, AXIS = (14, 16, 20), (52, 57, 68), (43, 48, 57), (107, 115, 130)
INK, DIM = (236, 239, 244), (169, 176, 189)
PEAK, MEAN = (203, 132, 22), (74, 168, 224)
UNLIT = 0.26  # how light the scale is beyond the picture's peak, of what it is under it
WITHIN = (125, 135, 151)  # « Couleurs étendues »: what Rec.709 has
SPACES = {False: (WITHIN, a.BEYOND_709, a.BEYOND_P3), True: ((112, 117, 128), (178, 183, 194), (244, 246, 250))}  # each space on its scale, and with the colours themselves
SPACE_SIZES = 0.5, 0.74, 1.0  # there, beside its name: a triangle, so large in the largest one's
SPACE_INKS = ((236, 238, 242), (224, 180, 106), (168, 134, 214))
WIDE = 660  # a window in a corner, as wide as the picture's with its scale
HEAD, SIDE, GAP = 46, 112, 12  # a window's title, the scale at the left of the picture, between two windows in a corner
HIGH = 308  # a tool's window there
FACTS_HIGH, SHORT_FACTS = 346, 236  # the facts' own: of Dolby Vision, of the others
PAST = 60.0  # seconds « Courbe de luminosité » shows
TOOLS = ("wave", "cie", "histogram", "time", "parade", "vector", "facts")  # in this order everywhere
VIEWS = ("heat", "wide", None)  # the setting picture_view; None: the tools alone
LAYOUTS_SHOWN = ("full", "inset", "board")  # as they are offered: that of a new installation first
LAYOUTS = ("inset", "full", "board")  # the setting picture_display: in a corner, the picture over all with the tools on the grid
# over it, a mosaic over all; without a picture, never over all: the video is seen beside the tools. "own", which is no
# setting: each in a box of its own, as in one's own views (views.py)


TOOLS_KEPT = {"heat": "picture_tools", "wide": "picture_tools_wide", None: "picture_tools_alone"}  # each view's own tools
THREE = 3  # columns and lines of the grid the windows may be placed on, numbered from the top left
PLACES = (6, 7, 8, 5, 2, 3, 0, 1, 4)  # where they go by themselves, in this order; the picture's own at the top left


def tools_of(text):
    """The tools such a setting has: their names, a space between two, each with its place on the grid if it was given one
    ("wave:6")."""
    named = [each.partition(":")[0] for each in text.split()]
    return [name for name in TOOLS if name in named]


def places_of(text, window=False):
    """{name: its place on the grid} of those tools, and of the picture's "window": theirs, or what is free."""
    names, told = ["window"] * window + tools_of(text), {}
    for each in text.split():
        name, _, at = each.partition(":")
        if name in names and name not in told and at in tuple("012345678") and int(at) not in told.values():
            told[name] = int(at)
    for name in names:
        if name not in told:
            told[name] = next(at for at in ((0,) if name == "window" else ()) + PLACES if at not in told.values())
    return told


def kept(names, places):
    """Such a setting: those tools, and the places given."""
    return " ".join("%s:%d" % (name, places[name]) if name in places else name
                    for name in ("window",) + TOOLS if name in names or name == "window" and name in places)


def picture_in(wide, high):
    """Where the picture itself is in a window so large: (left, top, wide, high), its scale at its left."""
    across, down = wide - 2 - SIDE - 12, high - HEAD - 13
    over = min(across, round(down * 16 / 9))
    under = round(over * 9 / 16)
    return SIDE + 1 + (across - over) // 2, HEAD + max(0, (down - under) // 2), over, under


PICTURE_HIGH = HEAD + round((WIDE - 14 - SIDE) * 9 / 16) + 13  # that window, in a corner


# What is written in the windows -> its number in the add-on's words.
WORDS = {
    "heat": 32455, "wide": 32456, "wave": 32458, "cie": 32459, "histogram": 32460, "time": 32461, "parade": 32462,
    "vector": 32463, "facts": 32464, "peak": 32466, "mean": 32467, "lowest": 32468, "red": 32469, "green": 32470,
    "blue": 32471, "histogram_side": 32472, "time_side": 32473, "announced": 32475, "measured": 32476,
    "profile": 32477, "mastering": 32478, "active": 32479, "range": 32480, "colours": 32481,
    "out_709": 32483, "out_p3": 32484, "time_max": 32564, "time_mean": 32565, "converted": 32566,
}


def said(say):
    """Those words in the language `say` speaks (words.sayer())."""
    return {name: say(number) for name, number in WORDS.items()}



GROUND = PANEL + (230,)  # red, green, blue and, of 255, how opaque
EDGES = NAMES = True
DIAGRAM = WAVE = 0
REAL = True


def use_look(black, opacity, edges=True, names=True, diagram=0, wave=0, real=True):
    """What the windows made from now on have: « Fond des fenêtres » and, in %, « Opacité du fond »; the line around them;
    their names; which « Diagramme CIE » it is (Cie), and in which colours « Forme d'onde » is (Wave).
    `real`: whether « Couleurs étendues » has the video's own colours, else one for each space; so its scale and numbers have."""
    global GROUND, EDGES, NAMES, DIAGRAM, WAVE, REAL
    REAL = bool(real)
    GROUND = ((0, 0, 0) if black else PANEL) + (round(255 * opacity / 100),)
    EDGES, NAMES, DIAGRAM, WAVE = bool(edges), bool(names), diagram, wave


class _Media:
    """picture.bin: the letters and the shapes; `times`: how many points of theirs are for one of the window's."""

    def __init__(self, path):
        with open(path, "rb") as file:
            self.told = json.loads(file.readline())
            self.times = self.told.get("times", 1)
            self.points, self._shapes = zlib.decompress(file.read(self.told["letters"])), file.read()

    def shape(self, name):
        """(what is told of it, its points)"""
        told = self.told["shapes"][name]
        at, long = told["at"]
        return told, zlib.decompress(self._shapes[at : at + long])


class _Coarse:
    """In place of those, for a sheet without any."""

    times = 1


_LOADED = {}


def load(media, fine=False):
    """`fine`: twice as fine, for a display with more than 1080 lines: what is made with them is (Sheet)."""
    path = os.path.join(media, "picture_fine.bin" if fine else "picture.bin")
    if path not in _LOADED:
        _LOADED[path] = _Media(path)
    return _LOADED[path]


def png(wide, high, points, inks, quick=False):
    """A PNG of numbered colours: [(red, green, blue) or (red, green, blue, how opaque)]; None: each point has its own three. `quick`:
    not made smaller, for one that is only on its way from a program to another."""
    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    line, kind, inks = (wide, 3, inks) if inks else (3 * wide, 2, ())
    rows = b"".join(b"\0" + points[at : at + line] for at in range(0, line * high, line))
    clear = bytes(ink[3] if len(ink) > 3 else 255 for ink in inks).rstrip(b"\xff")
    return b"".join((b"\x89PNG\r\n\x1a\n", part(b"IHDR", struct.pack(">IIBBBBB", wide, high, 8, kind, 0, 0, 0)),
                     part(b"PLTE", b"".join(bytes(ink[:3]) for ink in inks)) if inks else b"", part(b"tRNS", clear) if clear else b"",
                     part(b"IDAT", zlib.compress(rows, 0 if quick else 1)), part(b"IEND", b"")))


def mixed(under, over, part):
    """A colour partly over another: as opaque as both make it."""
    if len(under) < 4 or under[3] == 255:
        return tuple(round(u + (o - u) * part) for u, o in zip(under[:3], over[:3]))
    seen = under[3] / 255 * (1 - part)
    whole = seen + part
    return tuple(round((u * seen + o * part) / whole) for u, o in zip(under, over[:3])) + (round(255 * whole),) if whole else tuple(under)


@functools.lru_cache(None)
def _corner(times):
    """A window's, the one at its top left: [(across, down, None where there is nothing, else whether its line is there)]."""
    if times == 1:
        return (0, 0, None), (1, 0, None), (0, 1, None), (1, 1, True), (2, 0, True), (0, 2, True)
    r, found = 2.5 * times, []
    for y in range(math.ceil(r) + 1):
        for x in range(math.ceil(r) + 1):
            far = math.hypot(r - x - 0.5, r - y - 0.5) if max(x, y) < r else 0
            found.append((x, y, None if far > r else far > r - times or min(x, y) < times))
    return found


class Sheet:
    """A window being drawn. Colour 0 is its ground, which what is drawn over it fades into (`panel`). Where something goes is always told
    as in a window `wide` x `high`, however many points of the sheet each of these has (`times`, its media's)."""

    def __init__(self, media, wide, high, clear=False, area=None):
        """`area`: (left, top, wide, high), the only part of that window there is."""
        self.media, self.wide, self.high, self.area, self.times = media, wide, high, area or (0, 0, wide, high), media.times
        own = (0, 0, 0, 0) if clear else GROUND
        self.panel = GROUND
        self.inks, self._known, self._letters = [own], {own: 0}, {}
        self.edge, self.rows_ = (self.times * each for each in self.area[2:])  # its points, across and down
        self.points = bytearray(self.edge * self.rows_)
        if not clear:
            line, clear = self.ink(LINE) if EDGES else 0, self.ink((0, 0, 0, 0))
            self.fill(0, 0, wide, 1, line), self.fill(0, high - 1, wide, 1, line)
            self.fill(0, 0, 1, high, line), self.fill(wide - 1, 0, 1, high, line)
            for x, y, kind in _corner(self.times):
                for row in (y, self.rows_ - 1 - y):
                    for column in (x, self.edge - 1 - x):
                        self.points[row * self.edge + column] = clear if kind is None else line if kind else 0

    def part(self, left, top, wide, high):
        """That part of the window alone, for what is laid over it: there is nothing in it yet, not even its ground. Kept, and copied
        for each time something is drawn: its letters are ready then."""
        part = Sheet(self.media, self.wide, self.high, True, (left, top, wide, high))
        part.panel = (0, 0, 0, 0)
        return part

    def cut(self, many):
        """[so many parts of what is drawn, from the top down]"""
        (left, top, wide, high), found = self.area, []
        for k in range(many):
            first, last = high * k // many, high * (k + 1) // many
            part = type(self).__new__(type(self))
            part.__dict__.update(self.__dict__, area=(left, top + first, wide, last - first), rows_=self.times * (last - first),
                                 points=self.points[self.times * first * self.edge : self.times * last * self.edge])
            found.append(part)
        return found

    def same(self, other):
        """Whether that one looks the same, where it is."""
        if self is other:
            return True
        return self.points == other.points and (self.inks is other.inks or all(self.inks[ink] == other.inks[ink] for ink in set(self.points)))

    def ink(self, colour):
        """The number of a colour, given one if it is new."""
        colour = tuple(colour)
        if colour not in self._known:
            if len(self.inks) > 255:
                raise ValueError("too many colours")
            self._known[colour] = len(self.inks)
            self.inks.append(colour)
        return self._known[colour]

    def copy(self):
        other = type(self).__new__(type(self))
        other.__dict__.update(self.__dict__, points=bytearray(self.points))
        return other

    def png(self, wide=0):
        """`wide`: a wider one, with nothing in the rest of it."""
        more = bytes((self.ink((0, 0, 0, 0)),)) * (self.times * (wide - self.wide))
        points = b"".join(self.points[at : at + self.edge] + more for at in range(0, len(self.points), self.edge)) if more else self.points
        return png(self.edge + len(more), self.rows_, points, self.inks)

    def name(self, words):
        """The window's name, at its top left. Where it ends is given back."""
        return self.text(words, 15, 24, "b20", INK) if NAMES else 15

    def fill(self, x, y, wide, high, ink):
        (left, top, across, down), times, edge = self.area, self.times, self.edge
        right, bottom = min(across, round(x + wide) - left), min(down, round(y + high) - top)
        x, y = max(0, round(x) - left), max(0, round(y) - top)
        row = bytes((ink,)) * (times * (right - x))
        for at in range(times * (y * edge + x), times * (bottom * edge + x), edge):
            self.points[at : at + len(row)] = row

    def stamp(self, rows, x, y):
        """A mark, its top left there: rows of colours, None for nothing."""
        left, top = (round(self.times * (at - first)) for at, first in zip((x, y), self.area))
        for row, line in enumerate(rows, top):
            if 0 <= row < self.rows_:
                for column, ink in enumerate(line, left):
                    if ink and 0 <= column < self.edge:
                        self.points[row * self.edge + column] = self.ink(ink)

    def shape(self, name, left, top):
        """One of picture.bin's shapes, whole: what is drawn there before is gone."""
        told, points = self.media.shape(name)
        # Where it is as the window's ground, the ground itself: as clear as the rest of it.
        own = [0 if max(abs(c - d) for c, d in zip(ink, PANEL)) < 2 else self.ink(self._set(ink)) for ink in told["inks"]]  # all of them opaque
        table = bytes([0] + own).ljust(256, b"\0")
        wide, first = told["wide"], self._first(left, top)
        for row in range(told["high"]):
            at, to = row * wide, first + row * self.edge
            self.points[to : to + wide] = points[at : at + wide].translate(table)
        return told["place"]

    def _first(self, left, top):
        """Which of its points is there."""
        return self.times * ((top - self.area[1]) * self.edge + left - self.area[0])

    def _set(self, ink):
        """A shape's colour, made over the dark grey, as it is over this window's ground."""
        if self.panel[3] < 255:  # as light as it can be, over what is seen through it
            part = max(1 / 255, max((c - q) / (255 - q) for c, q in zip(ink, PANEL)))
            return mixed(self.panel, [min(255, max(0, q + (c - q) / part)) for c, q in zip(ink, PANEL)], part)
        part = 1 - max(ink) / 255
        return tuple(min(255, max(0, round(c + (p - q) * part))) for c, p, q in zip(ink, self.panel, PANEL))

    def runs(self, name, left, top):
        """One of them as [(place in the points, its colours there)], to be laid over what changes."""
        (told, points), found, first = self.media.shape(name), [], self._first(left, top)
        table = bytes([0] + [self.ink(ink if len(ink) > 3 else self._set(ink)) for ink in told["inks"]]).ljust(256, b"\0")
        for row in range(told["high"]):
            line = points[row * told["wide"] : (row + 1) * told["wide"]].translate(table)
            found += [(first + row * self.edge + part.start(), part.group()) for part in re.finditer(rb"[^\0]+", line)]
        return found

    def _font(self, size, colour):
        """({letter: (how far it goes on, [(row, first column, its colours)])} of those written so far, what each point of one is there)"""
        key = size, colour
        if key not in self._letters:
            # Eight steps are enough for a letter's edge.
            steps = [0] + [self.ink(mixed(self.panel, colour, (k + 1) // 2 / 8)) if k < 15 else self.ink(colour) for k in range(1, 16)]
            self._letters[key] = {}, bytes(steps).ljust(256, b"\0")
        return self._letters[key]

    def _letter(self, letter, told, table):
        (at, left, wide, on), points, rows = told["glyphs"].get(letter) or told["glyphs"]["?"], self.media.points, []
        for row in range(told["high"]):
            line = points[at + row * wide : at + (row + 1) * wide]
            if any(line):
                rows.append((row, left, line.translate(table)))
        return on, rows

    def wide_of(self, words, size):
        glyphs = self.media.told["fonts"][size]["glyphs"]
        return sum(glyphs.get(letter, glyphs["?"])[3] for letter in _plain(words)) / self.times

    def text(self, words, x, y, size="r17", colour=DIM, align="left"):
        """`y` is the middle of its capitals. Where it ends is given back."""
        (letters, table), told = self._font(size, tuple(colour)), self.media.told["fonts"][size]
        words = _plain(words)
        if align != "left":
            x -= self.wide_of(words, size) * (1 if align == "right" else 0.5)
        x, top = self.times * (x - self.area[0]), round(self.times * (y - self.area[1]) - told["middle"])
        if top >= self.rows_ or top + told["high"] <= 0:  # it is in another part
            return x / self.times + self.area[0] + self.wide_of(words, size)
        for letter in words:
            if letter not in letters:
                letters[letter] = self._letter(letter, told, table)
            on, rows = letters[letter]
            for row, left, line in rows:
                at, line_at = round(x) + left, top + row
                if 0 <= line_at < self.rows_ and at >= 0 and at + len(line) <= self.edge:
                    self.points[line_at * self.edge + at : line_at * self.edge + at + len(line)] = line
            x += on
        return x / self.times + self.area[0]


class Floating(Sheet):
    """The scale's, over the picture itself: no ground, but what darkens the picture behind its bar, a capsule, and around its numbers and
    its marks. Its first colours are those, the darker the later: of two of them, and of what is drawn over them, the last one stays."""

    SHADES, DARKEST = 20, 0.92  # how many there are, and how opaque the last one is
    CAPSULE, BESIDE, ROUND = 0.84, 7, 14  # how opaque that one is, where « Opacité du fond » has 100 %; how far around the bar; its ends
    GLOW, FAR = 0.24, 14  # its own shade: how opaque at its edge, how far it goes
    AROUND = 12  # how far the numbers' and the marks' goes

    def __init__(self, media, wide, high):
        super().__init__(media, wide, high, clear=True)
        for k in range(self.SHADES):
            self.panel = GROUND[:3] + (round(255 * self.DARKEST * (k + 1) / self.SHADES),)
            self.inks.append(self.panel)
            self._known[self.panel] = k + 1
        # Of 960, how much of what is around a point is drawn -> its shade
        self._shades = bytes(round(self.SHADES * (1 - math.exp(-k / 48))) for k in range(961))
        self._ready = {}

    def _shade(self, part):
        return round(self.SHADES * min(1.0, part / self.DARKEST))

    def capsule(self, left, top, wide, high):
        """Around the bar that is there."""
        far, edge = self.FAR, self.BESIDE
        left, top, wide, high = left - edge - far, top - edge - far, wide + 2 * (edge + far), high + 2 * (edge + far)
        half, own, times = (wide - 2 * far) / 2, self.CAPSULE * GROUND[3] / 255, self.times

        def row(down):  # so far from its end
            found = []
            for column in range(times * wide):
                x, y = abs((column + 0.5) / times - wide / 2) - (half - self.ROUND), far + self.ROUND - (down + 0.5) / times
                out = math.hypot(max(0.0, x), max(0.0, y)) + min(0.0, max(x, y)) - self.ROUND  # from its edge, below 0 inside
                inside, shade = min(1.0, max(0.0, 0.5 - times * out)), self.GLOW * GROUND[3] / 255 * math.exp(-((max(0.0, out) / 7) ** 2))
                found.append(self._shade(shade + (own - shade) * inside))
            return bytes(found)

        ends = [row(down) for down in range(times * (far + self.ROUND) + 1)]
        left, top, wide, high = (times * each for each in (left, top, wide, high))
        for down in range(high):
            at = (top + down) * self.edge + left
            if 0 <= top + down < self.rows_:
                self.points[at : at + wide] = ends[min(down, high - 1 - down, len(ends) - 1)]

    def _around(self, rows, wide):
        """The shades around what is drawn, 0 to 15 for each point of those rows: taken together with those around it, three times across
        and three times down, each row as one number with 32 bits for each point."""
        whole, sums, fine = (1 << 32 * wide) - 1, [], self.times > 1
        backs, each_ = ((7, 8, 8), 16) if fine else ((3, 4, 4), 8)  # as far for finer points
        for row in rows:
            spread = bytearray(4 * wide)
            spread[::4] = row
            sum_ = int.from_bytes(spread, "little")
            for back in backs:  # of eight points each time
                sum_ += sum_ << 32
                sum_ += sum_ << 64
                sum_ += sum_ << 128
                if fine:
                    sum_ += sum_ << 256
                sum_ = sum_ >> 32 * back & whole
            sums.append(sum_)
        for back in backs:
            sums = [0] * each_ + sums + [0] * each_
            total, found = 0, []
            for k in range(each_, len(sums)):
                total += sums[k] - sums[k - each_]
                found.append(total)
            sums = found[back : back + len(rows)]
        less = 18 if fine else 12
        return [bytes([self._shades[each >> less] for each in struct.unpack("<%dI" % wide, sum_.to_bytes(4 * wide, "little"))]) for sum_ in sums]

    def text(self, words, x, y, size="r17", colour=DIM, align="left"):
        words = _plain(words)
        if align != "left":
            x -= self.wide_of(words, size) * (1 if align == "right" else 0.5)
        key, more, times = (words, size, tuple(colour), round(x % 1, 3)), self.AROUND, self.times
        if key not in self._ready:
            told = self.media.told["fonts"][size]
            wide, high, middle = math.ceil(self.wide_of(words, size)) + 2 * more + 1, -(-told["high"] // times) + 2 * more, told["middle"] / times
            strip = Sheet.__new__(Sheet)
            strip.__dict__.update(self.__dict__, area=(0, 0, wide, high), edge=times * wide, rows_=times * high, points=bytearray(times * times * wide * high))
            Sheet.text(strip, words, more + x % 1, more + middle, size, colour)
            drawn, much = bytearray(256), [self.ink(mixed(self.panel, colour, k / 8)) for k in range(1, 8)] + [self.ink(colour)]
            for k, ink in enumerate(much):
                drawn[ink] = 2 * k + 1
            rows = [bytes(strip.points[at : at + strip.edge]) for at in range(0, len(strip.points), strip.edge)]
            shades = self._around([row.translate(bytes(drawn)) for row in rows], strip.edge)
            self._ready[key] = middle + more, [bytes(map(max, row, shade)) for row, shade in zip(rows, shades)]
        middle, rows = self._ready[key]
        self._lay(rows, times * (math.floor(x) - more), round(times * (y - middle)))
        return x + self.wide_of(words, size)

    def _lay(self, rows, left, top):
        """Over what there is, where it is of a later colour."""
        less = max(0, -left)
        for row, line in enumerate(rows, top):
            if 0 <= row < self.rows_:
                at, line = row * self.edge + left + less, line[less : self.edge - left]
                self.points[at : at + len(line)] = bytes(map(max, self.points[at : at + len(line)], line))

    def point(self, colour, x, y):
        """_point_at() here: its own colours over any other."""
        key, times = colour, self.times
        more = times * self.AROUND
        if key not in self._ready:
            arrow = _arrow(colour, self.panel, 1.0, times)
            wide = len(arrow[0]) + 2 * more
            none, sides = bytes(wide), bytes(more)
            rows = [none] * more + [sides + bytes(15 if ink else 0 for ink in line) + sides for line in arrow] + [none] * more
            runs = []
            for line in arrow:
                there = [k for k, ink in enumerate(line) if ink]
                runs.append((there[0], bytes(self.ink(ink) for ink in line if ink)) if there else (0, b""))
            self._ready[key] = self._around(rows, wide), runs
        shades, runs = self._ready[key]
        x, top = times * x, round(times * y) - len(runs) // 2
        self._lay(shades, x - more, top - more)
        for row, (first, line) in enumerate(runs, top):
            at = row * self.edge + x + first
            self.points[at : at + len(line)] = line


def _plain(words):
    return words.replace("\u202f", " ").replace("\u00a0", " ")


class Words:
    """What is written: the add-on's words by name, and numbers as that language writes them."""

    HUES = {"fr": {"Y": "J", "G": "V"}, "hu": {"R": "V", "Y": "S", "G": "Z", "B": "K"}}  # their letters, where not English's

    def __init__(self, told, language="en"):
        self._told, self._language, self.hues = told, language, self.HUES.get(language, {})
        self.one, self.many, self._bits = (" " + unit for unit in units(language))

    def __call__(self, name):
        return self.many.strip() if name == "nits" else self._told.get(name, name)

    def number(self, value, digits=0):
        return figures("{:,.{}f}".format(value, digits), self._language)

    def nits(self, value):
        """A brightness, as finely as it is worth."""
        if value >= 10:
            return self.number(value)
        if value >= 1:
            return self.number(value, 1)
        if value >= 0.01:
            return self.number(value, 2)
        return self.number(value, 4) if value >= 0.00005 else "0"

    def size(self, told):
        """"3840 × 2160 · 10 bits", as the facts have it."""
        return told.replace(" bits", self._bits)

    def with_unit(self, value):
        return self.nits(value) + (self.many if value >= 2 or value == 0 else self.one)

    def percent(self, part):
        return self.number(100 * part, 1) + (" %" if self._language in SPACED else "%")


def fits(sizes, most):
    """The largest of what is made ready that has room, or the smallest there is."""
    return max((size for size in sizes if size <= most), default=min(sizes))


def _ticks(sheet, words, left, right, y, only):
    grid = sheet.ink(GRID)
    for nits in only:
        at = round(y(a.to_pq(nits)))
        sheet.fill(left, at, right - left, 1, grid)
        sheet.text(words.number(nits), left - 8, at, "r17", DIM, "right")


LEVELS = (0, 1, 10, 100, 1000, 10000)
POINTS = 82944  # a picture's, as the strength of a mark is told


def _shades(sheet, colour, count):
    """So many steps from barely seen to that colour."""
    return [sheet.ink(mixed(sheet.panel, colour, (k + 1) / count)) for k in range(count)]


def _strong(count, gain, steps):
    """Which step a point hit so many times has."""
    return min(steps - 1, int(min(1.0, 0.16 + math.log1p(count) * gain) * steps))


_BEHIND = [bytes((ink,)) + bytes(range(1, 256)) for ink in range(256)]  # a line's own points, over one of that colour

# ---- the tools


class _Tool:
    title = side = ""

    def __init__(self, media, words, size, tables):
        """`size`: (wide, high), of the window."""
        self.words, self.t, (self.wide, self.high) = words, tables, size
        self.base = Sheet(media, *size)
        if self.title:
            self.base.name(words(self.title))
        if self.side:
            self.base.text(words(self.side), self.wide - 15, 25, "r18", DIM, "right")
        self.lay(self.base)

    def lay(self, sheet):
        """What does not change."""

    def draw(self, sheet, shown):
        """What does."""

    def parts(self, shown):
        """What does, where the points are finer than those of a display of 1080 lines: over what does not, one sheet for each of areas(),
        None for nothing. What goes by is not in them: the graphics chip makes it (plots.py)."""
        return []

    def sheet(self, shown):
        sheet = self.base.copy()
        self.draw(sheet, shown)
        return sheet

    def png(self, shown):
        return self.sheet(shown).png()


class _Spread(_Tool):
    """A brightness for each column of the picture: the waveform, and each part of the parade."""

    STEPS = 24

    @staticmethod
    def rows_of(places, down):
        """For columns(), of numbers whose `places` go up from 0 to 1 on so many lines: (to which of the lines drawn each number
        belongs, [(where that one is from the top, how many of the window's it takes)])."""
        between = [1.0] + [1 - (one + other) / 2 for one, other in zip(places, places[1:])] + [0.0]
        if down <= 256:
            first = [min(down - 1, int(down * (1 - place))) for place in places]
            ends = [at + 1 for at in first]
        else:  # more lines than there are numbers
            ends = [min(down, max(0, int(down * each))) for each in between]
            first, ends = [min(low, down - 1) for low in ends[1:]], ends[:-1]
        drawn = {}  # {the first line: the end}
        for at, end in zip(first, ends):
            drawn[at] = max(drawn.get(at, 0), end, at + 1)
        found = sorted(drawn)
        return (bytes(found.index(at) for at in first),
                [(at, min(drawn[at], after) - at) for at, after in zip(found, found[1:] + [down])])

    def columns(self, sheet, channel, rows, left, top, wide, high, shades, across, gain):
        """`rows`: rows_of() those numbers. Each column is worked out as a line, all of them turned at once: what is behind
        them is the same from left to right."""
        points, edge, (belongs, places) = sheet.points, sheet.wide, rows
        turned = self.turned(channel, rows, wide, shades, across, gain)
        for k, (first, tall) in enumerate(places):
            line = turned[k :: len(places)]
            if any(line):
                for at in range((top + first) * edge + left, (top + first + tall) * edge + left, edge):
                    points[at : at + wide] = line.translate(_BEHIND[points[at]])

    def turned(self, channel, rows, wide, shades, across, gain):
        """The lines themselves, a point of each after one of the line before."""
        belongs, places = rows
        spread, lines = channel.translate(belongs), len(places)
        columns = min(across, wide)  # those too close to be apart are one
        ends = [round(k * wide / columns) for k in range(columns + 1)]
        times, most = 360 / (len(spread) / columns), len(spread) // across * (across // columns + 1)  # as if it had 360 lines
        marks = self._marks(times, most, gain, tuple(shades))
        turned = []
        for k in range(columns):
            some = range(k * across // columns, (k + 1) * across // columns)
            counted = collections.Counter(spread[some[0] :: across] if len(some) == 1 else b"".join(spread[x::across] for x in some))
            line = bytearray(lines)
            collections.deque(map(line.__setitem__, counted, map(marks.__getitem__, counted.values())), 0)
            turned += [line] * (ends[k + 1] - ends[k])
        return b"".join(turned)

    @staticmethod
    @functools.lru_cache(16)
    def _marks(times, most, gain, shades):
        """The colour of a point hit so many times."""
        return bytes(shades[_strong(count * times, gain, len(shades))] for count in range(most + 1))


class Wave(_Spread):
    """In one of four ways (WAVE, the setting picture_wave): green with its highlights shining, white so too, then each alike everywhere.
    What shines does from HOT[0] nits on, as much as it can from HOT[1]: stronger for as many points, and with a glow around it.
    picture.js and plots.py have the same sums."""

    title, side = "wave", "nits"
    GAIN, HOT = 0.2, (100, 203)
    GREEN = (150, 226, 190), (195, 255, 215), (70, 255, 150)  # a mark, one that shines, the glow
    WHITE = (244, 246, 250), (246, 248, 252), (232, 238, 250)
    # For how strong a mark is, how opaque: the strength that is as much as it can be, the power, and how much that is; then,
    # of the glow, how much there is of what each place has and of what is around it.
    AS_IS = 1.0, 1.0, 1.0
    WAYS = ((GREEN, AS_IS, (0.33, 0.45)), (WHITE, (0.82, 1.35, 0.82), (0.22, 0.3)), (GREEN, AS_IS, None), (WHITE, (0.82, 1.15, 1.0), None))
    # The glow is worked out in square places, so many of them from 0 to 10 000 nits: how much each has of what shines, then the
    # same with those so far around, and how soon that fades.
    CELLS, AROUND, FADE = 64, 3, 5.8
    UPS, GLOWS = 4, 9  # steps of each, without the graphics chip

    @staticmethod
    def opaque(part, strong):
        most, power, much = part
        return much * min(1.0, strong / most) ** power

    @classmethod
    def shining(cls, strong):
        """(how opaque such a mark is where all shines, how much there is of it for the glow)"""
        return min(1.0, strong * 1.77) ** 1.15, min(1.0, strong * 1.95)

    @classmethod
    def up(cls, height):
        """How much it shines at that height, from 0 to 1."""
        low, high = map(a.to_pq, cls.HOT)
        return min(1.0, max(0.0, (height - low) / (high - low)))

    def lay(self, sheet):
        self.left, self.top = 67, 45 + 12
        self.over, self.down = self.wide - 2 - 66 - 14, self.high - 48 - 26
        levels = sorted(LEVELS + (203, 4000)) if self.down > 260 else LEVELS
        _ticks(sheet, self.words, self.left, self.left + self.over, lambda v: self.top + self.down * (1 - v), levels)
        self.inks, self.part, self.glow = self.WAYS[WAVE]
        self.plain = self.part == self.AS_IS and not self.glow  # as a parade is drawn
        self.across = max(2, round(self.CELLS * self.over / self.down))
        self.shades = self._table = None
        self.rows = self.rows_of([code / 255 for code in range(256)], self.down)

    def draw(self, sheet, shown):
        small = shown.small
        if self.glow:
            self._shining(sheet, self.turned(small.curve(), self.rows, self.over, range(1, self.STEPS + 1), small.wide, self.GAIN))
            return
        self.shades = self.shades or [sheet.ink(mixed(sheet.panel, self.inks[0], self.opaque(self.part, (k + 1) / self.STEPS))) for k in range(self.STEPS)]
        self.columns(sheet, small.curve(), self.rows, self.left, self.top, self.over, self.down, self.shades, small.wide, self.GAIN)

    def _shining(self, sheet, turned):
        """Those lines, of how strong each point is, from 1 to STEPS, 0 for none: laid over their glow."""
        points, edge, wide, places = sheet.points, sheet.wide, self.over, self.rows[1]
        lines, tables = [turned[k :: len(places)] for k in range(len(places))], self._tables(sheet)
        rows = [b""] * self.down
        for line, (first, tall) in zip(lines, places):
            rows[first : first + tall] = [line] * tall
        glow = self._glow(rows)
        for line, (first, tall) in zip(lines, places):
            for row in range(first, first + tall):
                at = (self.top + row) * edge + self.left
                around = glow.get(row)
                if around:  # no sum of two is more than a byte
                    line_ = (int.from_bytes(line, "little") + int.from_bytes(around, "little")).to_bytes(wide, "little")
                    points[at : at + wide] = line_.translate(tables[points[at], self._ups[row]])
                elif any(line):
                    points[at : at + wide] = line.translate(tables[points[at], self._ups[row]])

    def _tables(self, sheet):
        """{(what is behind, how much it shines there): the colour of each strength, after which each step of the glow has its own}"""
        if self._table:
            return self._table
        self._ups = [round(self.up(1 - (row + 0.5) / self.down) * self.UPS) for row in range(self.down)]
        found, (ink, hot, glow), steps, least = {}, self.inks, self.STEPS + 1, 1 / self.STEPS
        for row, up in enumerate(self._ups):
            behind = self.base.points[(self.top + row) * self.wide + self.left]
            if (behind, up) in found:
                continue
            colours, part = found.setdefault((behind, up), []), up / self.UPS
            own = [round(one + (other - one) * part) for one, other in zip(ink, hot)]
            much = [(1 - part) * self.opaque(self.part, k * least) + part * self.shining(k * least)[0] for k in range(steps)]
            for around in range(self.GLOWS + 1):
                under = mixed(sheet.inks[behind], glow, sum(self.glow) * around / self.GLOWS) if around else sheet.inks[behind]
                colours += [mixed(under, own, each) if each else under for each in much]
        room = 250 - len(sheet.inks)
        for step in (4, 6, 8, 12, 16, 24, 32, 48):  # as many colours as there is room for
            near = functools.partial(self._near, step)
            if len({near(colour) for colours in found.values() for colour in colours}) <= room:
                break
        self._table = {key: bytes([key[0]] + [sheet.ink(near(colour)) for colour in colours[1:]]).ljust(256, b"\0") for key, colours in found.items()}
        return self._table

    @staticmethod
    def _near(step, colour):
        """One of fewer colours, of the same tint: how far red and blue are from green is kept as well."""
        red, green, blue, *clear = colour
        told = round(green / step) * step
        return tuple(min(255, max(0, each)) for each in (told + round((red - green) / step) * step, told, told + round((blue - green) / step) * step, *(round(each / step) * step for each in clear)))

    def _glow(self, rows):
        """{row: that line of the glow, each step of it STEPS + 1 more}, where there is some: `rows`, all of them from the top."""
        cells, down, across, far = self.CELLS, self.down, self.across, self.AROUND
        low = int(a.to_pq(self.HOT[0]) * cells)
        ends = [k * self.over // across for k in range(across + 1)]
        hot = [bytes(round(255 * self.shining(k / self.STEPS)[1] * up / self.UPS) for k in range(self.STEPS + 1)).ljust(256, b"\0") for up in range(self.UPS + 1)]
        near = {}
        for cell in range(low, cells):
            first, last = int(down * (1 - (cell + 1) / cells)), int(down * (1 - cell / cells))
            these = [rows[row].translate(hot[self._ups[row]]) for row in range(first, max(first + 1, last)) if self._ups[row] and any(rows[row])]
            if these:
                many = 255 * max(1, last - first)
                near[cell] = [sum(sum(line[one:other]) for line in these) / (many * max(1, other - one)) for one, other in zip(ends, ends[1:])]
        if not near:
            return {}
        shares = [math.exp(-each * each / self.FADE) for each in range(-far, far + 1)]
        shares = [each / sum(shares) for each in shares]
        beside = {}
        for cell, line in near.items():
            line = [0.0] * far + line + [0.0] * far
            beside[cell] = [sum(map(operator.mul, shares, line[k : k + 2 * far + 1])) for k in range(across)]
        none, both = [0.0] * across, {}
        for cell in range(min(near) - far, max(near) + far + 1):
            some = [[share * each for each in beside[cell + k]] for k, share in zip(range(-far, far + 1), shares) if cell + k in beside]
            both[cell] = [self.glow[0] * one + self.glow[1] * sum(others) for one, *others in zip(near.get(cell, none), *some)]
        between = []  # each point of a line: the place it is after, and how far on it is to the next
        for x in range(self.over):
            at = min(across - 1.0, max(0.0, (x + 0.5) * across / self.over - 0.5))
            between.append((min(across - 2, int(at)), at - min(across - 2, int(at))))
        lines = {cell: [line[k] + (line[k + 1] - line[k]) * part for k, part in between] for cell, line in both.items()}
        found, empty, times = {}, [0.0] * self.over, self.GLOWS / sum(self.glow)
        for row in range(down):
            at = (1 - (row + 0.5) / down) * cells - 0.5
            cell = math.floor(at)
            one, other, part = lines.get(cell), lines.get(cell + 1), at - cell
            if one or other:
                found[row] = bytes((self.STEPS + 1) * round(times * (p + (q - p) * part)) for p, q in zip(one or empty, other or empty))
        return found


class Parade(_Spread):
    title, side = "parade", "nits"
    INKS, GAIN = ((255, 96, 96), (96, 220, 120), (110, 150, 255)), 0.18

    def lay(self, sheet):
        self.left, self.top = 67, 45 + 12
        self.over, self.down = (self.wide - 2 - 66 - 14 - 24) // 3, self.high - 48 - 52
        _ticks(sheet, self.words, self.left, self.wide - 15, lambda v: self.top + self.down * (1 - v), LEVELS)
        self.shades = [_shades(sheet, ink, self.STEPS) for ink in self.INKS]
        self.rows = self.rows_of([a.to_pq(nits) for nits in self.t.told], self.down)
        for k, name in enumerate(("red", "green", "blue")):
            sheet.text(self.words(name), self.left + k * (self.over + 12) + self.over / 2, self.top + self.down + 17, "r17", INK, "center")

    def draw(self, sheet, shown):
        small = shown.small.few()
        for k, channel in enumerate((small.r, small.g, small.b)):
            self.columns(sheet, channel, self.rows, self.left + k * (self.over + 12), self.top, self.over, self.down,
                         self.shades[k], small.wide, self.GAIN)


class Histogram(_Tool):
    title, side = "histogram", "histogram_side"
    ALL = 2.1e6  # points it is told for, however many are counted: a bar is as high as on the page (scopes.js), which has them

    def lay(self, sheet):
        self.left, self.over = 17, self.wide - 2 - 32
        self.bottom = 45 + self.high - 48 - 34
        self.down = self.high - 48 - 34 - 12
        self.most, self.bins = a.to_pq(a.MOST), min(180, self.over // 5)  # each has a colour of its own
        self.inks = []
        for k in range(self.bins):
            colour = a.heat(a.from_pq((k + 0.5) / self.bins * self.most))
            self.inks.append(sheet.ink([max(c, 46) // 2 * 2 for c in colour]))
        self.of = bytes(min(self.bins - 1, int(code / 255 / self.most * self.bins)) for code in range(256))
        self.places = [self.left + round(k * self.over / self.bins) for k in range(self.bins + 1)]
        sheet.fill(self.left, self.bottom, self.over, 1, sheet.ink(AXIS))
        end = 0
        for nits in (0, 0.1, 1, 10, 100, 1000, 10000):
            at = self.left + a.to_pq(nits) / self.most * self.over
            sheet.fill(at, self.bottom, 1, 6, sheet.ink(AXIS))
            words = self.words.number(nits, 1 if 0 < nits < 1 else 0)
            half = sheet.wide_of(words, "r17") / 2
            at = min(at, self.wide - 15 - half)  # the last one, inside the window
            if at - half > end + 6:  # in a narrow one, 0.1 has no room beside 0
                sheet.text(words, at, self.bottom + 17, "r17", INK, "center")
                end = at + half

    def draw(self, sheet, shown):
        # The picture's 256 numbers for some 120 bars: each bar is told per number, or they would go up and down.
        numbers = collections.Counter(shown.small.few().curve())
        bars, parts = [0.0] * self.bins, self._parts()
        for code, count in numbers.items():
            for bar, part in parts[code]:
                bars[bar] += count * part
        times = self.ALL / max(1, sum(bars))
        highest = math.log1p(max(bars) * times or 1)
        points, edge = sheet.points, sheet.wide
        for k, count in enumerate(bars):
            tall = round(math.log1p(count * times) / highest * self.down)
            mark = bytes((self.inks[k],)) * (self.places[k + 1] - self.places[k] - 1)
            for at in range((self.bottom - tall) * edge + self.places[k], self.bottom * edge + self.places[k], edge):
                points[at : at + len(mark)] = mark

    @functools.lru_cache(None)
    def _parts(self):
        """{number: [(bar, its part of it)]}: a number stands for all from half a step below to half one above."""
        found = {}
        for code in range(256):
            low, high = ((code + d) / 255 / self.most * self.bins for d in (-0.5, 0.5))
            low, high = max(0.0, low), max(0.01, high)
            found[code] = []
            for bar in range(int(low), min(self.bins, int(high) + 1)):
                part = min(high, bar + 1) - max(low, bar)
                if part > 0:
                    found[code].append((bar, part / (high - low)))
            found[code] = found[code] or [(self.bins - 1, 1.0)]
        return found


def moment(when, peak, mean, stated=None):
    """What « Courbe de luminosité » keeps of a picture: when, its two lights, and where they are on the PQ curve; then the
    same of those Dolby Vision tells of it (`stated`: its peak and its average), None if it tells none."""
    return when, peak, mean, a.to_pq(peak), a.to_pq(mean), stated and (*stated, *map(a.to_pq, stated))


# Where the light changes at once, as from one scene to another: from one picture to the next, the average goes so far on the
# PQ curve; it did not move by half as much just before, nor comes back just after (a flash does). picture.js turns().
FAR, NEAR, BETWEEN = 0.04, 0.4, 0.5  # how far; seconds just before and after; and between two of them, at least


def turns(past):
    """When it does so: [when], of moment()s."""
    found, last = [], len(past) - 1
    for i in range(1, last + 1):
        when, before, step = past[i][0], past[i - 1][4], past[i][4] - past[i - 1][4]
        if abs(step) < FAR or when - past[i - 1][0] > NEAR or found and when - found[-1] < BETWEEN:
            continue
        k, j = i - 1, i
        while k and when - past[k][0] < NEAR:
            k -= 1
        while j < last and past[j][0] - when < NEAR:
            j += 1
        if past[j][0] - when < NEAR:
            break  # it is not known yet
        if abs(past[k][4] - before) < abs(step) / 2 and abs(past[j][4] - before) >= FAR:
            found.append(when)
    return found


class Time(_Tool):
    """The lightest point over the average, down to nothing; their lights now are on the scale's right, above them the most
    and the average of all that is shown. In Dolby Vision, what it tells of each picture may be there in place of what is
    measured, or with it, one of the two as thin white lines (Shown.how, the setting picture_curve)."""

    title = "time"
    STEPS, DOT = 16, (59, 66, 79)  # shades of each; the line at a turn
    LONE = 70, 22  # the light of the lightest moment, with its mark, where it is a picture of its own
    _now = _more = None  # the last picture whose numbers are written; the most and the average of all, as they are

    def lay(self, sheet):
        self.left, self.right, self.top = 67, self.wide - 76, 45 + 48
        self.low = self.high - 35
        self.down = self.low - self.top
        _ticks(sheet, self.words, self.left, self.right, lambda v: self.top + self.down * (1 - v), LEVELS)
        if sheet.times > 1:
            _, first, last, side, lone = areas("time", (self.wide, self.high))
            self._own = [sheet.part(*area) for area in (first[:3] + (first[3] + last[3],), side, lone)]
        axis = sheet.ink(AXIS)
        for back in range(0, 61, 5):
            x, long = self.right - back / PAST * (self.right - self.left), 3 if back % 15 else 6
            sheet.fill(x, self.low, 1, long, axis)
            if long == 6:
                sheet.text("−%d s" % back if back else "0 s", x, self.low + 18, "r17", DIM, "center")
        sheet.fill(self.left, self.low, self.right - self.left + 1, 1, axis)
        # Where the points are finer: a sheet of its own for the lines, which come often, with no more points than ever, over all that.
        fine = sheet.times > 1
        self.lines = sheet = Sheet(_Coarse, self.wide, self.high, True, areas("time", (self.wide, self.high))[0]) if fine else sheet
        ground = sheet.inks[0] if fine else sheet.panel
        self.inks, self.white = (sheet.ink(PEAK), sheet.ink(MEAN)), sheet.ink(INK)
        # A column of each colour, from the top to the foot, as it is over the ground, over the scale and at a turn.
        scale = set() if fine else {round(self.down * (1 - a.to_pq(nits))) for nits in LEVELS}
        self.columns = {}
        for turn in (False, True):
            for name, colour, most, strong, foot in (("peak", PEAK, 1300, 0.5, 0.14), ("mean", MEAN, 90, 0.62, 0.1), ("none", None, 0, 0, 0)):
                first, column = self.down * (1 - a.to_pq(most)), bytearray()
                for row in range(self.down):
                    part = min(1.0, max(0.0, (row - first) / (self.down - first)))
                    under = GRID if row in scale else self.DOT if turn and row % 6 < 2 else ground
                    much = strong + (foot - strong) * round(part * self.STEPS) / self.STEPS
                    column.append(0 if colour is None and under is ground else sheet.ink(mixed(under, colour, much) if colour else under))
                self.columns[turn, name] = bytes(column)

    def _heads(self, sheet, own, white):
        """The names over the scale. Gives back where the light of each goes, and whether there is room for more beside."""
        words, wide = self.words, lambda text, size: sheet.wide_of(text, size)
        names = [words(name) + (" L1" if own else "") for name in ("peak", "mean")]
        most = words("time_max") % words.number(1000), words("time_mean") % (60, words.number(100))
        need = [20 + wide(name, "r17") + wide(words.with_unit(1000), "b19") for name in names]
        room = self.wide - 30 - sum(need)
        beside = not white and room >= 30 + sum(10 + wide(text, "r17") for text in most)
        y, x, found = 63, 15, []
        if white:
            word, told = words("measured") if own else "L1", " / ".join(map(words.nits, white))
            long = 27 + wide(word, "r17") + wide(told, "b19")
            y = 63 if room >= long + 36 else 25  # else beside the title, in a narrow window
            at = self.wide - 15 - wide(told, "b19")
            sheet.text(told, at, y, "b19", INK)
            at -= 6 + wide(word, "r17")
            sheet.text(word, at, y, "r17", DIM)
            sheet.fill(at - 21, y - 1, 15, 2, sheet.ink(INK))
        if y == 63:
            sheet.text(words("time_side"), self.wide - 15, 25, "r18", DIM, "right")
        for name, colour, more in zip(names, (PEAK, MEAN), most):
            sheet.fill(x, 53, 4, 20, sheet.ink(colour))
            found.append(sheet.text(name, x + 12, 63, "r17", DIM) + 8)
            x = found[-1] + wide(words.with_unit(1000), "b19") + (40 + wide(more, "r17") if beside else min(24, max(10, room)))
        return found, beside

    def draw(self, sheet, shown):
        self._draw(shown, sheet, sheet, sheet)

    def parts(self, shown):
        self._lone, lines, (head, beside) = None, self.lines.copy(), (part.copy() for part in self._own[:2])
        self._draw(shown, lines, head, beside)
        return [lines, *head.cut(2), beside, self._lone]

    def _draw(self, shown, sheet, head, side):
        """The lines on the first of these sheets, what is over them on the second, the numbers at their right on the third."""
        words, how = self.words, shown.how if any(each[5] for each in shown.past) else 0
        own = how % 2 == 1  # Dolby Vision's in colour
        # Of each: when, the two in colour, where they are on the curve, and where the two in white are
        past = [(each[0], *(each[5] if own else each[1:5]), how > 1 and (each[3:5] if own else each[5] and each[5][2:]) or None)
                for each in shown.past if each[5] or not own]
        now = self._now = shown.past[-1] if shown.past and (shown.fresh or not self._now) else self._now  # what is written
        heads, beside = self._heads(head, own, past and how > 1 and (now[1:3] if own else now[5] and now[5][:2]))
        if not past:
            return
        now = own and now[5] or now[1:3]
        points, edge, over, corner = sheet.points, sheet.edge, self.right - self.left, sheet._first(self.left, self.top)
        # Each moment has a column of its own, the same for as long as it is shown: what goes by does not flicker.
        pace = over / PAST
        first, lights, whites = over - int(past[-1][0] * pace), [None] * (over + 1), [None] * (over + 1)
        for when, _, _, peak, mean, white in past:
            x = first + int(when * pace)
            if x >= 0:
                lights[x] = max(peak, lights[x][0]) if lights[x] else peak, mean
                if white:
                    whites[x] = max(white[0], whites[x][0]) if whites[x] else white[0], white[1]
        turned, rows, whites = {first + int(when * pace) for when in turns(shown.past)}, self._rows(lights), self._rows(whites)
        for x, row in enumerate(rows[:-1]):
            if row is None:
                continue
            at, turn, (high, low) = corner + x, x in turned, row
            if turn:
                points[at : at + high * edge : edge] = self.columns[turn, "none"][:high]
            points[at + high * edge : at + low * edge : edge] = self.columns[turn, "peak"][high:low]
            points[at + low * edge : at + self.down * edge : edge] = self.columns[turn, "mean"][low:]
        for which, ink in enumerate(self.inks):
            before = None
            for x, row in enumerate(rows):
                if row is None:
                    continue
                low, high = sorted((row[which], row[which] if before is None else before))
                at, many, before = corner + low * edge + x, high - low + 2, row[which]
                points[at : at + many * edge : edge] = points[at + 1 : at + 1 + many * edge : edge] = bytes((ink,)) * many
        for which in (0, 1):
            before = None
            for x, row in enumerate(whites):
                if row is None:
                    continue
                low, high = sorted((row[which], row[which] if before is None else before))
                at, many, before = corner + low * edge + x, high - low + 1, row[which]
                points[at : at + many * edge : edge] = bytes((self.white,)) * many
        most = max(past, key=lambda each: each[1])
        at = max(0, first + int(most[0] * pace))
        if at < over - 12:  # else it is now, or nearly
            told = words.nits(most[1])
            wide = 12 + math.ceil(head.wide_of(told, "b14"))
            near = whites[max(0, at - wide) : at + 7] if at + wide > over else whites[max(0, at - 6) : at + wide]
            self._mark(sheet, self.left + at, self.top + min([round(self.down * (1 - most[3]))] + [row[0] for row in near if row]), told)
        # Each now at the end of its line, pointed at as on the heat map's scale; what is written, never over the other.
        ends = high, low = [self.top + y for y in rows[-1]]
        if low - high < 20:
            middle = (low + high) / 2
            high, low = middle - 10, middle + 10
        high = min(max(high, self.top), self.low - 23)
        low = min(max(low, high + 20), self.low - 3)
        for tip, y, nits, colour in ((ends[1], low, now[1], MEAN), (ends[0], high, now[0], PEAK)):
            _point_at(side, colour, self.right + 2, tip + 1, 0.74)
            side.text(words.nits(nits), self.right + 18, round(y) + 1, "b16", INK)
        if shown.fresh or not self._more:
            gone = [(min(1.0, each[0] - before[0]), each[2]) for before, each in zip(past, past[1:])]
            seconds = sum(part for part, _ in gone)
            mean = sum(part * nits for part, nits in gone) / seconds if seconds else past[-1][2]
            self._more = words("time_max") % words.nits(most[1]), words("time_mean") % (max(1, round(min(PAST, seconds))), words.nits(mean))
        for x, nits, more in zip(heads, now, self._more):
            x = head.text(words.with_unit(nits), x, 63, "b19", INK)
            if beside:
                head.text(more, x + 10, 63, "r17", DIM)

    def _rows(self, lights):
        """Where the two lines are in each column: as in the one before where none is told."""
        rows, last = [], None
        for light in lights:
            last = tuple(min(self.down - 1, round(self.down * (1 - v))) for v in light) if light else last
            rows.append(last)
        return rows

    def _mark(self, sheet, x, y, words):
        """Over the lightest moment: a point downwards, its light beside."""
        left = x + 12 + self.base.wide_of(words, "b14") > self.right
        if sheet.times < self.base.times:
            sheet = self._lone = self._own[2].copy()
            sheet.area = x + 6 - self.LONE[0] if left else x - 6, y - 20, *self.LONE
        rows, times = [], sheet.times
        for row in range(8 * times):
            parts = (round(4 * min(1.0, max(0.0, 0.5 + times * (5 - 5 * ((row + 0.5) / times - 0.5) / 8 - abs((column + 0.5) / times - 5.5))))) / 4
                     for column in range(11 * times))
            rows.append([mixed(sheet.panel, INK, part) if part else None for part in parts])
        sheet.stamp(rows, x - 5, y - 12)
        sheet.text(words, x - 10 if left else x + 10, y - 9, "b14", INK, "right" if left else "left")


class Cie(_Tool):
    """How far the colours go: the spaces, as large as they can be beside their numbers, which are at the same place in all four of
    them (DIAGRAM, the setting picture_cie): CIE 1931, then 1976, on the window's own ground, then both on the colours themselves."""

    title = "cie"
    STEPS = 3
    LEFT = 160  # where it may begin
    # CIE 1931 and 1976, as picture.bin names them. Its two numbers of a colour from X, Y and Z: the first two of these three sums,
    # each divided by the third; X, Y and Z again, all as many times larger, from those two and 1; and the widest space's own: the
    # least across and up, then the most.
    KINDS = (("xy", (1, 0, 0, 0, 1, 0, 1, 1, 1), (1, 0, 0, 0, 1, 0, -1, -1, 1), (0.131, 0.046, 0.708, 0.797)),
             ("uv", (4, 0, 0, 0, 9, 0, 1, 15, 3), (9, 0, 0, 0, 4, 0, -3, -20, 12), (0.0556, 0.1258, 0.5566, 0.5868)))

    def lay(self, sheet):
        name, self.of_xyz, self.to_xyz, (left, low, right, top) = self.KINDS[DIAGRAM % 2]
        room = self.wide - 14 - self.LEFT
        name += "%d" % fits(sheet.media.told["cies"][name], min((self.high - 20) / (top - low), room / (right - left)))
        told = sheet.media.told["shapes"][name]
        wide, high = (told[each] // sheet.times for each in ("wide", "high"))
        x, y = self.LEFT + (room - wide) // 2, (self.high - high) // 2
        left, base, size = sheet.shape(name + "+" * (DIAGRAM > 1), x, y)
        self.place, self.box = (x + left, y + base, size), (x, y, wide, high)
        for value, across, down, align in told["numbers"]:
            if y + down < self.high - 14:
                sheet.text(self.words.number(value, 1), x + across, y + down, "r16", DIM, align)
        sheet.name(self.words(self.title))
        self.rows = self.rows_in(self.high, NAMES)
        for ink, space, at in zip(SPACE_INKS, a.SPACES, self.rows):
            sheet.fill(15, at - 2, 24, 4, sheet.ink(ink))
            sheet.text(space, 49, at, "r18", INK)
        self.over, self.cells = sheet.runs("spaces-" + name, x, y), None
        if sheet.times > 1:  # over what goes by
            self._lines, *self._own = (sheet.part(*area) for area in areas("cie", (self.wide, self.high), None, NAMES))
            for at, line in self._lines.runs("spaces-" + name, x, y):
                self._lines.points[at : at + len(line)] = line

    @staticmethod
    def rows_in(high, named):
        """Where the spaces' names are, in a window so high."""
        first = 72 if named else 30
        return [first + k * min(78, (high - first - 78) // 2) for k in range(len(a.SPACES))]

    def parts(self, shown):
        found = [part.copy() for part in self._own]
        for each in found:
            self.written(each, shown)
        return [self._lines] + found

    def over_all(self):
        """The spaces' outlines alone, over the colours: 0 where there is nothing of them."""
        points = bytearray(len(self.base.points))
        for at, line in self.over:
            points[at : at + len(line)] = line
        return points

    def _places(self):
        """Where each colour goes, 0 for none: those of one place are shown as one of them."""
        (left, base, size), self.cells, self.of, self._marks = self.place, [0] * 65536, {}, {}
        for number, place in enumerate(self.t.colours()[1]):
            if place:
                across, up, whole = a.by(self.of_xyz, *place, 1 - sum(place))
                at = self.cells[number] = int(base - up / whole * size) * self.wide + int(left + across / whole * size)
                self.of[at] = number

    def written(self, sheet, shown):
        """The numbers alone."""
        for at, part in zip(self.rows, shares(shown.said)):
            sheet.text(self.words.percent(part), 49, at + 26, "r22", INK)

    def draw(self, sheet, shown):
        if self.cells is None:
            self._places()
        points, edge = sheet.points, sheet.wide
        few = shown.small.few()
        times = POINTS / few.count
        for at, count in collections.Counter(map(self.cells.__getitem__, few.ratios())).items():
            if at:  # a point and those around it
                mark = self._mark(sheet, self.of[at], _strong(count * times, 0.24, self.STEPS))
                for line in (at - edge, at, at + edge):
                    points[line - 1 : line + 2] = mark
        for at, line in self.over:
            points[at : at + len(line)] = line
        self.written(sheet, shown)

    def _mark(self, sheet, number, step):
        """Three points of that colour, as light as it can be."""
        key = number, step
        if key not in self._marks:
            x, y = self.t.colours()[1][number]
            from_xyz = 1.7167, -0.3557, -0.2534, -0.6667, 1.6165, 0.0158, 0.0176, -0.0428, 0.9421
            light = [max(0.0, v) for v in a.by(a.TO_709, *a.by(from_xyz, x, y, 1 - x - y))]
            # In three steps a channel: 37 - 8 = 19 colours at the edge of the cube, in three strengths.
            colour = [round(((v / max(light)) ** (1 / 1.8)) * 4) / 4 * 255 for v in light]
            self._marks[key] = bytes((sheet.ink(mixed(sheet.panel, colour, 0.62 + 0.19 * step)),)) * 3
        return self._marks[key]


class Vector(_Tool):
    title = "vector"
    STEPS, PARTS = 3, 8

    def lay(self, sheet):
        head = HEAD if NAMES else 6  # nothing else is above it
        self.r = fits(sheet.media.told["rings"], min((self.high - head - 2) / 2 - 22, self.wide / 2 - 42))
        x, y = self.wide // 2 - self.r - 2, head + round((self.high - head - 2) / 2) - 4 - self.r
        self.cx, self.cy = (at + more for at, more in zip((x, y), sheet.shape("rings%d" % self.r, x, y)))
        sheet.name(self.words(self.title))
        kr, kb = a.COEFFICIENTS["2020" if self.t.wide else "709"]
        self.zoom = 2.6 if self.t.kind != "sdr" else 1.4
        blue, red = 2 * self.zoom / (2 * (1 - kb)), 2 * self.zoom / (2 * (1 - kr))  # 1 is the outer ring
        kg = 1 - kr - kb
        u, v = [-kr * blue, -kg * blue, (1 - kb) * blue], [(1 - kr) * red, -kg * red, -kb * red]
        self.blue, self.red = u, v
        # How far right, and how far down, in points, 1024 up, so that each table stays above 0.
        self.tables = [[a._pair((1024 if k else 0) + part * sign * self.r * code / 255 + (512 if not k else -256)
                                for code in range(256)) for k, part in enumerate(parts)] for parts, sign in ((u, 1), (v, -1))]
        self.near = bytes(value - 2048 + 128 if 1 <= value - 2048 + 128 <= 255 else 0 for value in range(4096))
        inks, n = [], self.PARTS
        for row in range(n):
            for column in range(n):
                x, y = (column + 0.5) / n * 2 - 1, 1 - (row + 0.5) / n * 2
                colour = [255 * min(1, max(0, c)) for c in (0.62 + y * 1.1, 0.62 - x * 0.25 - y * 0.45, 0.62 + x * 1.1)]
                inks.append([bytes((sheet.ink(mixed(sheet.panel, colour, (k + 1.5) / (self.STEPS + 0.5))),)) * 2 for k in range(self.STEPS)])
        self.inks, self._known = inks, {}
        for name, r, g, b in (("R", 1, 0, 0), ("Y", 1, 1, 0), ("G", 0, 1, 0), ("C", 0, 1, 1), ("B", 0, 0, 1), ("M", 1, 0, 1)):
            x, y = (sum(p * c for p, c in zip(parts, (r, g, b))) for parts in (u, v))
            far = math.hypot(x, y)
            sheet.text(self.words.hues.get(name, name), self.cx + x / far * (self.r + 13), self.cy - y / far * (self.r + 13), "r17", INK, "center")

    def draw(self, sheet, shown):
        small = shown.small.few()
        channels = small.r, small.g, small.b
        both = bytearray(2 * small.count)
        both[0::2] = a._looked_up(self.near, a._added(small.count, *zip(channels, self.tables[0])))
        both[1::2] = a._looked_up(self.near, a._added(small.count, *zip(channels, self.tables[1])))
        points, edge, known = sheet.points, sheet.wide, self._known
        strong = [_strong(count * 0.75 * POINTS / small.count, 0.2, self.STEPS) for count in range(64)]
        for number, count in collections.Counter(memoryview(bytes(both)).cast("H")).items():
            if number not in known:
                known[number] = self._place(number, edge)
            at, marks = known[number]
            if at:
                mark = marks[strong[min(63, count)]]
                points[at : at + 2] = mark
                points[at + edge : at + edge + 2] = mark

    def _place(self, number, edge):
        """(where that colour goes, 0 for nowhere; its marks, from the faintest)"""
        x, y, r, n = (number & 255) - 128, (number >> 8) - 128, self.r, self.PARTS
        if not number & 255 or not number >> 8 or x * x + y * y >= r * r:
            return 0, None
        column, row = min(n - 1, int((x / r + 1) / 2 * n)), min(n - 1, int((y / r + 1) / 2 * n))
        return int(self.cy + y) * edge + int(self.cx + x), self.inks[row * n + column]


class Facts(_Tool):
    title = "facts"
    LINE = 24  # a row's height, at least
    LONGEST = 10000  # nits, as wide as any other: nothing moves when a brightness changes

    def __init__(self, *what):
        super().__init__(*what)
        self._first = self.base, self.wide, self.high
        self._said, self._parts = (), []

    def parts(self, shown):
        """All of it: nothing goes by between it and its ground. Those with a row that is another are drawn again."""
        base = self._sized(shown)
        told, rows = fact_rows(shown.facts, shown.found, shown.most, self.words)
        said = [(shown.facts.get("name"), shown.facts.get("size")), *told, None, *rows]
        whole = len(said) != len(self._said) or (self._parts[0].wide, self._parts[0].high) != (self.wide, self.high)
        step = min(48, (self.high - HEAD - 4) / (len(said) - 1))
        new = [(0, HEAD) if not k else (HEAD + (k - 1) * step - 2, HEAD + k * step + 2) for k, each in enumerate(said) if whole or each != self._said[k]]
        parts, self._said = self._parts if not whole else [None] * ROWS, said
        for k, blank in enumerate(base.cut(ROWS) if new else ()):
            _, top, _, high = blank.area
            if any(first < top + high and last > top for first, last in new):
                self.draw(blank, shown)
                parts[k] = blank
        self._parts = parts
        return parts

    def sheet(self, shown):
        self._sized(shown)
        return super().sheet(shown)

    def _sized(self, shown):
        """Drawn larger where there is no room for its rows: it is as much smaller once it is in its box."""
        base, wide, high = self._first
        need = self._need(shown)
        times = max(1.0, need[0] / wide, need[1] / high)
        size = (round(wide * times), round(high * times)) if times > 1 else (wide, high)
        if size != (self.wide, self.high):
            (self.wide, self.high), self.base = size, base
            if times > 1:
                self.base = Sheet(base.media, *size)
                self.base.name(self.words(self.title))
        return self.base

    def _need(self, shown):
        """How wide and how high it is to be, for those rows."""
        told, rows = fact_rows(shown.facts, shown.found, shown.most, self.words)
        wide = lambda words, size="r18": self.base.wide_of(words, size)  # noqa: E731
        name = lambda one, badge: 15 + wide(one) + (17 + wide(badge, "b14") if badge else 0)  # noqa: E731
        lit = lambda value: max(wide(value), wide(self.words.with_unit(self.LONGEST)) if value[:1].isdigit() else 0)  # noqa: E731
        lines = [(wide(self.words(self.title), "b20") + 15 if NAMES else 0) + 46 + wide(shown.facts.get("name", ""), "b19")]
        lines += [name(one, badge) + 16 + wide(value) + 15 for one, badge, value in told]
        lines += [name(one, badge) + 16 + lit(announced) + 165 for one, badge, announced, _ in rows]
        return max(lines), HEAD + 4 + self.LINE * (len(told) + 1 + len(rows))

    def draw(self, sheet, shown):
        told, rows = fact_rows(shown.facts, shown.found, shown.most, self.words)
        x = self.wide - 15
        first = x - (200 if self.wide > 600 else 150)  # where what is announced ends
        size, kind = shown.facts.get("size") and " · " + self.words.size(shown.facts["size"]), shown.facts.get("name", "")
        name = sheet.wide_of(self.words(self.title), "b20") if NAMES else 0
        if size and name + sheet.wide_of(kind, "b19") + sheet.wide_of(size, "r18") < self.wide - 46:
            x -= sheet.wide_of(size, "r18")
            sheet.text(size, x, 25, "r18", DIM)
        sheet.text(kind, x, 25, "b19", INK, "right")
        lines = len(told) + 1 + len(rows)
        step = min(48, (self.high - HEAD - 4) / max(lines, 1))
        y, rule = HEAD + step / 2, sheet.ink((35, 39, 47))
        for k in range(1, lines + (step == 48)):
            sheet.fill(1, HEAD + round(k * step), self.wide - 2, 1, rule)
        for name, badge, value in told:
            self._name(sheet, name, badge, y)
            sheet.text(value, self.wide - 15, y, "r18", INK, "right")
            y += step
        for words, right in ((self.words("announced"), first), (self.words("measured"), self.wide - 15)):
            sheet.text(words, right, y, "r17", DIM, "right")
        for name, badge, announced, measured in rows:
            y += step
            self._name(sheet, name, badge, y)
            sheet.text(announced, first, y, "r18", INK, "right")
            sheet.text(measured, self.wide - 15, y, "r18", INK, "right")

    def _name(self, sheet, name, badge, y):
        x = sheet.text(name, 15, y, "r18", DIM)
        if badge:
            wide, ink = round(sheet.wide_of(badge, "b14")) + 10, sheet.ink((74, 81, 96))
            x, top = round(x) + 7, round(y) - 9
            for at, up, across, down in ((x, top, wide, 1), (x, top + 18, wide, 1), (x, top, 1, 19), (x + wide - 1, top, 1, 19)):
                sheet.fill(at, up, across, down, ink)
            sheet.text(badge, x + 5, y, "b14", (201, 207, 218))


def fact_rows(facts, found, most, words):
    """([(name, badge, value)], [(name, badge, announced, measured)]): what the video says of itself, beside what
    is measured. `most`: the highest peak and the highest mean since the video started."""
    def nits(value):
        return words.with_unit(value) if value is not None else "–"

    told, rows = [], []
    dovi = facts.get("dovi")
    if dovi:
        profile = dovi.get("profile", "") + (" " + dovi["layer"] if dovi.get("layer") else "") + (" → " + dovi["to"] if dovi.get("to") else "")
        if dovi.get("made"):  # by the box: the video itself is what its name says
            profile = ("Dolby Vision " + profile).strip()
        told.append((words("converted" if dovi.get("made") else "profile"), "", ", ".join(filter(None, (profile, dovi.get("version"))))))
    if facts.get("mastering"):
        low, high = facts["mastering"]
        told.append((words("mastering"), "", ", ".join(filter(None, (
            words("range") % (words.nits(low), nits(high)), facts.get("primaries"))))))
    if dovi and dovi.get("active"):
        told.append((words("active"), "L5", "%d × %d" % tuple(dovi["active"])))
    reach = "Rec.2020" if found["more"] > 0.001 else "P3" if found["p3"] > 0.001 else "Rec.709"
    if dovi and dovi.get("l1"):
        low, mean, peak = dovi["l1"]
        rows += [(words("peak"), "L1", nits(peak), nits(found["peak"])), (words("mean"), "L1", nits(mean), nits(found["even"])),
                 (words("lowest"), "L1", nits(low), nits(found["low"]))]
    badge = "L6" if dovi and dovi.get("l6") else ""
    rows += [("MaxCLL", badge, nits(facts.get("cll")), nits(most[0])), ("MaxFALL", badge, nits(facts.get("fall")), nits(most[1])),
             (words("colours"), "", facts.get("primaries") or "–", reach)]
    if not dovi:
        rows += [(words("out_709"), "", "", words.percent(found["p3"] + found["more"])),
                 (words("out_p3"), "", "", words.percent(found["more"]))]
    return told, rows


TILES, ROWS = 4, 8  # so many pictures for a scale, for the facts


def areas(name, size, view=None, named=True):
    """What changes of that window, where what it is drawn with is finer than a display of 1080 lines has (load()): [(left, top, wide, high),
    in it as it is drawn], from the one under the others up. Each is a picture of its own over the window's, which stays: Kodi has the
    fewest points to load. The last of "time" goes about."""
    wide, high = size
    rows = lambda left, top, wide, high, many: [  # noqa: E731
        (left, top + high * k // many, wide, high * (k + 1) // many - high * k // many) for k in range(many)]
    if name == "window":
        left, top, _, down = picture_in(wide, high)
        bar = (left - 41, top - 2, 38, down + 4) if view == "heat" else (left - 110, top, 90, down)
        return [(max(2, wide - 640), 8, min(wide - 4, 638), 36)] + rows(*bar, TILES)
    if name == "cie":
        return [(0, 0, wide, high)] + [(45, at + 13, Cie.LEFT - 53, 26) for at in Cie.rows_in(high, named)]
    if name == "time":
        left, right, top, low = 67, wide - 76, 93, high - 35
        return [(left, top, right - left + 2, low - top + 3), (2, 8, wide - 4, 35), (2, 43, wide - 4, 35), (right + 1, 78, wide - right - 3, high - 80), (0, 0, *Time.LONE)]
    if name in ("scale", "facts"):
        return rows(0, 0, wide, high, TILES if name == "scale" else ROWS)
    return []


KIND = {"wave": Wave, "cie": Cie, "histogram": Histogram, "time": Time, "parade": Parade, "vector": Vector, "facts": Facts}


# ---- the picture itself, its scale and its title


def _scale(sheet, words, x, y, high):
    """The heat map's colours, the lightest up: its numbers at the left. Gives back where a brightness is, and where its colours
    are for _unlit(). Ten times as much is always as far up, down to the first colour; no light at all, which has no such
    place, is at its foot."""
    first = a.SCALE[0][0]
    low, top, foot, bottom = math.log(first), math.log(a.MOST), max(14, round((high - 20) * 0.05)), y + high - 10
    over = high - 20 - foot

    def at(nits):
        if nits < first:
            return bottom - foot * a.to_pq(nits) / a.to_pq(first)
        return bottom - foot - over * (math.log(min(nits, a.MOST)) - low) / (top - low)

    bar, inks, rows = x + SIDE - 40, {}, []
    for row in range(over + foot):
        step = round(150 * row / over) if row < over else 151 + round(8 * (row - over + 1) / foot)
        if step not in inks:  # of its own, not Sheet.ink()'s: they get darker, and no other of that colour with them
            inks[step] = len(sheet.inks)
            sheet.inks.append(a.heat(math.exp(top - (top - low) * step / 150) if step < 151 else a.from_pq(a.to_pq(first) * (1 - (step - 151) / 8))))
        rows.append(inks[step])
        sheet.fill(bar, y + 10 + row, 18, 1, inks[step])
    for edge in ((bar, bottom - foot, 1, foot), (bar + 17, bottom - foot, 1, foot), (bar, bottom - 1, 18, 1)):
        sheet.fill(*edge, sheet.ink(GRID))  # or that end of it would not be seen
    for nits in (0, 0.1, 1, 10, 100, 400, 1000, 4000, 10000):
        sheet.fill(bar - 6, at(nits) - (nits == 0), 6, 1, sheet.ink(DIM))
        if nits in (400, 4000) and at(nits) - at(2.5 * nits) < 19:
            continue  # too low a scale for these too
        sheet.text(words.number(nits, 1 if 0 < nits < 1 else 0), bar - 11, at(nits), "r17", INK, "right")
    return at, (bar, y + 10, rows)


def _unlit(sheet, strip, line):
    """The scale's colours above that line, where the picture has none, much darker. The last thing done to a sheet: its colours
    are its own from then on."""
    bar, top, rows = strip
    up = max(0, min(len(rows), round(line) - top))
    dark = lambda ink: tuple(round(each * UNLIT) for each in sheet.inks[ink][:3])  # noqa: E731
    inks = list(sheet.inks)
    for ink in set(rows[:up]):
        inks[ink] = dark(ink)
    if 0 < up < len(rows) and rows[up] == rows[up - 1]:  # that line is within one: what is under it stays as it was
        inks[rows[up]] = sheet.inks[rows[up]]
        first = rows.index(rows[up])
        sheet.fill(bar, top + first, 18, up - first, len(inks))
        inks.append(dark(rows[up]))
    sheet.inks = inks


@functools.lru_cache(None)
def _arrow(colour, panel, size=1.0, times=1):
    """A mark that points left at the scale, 17 x 22 at that size, its edge white: rows of colours, None for nothing (Sheet.stamp())."""
    wide, half = 14 * size, 9 * size
    middle, columns = math.ceil(half + 2), (math.ceil(wide) + 3) * times
    spots = [(k + 0.5) / 4 / times for k in range(4 * columns)]  # sixteen in a point

    def inside(y, less):  # a triangle: its point at (1, middle), its base at 1 + wide, `half` up and down; how many of each column's are
        first = bisect.bisect_left(spots, 1 + less * 1.9 + abs(y - middle) * wide / half)
        return [max(0, min(end, 4 * k + 4) - max(first, 4 * k)) for end in (bisect.bisect_right(spots, 1 + wide - less),) for k in range(columns)]

    known, rows = {}, []
    for row in range(2 * middle * times):
        found = ([sum(each) for each in zip(*(inside((row + (j + 0.5) / 4) / times, less) for j in range(4)))] for less in (-0.75, 0.75))
        line = []
        for each in zip(*found):
            if each[0] and each not in known:
                white, own = (round(count / 4) / 4 for count in each)
                known[each] = mixed(mixed(panel, (255, 255, 255), white), colour, own)
            line.append(known[each] if each[0] else None)
        rows.append(line)
    return rows


def _dot(sheet, colour, x, y):
    """A round mark, 10 across, from `x`, its middle at `y`."""
    rows, times = [], sheet.times
    for row in range(10 * times):
        insides = (sum(math.hypot((column + (i + 0.5) / 4) / times - 5, (row + (j + 0.5) / 4) / times - 5) <= 5 for i in range(4) for j in range(4))
                   for column in range(10 * times))
        rows.append([mixed(sheet.panel, colour, round(inside / 4) / 4) if inside else None for inside in insides])
    sheet.stamp(rows, x, y - 5)


def _from(low, high, so):
    """The first from which on it is `so`, up to `high`."""
    while low < high:
        middle = (low + high) // 2
        low, high = (low, middle) if so(middle) else (middle + 1, high)
    return low


@functools.lru_cache(None)
def _space(k, panel, times=1):
    """The mark of a space (SPACE_SIZES), 22 x 24: rows of colours, None for nothing."""
    foot, whole, columns = 20.5, 19.0, 22 * times
    spots = [(i + 0.5) / 4 / times for i in range(4 * columns)]  # sixteen in a point

    def corners(side):
        return (11 - side / 2, foot), (11 + side / 2, foot), (11 - 0.08 * side, foot - 0.9 * side)

    def inside(y, points):
        def told(x):
            return all((x - ax) * (by - ay) - (y - ay) * (bx - ax) >= 0 for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1]))

        (left, _), (right, _), (top, high) = points
        return [(told, top + ((left + right) / 2 - top) * min(1, max(0, (y - high) / (foot - high))))]

    def beside(y, points):  # on its line, one side after the other
        for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1]):
            wide, high = bx - ax, by - ay

            def told(x):
                along = min(1.0, max(0.0, ((x - ax) * wide + (y - ay) * high) / (wide * wide + high * high)))
                return math.hypot(x - ax - along * wide, y - ay - along * high) <= 0.55

            yield told, ax + wide * min(1, max(0, (y - ay) / high if high else 0))

    def counted(shape, points, row):
        found = [0] * columns
        for j in range(4):
            line = bytearray(4 * columns)
            for told, x in shape((row + (j + 0.5) / 4) / times, points):  # each in one piece on that line, around `x` if anywhere
                at = bisect.bisect_left(spots, x)
                first, last = _from(0, at, lambda k: told(spots[k])), _from(at, len(spots), lambda k: not told(spots[k]))
                line[first:last] = b"\1" * (last - first)
            found = [so_far + line.count(1, 4 * column, 4 * column + 4) for column, so_far in enumerate(found)]
        return found

    largest, own = corners(whole), corners(whole * SPACE_SIZES[k])
    line, ink, known, rows = (150, 157, 172), INK if k else (150, 157, 172), {(0, 0): None}, []
    for row in range(24 * times):
        both = list(zip(counted(beside, largest, row), counted(inside, own, row)))
        for each in set(both).difference(known):
            one, two = (round(8 * count / 16) / 8 for count in each)
            known[each] = mixed(mixed(panel, line, one * 0.6), ink, two)
        rows.append([known[each] for each in both])
    return rows


def _space_at(sheet, k, x, y):
    """That mark, from `x` on, its middle at `y`."""
    sheet.stamp(_space(k, sheet.panel, sheet.times), x, y - 12)


def _point_at(sheet, colour, x, y, size=1.0):
    rows, times = _arrow(colour, sheet.panel, size, sheet.times), sheet.times
    sheet.stamp(rows, x, round(times * y) / times - len(rows) // (2 * times))


def shares(found):
    """Parts of the picture in each space and in none before it: 1 in all, once each is written with one digit."""
    p3, more = round(found["p3"], 3), round(found["more"], 3)
    return 1 - p3 - more, p3, more


def _shares(sheet, words, x, y, high, found):
    """« Couleurs étendues »: how much of the picture is in each space, the widest up."""
    bar, low, top = x + SIDE - 40, 0.0, y + 10
    p3, more = found["p3"], found["more"]
    after = 3  # names yet to come
    for name, part, colour in zip(("2020", "P3", "709"), (more, p3, 1 - p3 - more), reversed(SPACES[REAL])):
        tall, after = (high - 20) * part, after - 1
        sheet.fill(bar, top, 18, max(3, tall - 2), sheet.ink(colour))
        at = min(max(low, top + min(tall / 2, 24), y + 18), y + high - 10 - 22 * after)  # with room under it for the next ones
        sheet.text(name, bar - 11, at, "r17", INK, "right")
        low, top = at + 22, top + tall


def _numbers(words, view, found):
    """What is measured now: [(its colour, its name, its number)]."""
    if view == "wide":
        return [(colour, name, words.percent(part)) for colour, name, part in zip(SPACES[REAL], a.SPACES, shares(found))]
    return [(PEAK, words("peak"), words.nits(found["peak"]) + words.many), (MEAN, words("mean"), words.nits(found["mean"]) + words.many)]


def _now(sheet, words, view, found, right, y):
    """At the right of the title: what is measured now."""
    for k, (colour, name, value) in reversed(list(enumerate(_numbers(words, view, found)))):
        right -= sheet.wide_of(value, "b19")
        sheet.text(value, right, y, "b19", INK)
        right -= sheet.wide_of(name, "r18") + 8
        sheet.text(name, right, y, "r18", DIM)
        if view == "wide" and NAMES and sheet.wide < 700:  # no room for the colours: they are beside the picture, on the scale
            right -= 24
            continue
        if view == "wide" and REAL:
            right -= 30
            _space_at(sheet, k, round(right), y)
        else:
            right -= 22
            sheet.fill(right, y - 6, 13, 13, sheet.ink(colour))
        right -= 24


class Window:
    """The picture's window: its ground, with the title, the scale and what is measured. The picture itself is
    another control over it, where picture_in() says."""

    def __init__(self, media, words, view, size=(WIDE, PICTURE_HIGH), through=False):
        """`through`: there is nothing at all where the picture is, which the video chip draws behind."""
        self.words, self.view = words, view
        self.base = Sheet(media, *size)
        self.base.name(words(view))
        left, self.top, wide, self.high = picture_in(*size)
        self.left = left - SIDE - 1
        self.base.fill(left, self.top, wide, self.high, self.base.ink((0, 0, 0, 0) if through else (0, 0, 0)))  # beside a video that is wider or narrower
        self.at, self.strip = _scale(self.base, words, self.left, self.top, self.high) if view == "heat" else (None, None)
        if media.times > 1:
            title, *rows = areas("window", size, view)
            (x, y, wide, _), (_, last, _, tall) = rows[0], rows[-1]
            self._title, self._bar = self.base.part(*title), self.base.part(x, y, wide, last + tall - y)
            self._strip = self.at and _scale(self._bar, words, self.left, self.top, self.high)[1]

    def parts(self, found):
        """What changes, as _Tool.parts()."""
        title, bar = self._title.copy(), self._bar.copy()
        self._write(title, found), self._measure(bar, found, self._strip)
        return [title] + bar.cut(TILES)

    def png(self, found):
        return self.sheet(found).png()

    def sheet(self, found):
        sheet = self.base.copy()
        self._write(sheet, found), self._measure(sheet, found, self.strip)
        return sheet

    def _write(self, sheet, found):
        _now(sheet, self.words, self.view, found, sheet.wide - 15, 25)

    def _measure(self, sheet, found, strip):
        if self.at:
            for nits, colour in ((found["mean"], MEAN), (found["peak"], PEAK)):
                _point_at(sheet, colour, self.left + SIDE - 40 + 18, self.at(nits))
            _unlit(sheet, strip, self.at(found["peak"]))
        else:
            _shares(sheet, self.words, self.left, self.top, self.high, found)


class Bars:
    """With the picture over the whole of the video: the scale over it, a capsule around its bar and no window, the title and the numbers
    in one, as wide as they are: the rest of its picture is empty."""

    SCALE, TITLE = (128, 700), (960, 44)
    USUAL = {"heat": "888", "wide": "88.8%"}  # there is always room for as much: the band is not another at each number

    def __init__(self, media, words, view):
        self.words, self.view, self.media = words, view, media
        self.scale = Floating(media, *self.SCALE)
        self.scale.capsule(6 + SIDE - 40, 15, 18, self.SCALE[1] - 30)
        self.at, self.strip = _scale(self.scale, words, 6, 5, self.SCALE[1] - 10) if view == "heat" else (None, None)
        self.wide, self.rooms, self.title = 0, None, None

    def _band(self, rooms, each):
        """The name, then each number's own colour, name and room, a line before all but the first thing."""
        def lay(sheet):
            at, places = 18, []
            if NAMES:
                at = sheet.text(self.words(self.view), at, 22, "b19", INK)
            for k, ((colour, name, _), room) in enumerate(zip(each, rooms)):
                if at > 18:
                    sheet.fill(at + 19, 11, 1, 22, sheet.ink(LINE))
                    at += 39
                if self.view == "wide" and REAL:
                    _space_at(sheet, k, round(at), 22)
                    at += 10
                else:
                    _dot(sheet, colour, round(at), 22)
                at = sheet.text(name, at + 20, 22, "r18", DIM) + 8
                places.append(at)
                at += room
            return round(at) + 18, places

        self.wide, self.places = lay(Sheet(self.media, *self.TITLE))  # first, for how wide it is
        self.wide = min(self.wide, self.TITLE[0])
        self.title, self.rooms = Sheet(self.media, self.wide, self.TITLE[1]), rooms
        lay(self.title)

    def pngs(self, found):
        scale, title = self.sheets(found)
        return scale.png(), title.png(self.TITLE[0])

    def sheets(self, found):
        scale, each = self.scale.copy(), _numbers(self.words, self.view, found)
        least = self.scale.wide_of(self.USUAL[self.view] + (self.words.many if self.view == "heat" else ""), "b19")
        rooms = [max(least, self.scale.wide_of(value, "b19")) for _, _, value in each]
        if self.rooms:  # it gets wider for a longer one, once, and stays so
            rooms = [max(pair) for pair in zip(rooms, self.rooms)]
        if rooms != self.rooms:
            self._band(rooms, each)
        title = self.title.copy()
        for (_, _, value), at in zip(each, self.places):
            title.text(value, at, 22, "b19", INK)
        if self.at:
            for nits, colour in ((found["mean"], MEAN), (found["peak"], PEAK)):
                scale.point(colour, 6 + SIDE - 40 + 18, self.at(nits))
            _unlit(scale, self.strip, self.at(found["peak"]))
        else:
            _shares(scale, self.words, 6, 5, self.SCALE[1] - 10, found)
        return scale, title


class Spot:
    """Where the lightest point is: a square around it ("mark"), its brightness beside, on a strip of its own: at its right
    ("spot"), or at its left ("spot_left") where there is no room, near the picture's right edge. The square always is where that
    point is, and its words stay beside it: both go over the scale and the title."""

    MARK, SIZE = (34, 34), (192, 34)  # the square's, its words'
    APART = 4  # between the two
    BACK = 40  # so far from that edge, and more, its words are at the right again: they do not go to and fro

    def __init__(self, media, words):
        self.media, self.words, self.base = media, words, Sheet(media, *self.SIZE, clear=True)
        self.ground = self.base.ink(GROUND)

    def mark(self):
        sheet = Sheet(self.media, *self.MARK, clear=True)
        for less, thick, ink in ((4, 5, sheet.ink((0, 0, 0))), (6, 2, sheet.ink((255, 255, 255)))):
            for x, y, wide, high in ((less, less, 34 - 2 * less, thick), (less, 34 - less - thick, 34 - 2 * less, thick),
                                     (less, less, thick, 34 - 2 * less), (34 - less - thick, less, thick, 34 - 2 * less)):
                sheet.fill(x, y, wide, high, ink)
        return sheet.png()

    @classmethod
    def place(cls, box, at, size=1.0, left=False):
        """(where the square goes, where its words do, whether they are at its left) for a lightest point `at`, in parts of the
        picture, which is in `box`: the square's middle is there. `size`: how large they are; `left`: where its words are now."""
        (x, y, over, under), (across, down), (wide, high), apart = box, at, (size * each for each in cls.SIZE), size * cls.APART
        square = max(x, min(x + over - high, x + across * over - high / 2)), max(y, min(y + under - high, y + down * under - high / 2))
        before, after = square[0] - apart - wide, square[0] + high + apart
        left = x + over - after - wide < (cls.BACK if left else 0) and before >= x
        return square, (before if left else min(after, x + over - wide), square[1]), left

    def png(self, found, left=False):
        sheet = self.base.copy()
        words = "%s %s%s" % (self.words("peak"), self.words.nits(found["peak"]), self.words.many)
        wide = round(sheet.wide_of(words, "b19")) + 20
        at = self.SIZE[0] - wide if left else 0
        sheet.fill(at, 3, wide, 28, self.ground)
        # Over that ground and not the sheet's own: its letters fade into it.
        self._write(sheet, words, at + 10, 17)
        return sheet.png()

    def _write(self, sheet, words, x, y):
        strip = Sheet.__new__(Sheet)
        strip.__dict__.update(sheet.__dict__, points=bytearray(len(sheet.points)))
        strip.text(words, x, y, "b19", INK)
        for row in range(3 * sheet.times, 31 * sheet.times):
            at = row * sheet.edge
            line = strip.points[at : at + sheet.edge]
            sheet.points[at : at + len(line)] = bytes(
                new or old for new, old in zip(line, sheet.points[at : at + len(line)]))


@functools.lru_cache(None)
def palette(view, tables):
    """The colours of the picture itself, as Picture.levels() or Picture.extended() number them."""
    black = [(0, 0, 0)]  # the video's own bars
    if view == "heat":
        return tables.heat + black
    greys, found = tables.GREYS, []
    lights = [10 ** (k / 50 - 2) for k in range(301)]  # 0.01 to 10000 nits
    seen = [a._seen(nits) for nits in lights]
    for colour in (None, a.BEYOND_709, a.BEYOND_P3):
        for k in range(greys):
            part = (k + 0.5) / greys
            if colour is None:
                found.append((round(140 * part),) * 3)
            else:
                nits = lights[min(300, bisect.bisect_left(seen, part))]
                found.append(tuple(round(c * (0.45 + 0.55 * min(1.0, a.to_pq(nits) / 0.5))) for c in colour))
    return found + black


def bmp(wide, high, points, inks):
    """As png(), all of them opaque: nothing to work out, neither here nor for who reads it."""
    more = -wide % 4  # its lines are a multiple of 4 long
    rows = b"".join(points[at : at + wide] + bytes(more) for at in range(0, wide * high, wide)) if more else points
    return _bmp_head(wide, high, inks) + rows


def _bmp_head(wide, high, inks):
    colours, size = b"".join(bytes((ink[2], ink[1], ink[0], 0)) for ink in inks), (wide + -wide % 4) * high
    start = 54 + len(colours)
    return b"".join((struct.pack("<2sIII", b"BM", start + size, 0, start),
                     struct.pack("<IiiHHIIiiII", 40, wide, -high, 1, 8, 0, size, 2835, 2835, len(inks), 0), colours))


def _real(shown, tables):
    """« Couleurs étendues » with the colours themselves (use_look()), as gpu.py's REAL makes it: red, green and blue of each point."""
    points, curve = bytearray(3 * shown.count), shown.curve()
    grey = curve.translate(bytes(round(255 * a._seen(a.from_pq(code / 255)) * a.lit(code / 255)) for code in range(256)))
    points[0::3] = points[1::3] = points[2::3] = grey

    @functools.lru_cache(None)
    def colour(code, *codes):
        light = [tables.nits[each] for each in codes]
        all_ = sum(part * each for part, each in zip(a.LUMA, light))
        v = [each * tables._shown(all_) / max(all_, 1e-4) for each in a.by(a.TO_709, *light)]
        most = max(*v, 1e-4)
        return bytes(round(255 * a.lit(code / 255) * min(1.0, max(0.0, each * 1.16 / (most + 42) + max(0.0, most - 250) / 1500)) ** (1 / 2.2)) for each in v)

    for at, far in enumerate(shown.beyond()):
        if far:
            points[3 * at : 3 * at + 3] = colour(curve[at], shown.r[at], shown.g[at], shown.b[at])
    ((above, below), (left, right)), line = shown.hidden, 3 * shown.wide
    points[: above * line], points[len(points) - below * line :] = bytes(above * line), bytes(below * line)
    for at in range(0, len(points) if left or right else 0, line):
        points[at : at + 3 * left], points[at + line - 3 * right : at + line] = bytes(3 * left), bytes(3 * right)
    return points


def picture_png(shown, view, tables, plain=False):
    """`plain`: as bmp() instead."""
    if view == "wide" and REAL:
        return png(shown.wide, shown.high, _real(shown, tables), None)
    inks, before = palette(view, tables), getattr(shown, "before", 0)
    if plain and before and shown.wide % 4 == 0:  # it has room for what comes before its points: they stay where they are
        whole, head = shown.barred(len(inks) - 1), _bmp_head(shown.wide, shown.high, inks)
        whole[before - len(head) : before] = head
        return memoryview(whole)[before - len(head) :]
    points = shown.levels() if view == "heat" else shown.extended()
    if plain:
        return bmp(shown.wide, shown.high, points, inks)
    return png(shown.wide, shown.high, points, inks, True)


# `said`: the one found last whose numbers are written: the same in all the windows, whichever is drawn more often. `how`: what
# « Courbe de luminosité » shows in Dolby Vision: 0 what is measured, 1 what it tells itself, 2 the first with the other in white
# over it, 3 the other way round; `fresh`: whether the numbers written may be others than the last ones.
Shown = collections.namedtuple("Shown", "picture small found past most facts said how fresh", defaults=(0, True))


# ---- where each window is over the video

MARGIN = 40
CORNERS = ("bottomright", "bottomleft", "topright", "topleft")  # the setting picture_corner
POSITIONS = CORNERS + ("grid",)  # all together in a corner, or each at its place on the grid


SIZES = tuple(range(30, 101, 10))  # the setting picture_size, in %: of the largest that has room
LARGEST = 1.5  # that is, times WIDE, with little to show
STACK = 3  # windows one under the other, at most
EDGE, APART = 12, 10  # of the mosaic: around it, between two of its windows
SPARE, ROOMY = 1.4, 1.4e6  # windows are one picture if it has no more than so much for each point of theirs, or so many points
CALM = ("facts", "time")  # the tools that only change with the numbers: the others go on with the video


# What each needs, as wide and as high as it is drawn, for no words to touch others in any language; "cie" and "window" in each of
# their kinds; the facts tell it themselves.
NEEDS = {"window": {"heat": (500, 300), "wide": (610, 300)}, "wave": (300, 230), "cie": ((377, 272), (430, 272)), "histogram": (364, 200),
         "time": (424, 230), "parade": (340, 240), "vector": (240, 250)}
LITTLE = 0.8  # letters as large as this, or larger, for all that have room for them; the others have what they can


def arrangement(view, layout, corner, size, tools, dovi=False, places=None, named=True, boxes=None, cie=0):
    """[(what, (x, y, wide, high) in pixels of a video 1920 x 1080, (wide, high) as it is drawn)], from the first drawn to the
    last: the "window" and the "picture" in it, but without a `view`, and the tools; or the "picture" over the whole video, the
    "scale" and the "title", then the tools. Over all of a "board" there is its "ground", first. `places`: where each is on the
    grid (places_of()), None for all of them together. `named`: whether their names are shown. `boxes`: of "own", {name: its box};
    `cie`: which « Diagramme CIE » it is."""
    if not view and layout != "own":
        layout = "inset"
    if layout == "full":
        found = [("picture", (0, 0, 1920, 1080), None), ("scale", (MARGIN, 190) + Bars.SCALE, Bars.SCALE),
                 ("title", (MARGIN, MARGIN + 2) + Bars.TITLE, Bars.TITLE)]
        return found + _gridded(tools, places or places_of(" ".join(tools)), size, True)
    names = ["window"] * bool(view) + list(tools)
    if not names:
        return []
    if layout == "board":
        found, k = _mosaic(names)
        boxes = [(name, box, tuple(round(each / k) for each in box[2:])) for name, box in found]
        ground = [("ground", (0, 0, 1920, 1080), None)]
    elif layout == "own":
        boxes, ground = _owned(view, {name: tuple(boxes[name]) for name in names}, cie), []
    elif places is not None:
        boxes, ground = _gridded(names, places, size, False), []
    else:
        boxes, ground = _stacked(names, corner, size, FACTS_HIGH if dovi else SHORT_FACTS), []
    if view:
        (x, y, wide, high), drawn = boxes[0][1:]
        left, top, over, under = (value * wide / drawn[0] for value in picture_in(*drawn))
        boxes.insert(1, ("picture", (x + left, y + top, over, under), None))
    return ground + boxes


def sheets(windows):
    """What the graphics chip makes for each picture of the video (plots.py): together()'s, of those of arrangement()'s that go on
    with it. The window of the picture itself is among them if there is room, for Kodi takes one picture better than two."""
    own, moving = [each for each in windows if each[0] == "window"], [each for each in windows if each[0] in KIND and each[0] not in CALM]
    if own and moving:
        found = together(own + moving)
        if any(len(members) > 1 and "window" in [name for name, _, _ in members] and size[2] * size[3] <= ROOMY * scale * scale for size, scale, members in found):
            return found
    return together(moving) if moving else []


def together(windows):
    """[(name, its box on the video, (wide, high) as it is drawn)] -> [(the box of all of them, how much larger it is there than
    drawn, [(name, where it is in it, as drawn, its size)])]: those beside one another are
    one picture (plots.py), if what is written in them is as large."""
    scales = sorted(box[2] / drawn[0] for _, box, drawn in windows)
    if scales[-1] > 1.03 * scales[0]:  # in one's own views: some with less room
        some = [each for each in windows if each[1][2] / each[2][0] > 1.03 * scales[0]]
        return together(some) + together([each for each in windows if each not in some])
    scale = scales[-1]
    groups = [([box[0], box[1], box[0] + box[2], box[1] + box[3]], [(name, box, drawn)]) for name, box, drawn in windows]
    size = lambda box: (box[2] - box[0]) * (box[3] - box[1])  # noqa: E731
    while True:
        best = None
        for i, (one, some) in enumerate(groups):
            for j, (other, more) in enumerate(groups[:i]):
                both = [min(one[0], other[0]), min(one[1], other[1]), max(one[2], other[2]), max(one[3], other[3])]
                part = size(both) / sum(box[2] * box[3] for _, box, _ in some + more)
                if (part <= SPARE or size(both) <= ROOMY * scale * scale) and (best is None or part < best[0]):
                    best = part, i, j, both
        if best is None:
            break
        _, i, j, both = best
        members = groups[j][1] + groups[i][1]
        groups = [each for k, each in enumerate(groups) if k not in (i, j)] + [(both, members)]
    found = []
    for (left, top, right, bottom), members in groups:
        found.append(((left, top, right - left, bottom - top), scale,
                      [(name, (round((box[0] - left) / scale), round((box[1] - top) / scale)), drawn) for name, box, drawn in members]))
    return found


def cells(whole):
    """The boxes of the grid, from the top left; `whole`: over the picture, beside its title and its scale."""
    left, top = (MARGIN + Bars.SCALE[0] + GAP, MARGIN + 48 + GAP) if whole else (MARGIN, MARGIN)
    wide, high = ((far - MARGIN - at - (THREE - 1) * GAP) / THREE for far, at in ((1920, left), (1080, top)))
    return [(left + column * (wide + GAP), top + row * (high + GAP), wide, high) for row in range(THREE) for column in range(THREE)]


def _owned(view, boxes, cie):
    """Each in its own box, all with letters of the same size: as large as the one with the least room allows, but for those that have
    hardly any. What the graphics chip draws together is of one size, or of two (together())."""
    fits = {}
    for name, (_, _, wide, high) in boxes.items():
        need = {"window": lambda each: each[view], "cie": lambda each: each[cie % 2]}.get(name, lambda each: each)(NEEDS.get(name, (1, 1)))
        fits[name] = min(wide / need[0], high / need[1])
    usual = min(min(wide / WIDE, high / PICTURE_HIGH) if name == "window" else min(wide / 625, high / 335) for name, (_, _, wide, high) in boxes.items())
    k = min([min(LARGEST, max(1.0, usual))] + [fit for fit in fits.values() if fit >= LITTLE])
    least = min([fit for name, fit in fits.items() if fit < LITTLE and name not in CALM], default=k)
    found = []
    for name, box in boxes.items():
        own = k if fits[name] >= LITTLE else fits[name] if name in CALM else least
        found.append((name, box, (round(box[2] / own), round(box[3] / own))))
    return found


def _gridded(names, places, size, whole):
    """Each in its own box of the grid, against the video's edge if it is beside one."""
    found, boxes = [], cells(whole)
    for name in names:
        x, y, wide, high = boxes[places[name]]
        row, column = divmod(places[name], THREE)
        k, part = min(LARGEST, wide / 625, high / 335), size / 100.0
        found.append((name, (x + wide * (1 - part) * column / (THREE - 1), y + high * (1 - part) * row / (THREE - 1), wide * part, high * part),
                      (round(wide / k), round(high / k))))
    return found


def _stacked(names, corner, size, facts):
    """In a corner: one under the other, in as many columns as it takes, all as high, the first at the corner."""
    least = {"window": PICTURE_HIGH, "facts": facts}
    many = -(-len(names) // STACK)
    columns, rest = [], list(names)
    for k in range(many):
        count = -(-len(rest) // (many - k))
        columns.append(rest[:count])
        rest = rest[count:]
    need = [[least.get(name, HIGH) for name in column] for column in columns]
    high = min(1080 - 2 * MARGIN, max(sum(each) + GAP * (len(each) - 1) for each in need))
    wide = many * WIDE + (many - 1) * GAP
    k = min(LARGEST, (1080 - 2 * MARGIN) / high, (1920 - 2 * MARGIN) / wide) * size / 100.0
    found = []
    for at, (column, highs) in enumerate(zip(columns, need)):
        # What it is higher or lower by is shared by those that go by it: neither the picture nor the facts.
        free = [i for i, name in enumerate(column) if name not in least] or [len(column) - 1]
        more = high - sum(highs) - GAP * (len(highs) - 1)
        for j, i in enumerate(free):
            highs[i] += more * (j + 1) // len(free) - more * j // len(free)
        x = MARGIN + at * (WIDE + GAP) * k if "left" in corner else 1920 - MARGIN - (WIDE + at * (WIDE + GAP)) * k
        y = MARGIN if "top" in corner else 1080 - MARGIN - high * k
        for name, each in zip(column, highs):
            found.append((name, (x, y, WIDE * k, each * k), (WIDE, each)))
            y += (each + GAP) * k
    return found


def _mosaic(names):
    """Over the whole video, the picture's window first: [(name, its box)] and how many times larger than they are drawn. The web
    page's own (picture.js arrange()): twelve columns and three lines."""
    across, down = 1920 - 2 * EDGE, 1080 - 2 * EDGE

    def cell(x, y, wide, high):
        one, other = (across + APART) / 12, (down + APART) / 3
        left, top = round(EDGE + x * one), round(EDGE + y * other)
        return left, top, round(EDGE + (x + wide) * one) - APART - left, round(EDGE + (y + high) * other) - APART - top

    n = len(names) - 1
    if n <= 3:
        cells = [cell(0, 0, 8 if n else 12, 3)] + [cell(8, 3 * k / n, 4, 3 / n) for k in range(n)]
    else:
        beside = [(8, 0, 4, 1), (8, 1, 4, 1)] if n <= 6 else [(6, 0, 3, 1), (9, 0, 3, 1), (6, 1, 3, 1), (9, 1, 3, 1)]
        left = n - len(beside)
        cells = [cell(0, 0, 8 if n <= 6 else 6, 2)] + [cell(*each) for each in beside]
        cells += [cell(12 * k / left, 2, 12 / left, 1) for k in range(left)]
    k = min(LARGEST, max(1.0, min(min(wide / 625, high / 335) for _, _, wide, high in cells[bool(n):])))
    return list(zip(names, cells)), k


class Past:
    """What was measured of late, for « Courbe de luminosité », and the most since the video started."""

    def __init__(self):
        self.film, self.times, self.most = None, collections.deque(), (0.0, 0.0)

    def add(self, film, found, held=False, stated=None):
        """`stated`: the peak and the average Dolby Vision tells of that picture."""
        if film != self.film:
            self.film, self.most = film, (0.0, 0.0)
            self.times.clear()
        now = time.monotonic()
        self.most = max(self.most[0], found["peak"]), max(self.most[1], found["fall"])
        if held and self.times:
            self.times[-1] = moment(self.times[-1][0], found["peak"], found["mean"], stated)  # the one it is held at
            return
        self.times.append(moment(now, found["peak"], found["mean"], stated))
        while self.times[0][0] < now - PAST:
            self.times.popleft()
