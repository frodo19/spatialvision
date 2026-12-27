"""« Infos de lecture » over the video, drawn: a panel at the bottom of the picture, which is seen above it.

Its ground and its lines are ready made (resources/media/infos_ground.png, infos.png: tools/make_infos_media.py), the ground
shown as opaque as is wished (the setting infos_opacity). Over them are a few pictures, each with a part of what is written,
seen through where there is nothing: those whose words have changed are drawn again, about once a second, the others stay.
Each is a PNG of at most 256 colours made in pure Python, as in scopes.py, but twice as fine: on these boxes Kodi draws at
2160 lines. What is written has a shadow over a ground that lets a bright picture through: shade().

Places and sizes are told at 1080 lines, from the panel's own top left corner.
"""

import functools
import json
import math
import os
import zlib

import scopes

S = 2  # points drawn for one at 1080 lines
LEFT, TOP, WIDE, HIGH = 48, 474, 1824, 566  # where the panel is
ROUND = 14
ENOUGH, DARKEST, UNDER = 85, 0.9, 0.16  # the ground's opacity, in %, from which words need no shadow; the shadow at its darkest; the blue under a curve
RINGS = (0.08, 0.2, 0.4, 0.68, 1.0)  # how much of that shadow there is, the furthest from the words first
INK, DIM, FAINT, EDGE, THIN = (236, 239, 244), (169, 176, 189), (107, 115, 130), (52, 57, 68), (35, 39, 47)
BLUE, GREEN, OFF, EMPTY, TAG, TAG_EDGE = (74, 168, 224), (126, 224, 164), (86, 94, 109), (38, 43, 52), (201, 207, 218), (74, 81, 96)
AMBER = (224, 180, 106)
COLUMNS = ((30, 337), (386, 690), (739, 1045), (1094, 1440), (1489, 1794))  # where each begins and ends
BETWEEN = (361, 714, 1069, 1464)  # the lines between them: the same above and below
HEAD, CELLS, FIRST, EACH, MOST = 58, 180, 234, 34, 9  # the title's height, where the large ones end, the first row's top, a row's height, how many
THREE = (0, 66, 122)  # of « Métadonnées »: how far from the right its values end, the highest first
TURNS = 42  # between what a video is and what it becomes: an arrow is there
BAR, VALUE = 96, 58  # a bar's width, and that of the number after it
GRAPH = (190, 80)
GOES = {"smooth": GREEN, "going": GREEN, "dropping": AMBER, "held": OFF}


def lines():
    """The ones that are always there: (left, top, width, height, colour)."""
    first, last = COLUMNS[0][0], COLUMNS[-1][1]
    found = [(first, y, last - first, 1, EDGE) for y in (HEAD, CELLS)]
    for x in BETWEEN:
        found += [(x, HEAD + 19, 1, CELLS - HEAD - 38, THIN), (x, CELLS + 18, 1, FIRST + MOST * EACH - CELLS - 18, THIN)]
    return found


def shade(opacity):
    """How dark the shadow of what is written is, 0 to 1, over a ground that opaque, in %: a bright picture may be seen through it."""
    return DARKEST * min(1.0, max(0.0, (ENOUGH - opacity) / 45))


def boxes():
    """{part: (left, top, width, height)}, in the panel."""
    found = {"title": (COLUMNS[0][0] - 2, 10, 700, 38), "time": (1190, 10, COLUMNS[-1][1] - 1190 + 2, 38)}
    for k, (left, right) in enumerate(COLUMNS):
        found["cell%d" % k] = (left - 2, HEAD + 14, right - left + 4, CELLS - HEAD - 28)
        found["column%d" % k] = (left - 2, CELLS + 16, right - left + 4, FIRST + MOST * EACH - CELLS - 16)
    return found


@functools.lru_cache(200)
def _corner(r, line):
    """[(across, down, how much of the colour it has, in eighths)] of a round corner's points, of a box or of a line that thick."""
    found = []
    for down in range(math.ceil(r)):
        for across in range(math.ceil(r)):
            far = math.hypot(r - across - 0.5, r - down - 0.5)
            part = min(1.0, max(0.0, r - far + 0.5))
            if line:
                part -= min(1.0, max(0.0, r - line - far + 0.5))
            if round(part * 8) > 0:
                found.append((across, down, round(part * 8)))
    return found


class _Inks:
    """The colours used so far, in all that is drawn with them."""

    def __init__(self):
        self.mixed = {}  # {(a colour's number, a colour over it, in how many eighths): the number of both}
        self.inks, self._known = [(0, 0, 0, 0)] * (1 + len(RINGS)), {(0, 0, 0, 0): 0}  # nothing, then the shadow's: _Letters.shaded()

    def ink(self, colour, part=1.0):
        """The number of a colour, as opaque as that."""
        colour = tuple(colour[:3]) + (round(part * (colour[3] if len(colour) > 3 else 255)),)
        if not colour[3]:
            return 0
        if colour not in self._known:
            if len(self.inks) > 255:
                raise ValueError("too many colours")
            self._known[colour] = len(self.inks)
            self.inks.append(colour)
        return self._known[colour]


class _Letters(_Inks):
    """infos.bin, and others made as it is; the same numbers for the colours in every part."""

    def __init__(self, *paths):
        super().__init__()
        self.told, self._data, self._points, self._made = {}, b"", {}, {}
        for path in paths:
            with open(path, "rb") as file:
                told, data = json.loads(file.readline()), file.read()
            for size in told.values():
                size["at"] += len(self._data)
            self.told.update(told)
            self._data += data

    def shaded(self, dark):
        """The colours with that shadow, the soft ones of what is written lighter; and which are written: the bright ones."""
        words = [max(ink[:3]) > 90 and ink[3] != round(255 * UNDER) for ink in self.inks]
        inks = [(0, 0, 0, 0)] + [(0, 0, 0, round(255 * dark * part)) for part in RINGS]
        for ink, written in zip(self.inks[len(inks):], words[len(inks):]):
            if written and max(ink[:3]) - min(ink[:3]) < 40:
                ink = tuple(round(c + max(0, 240 - c) * 0.65 * dark / DARKEST) for c in ink[:3]) + ink[3:]
            if written and ink[3] < 255:  # the edge of a letter, over its shadow
                own = ink[3] / 255
                whole = own + dark * (1 - own)
                ink = tuple(round(c * own / whole) for c in ink[:3]) + (round(255 * whole),)
            inks.append(ink)
        return inks, bytes(words).ljust(256, b"\0")

    def letter(self, size, colour, letter):
        """(how far it goes on, its first column, its first row, its rows), numbered."""
        key = size, colour, letter
        if key not in self._made:
            told = self.told[size]
            if size not in self._points:
                self._points[size] = zlib.decompress(self._data[told["at"] : told["at"] + told["long"]])
            table = (size, colour), None
            if table not in self._made:
                self._made[table] = bytes([0] + [self.ink(colour, (k + 1) // 2 / 8) if k < 15 else self.ink(colour) for k in range(1, 16)]).ljust(256, b"\0")
            at, left, wide, on, top, rows = told["glyphs"].get(letter) or told["glyphs"]["?"]
            points = self._points[size][at : at + wide * rows].translate(self._made[table])
            self._made[key] = on, left, top, [points[k : k + wide] for k in range(0, wide * rows, wide or 1)]
        return self._made[key]

    def wide_of(self, words, size):
        glyphs = self.told[size]["glyphs"]
        return sum((glyphs.get(letter) or glyphs["?"])[3] for letter in words) / S


class _Part:
    """One of those pictures, being drawn. Places are the panel's."""

    def __init__(self, letters, box):
        self.letters, (self.left, self.top, wide, high) = letters, box
        self.wide, self.high = round(wide * S), round(high * S)
        self.points = bytearray(self.wide * self.high)

    def png(self, dark=0.0, small=False):
        """With so dark a shadow around what is written; `small`: every other point, each way (of a line, all that is needed)."""
        points, inks = self._shaded(dark) if dark else (self.points, self.letters.inks)
        if not small:
            return scopes.png(self.wide, self.high, points, inks)
        half = b"".join(points[at:at + self.wide:2] for at in range(0, len(points), 2 * self.wide))
        return scopes.png(self.wide // 2, self.high // 2, half, inks)

    def _shaded(self, dark):
        inks, words = self.letters.shaded(dark)
        free = int.from_bytes(self.points.translate(b"\7" + bytes(255)), "little")  # where nothing is drawn yet
        points = int.from_bytes(self.points, "little") | self._around(words) & free
        return points.to_bytes(len(self.points), "little"), inks

    def _around(self, words):
        """Points as one number, a byte each: on what is written and right beside, how many RINGS; one less at each point further."""
        line, whole = 8 * self.wide, (1 << 8 * len(self.points)) - 1
        seen, found = int.from_bytes(self.points.translate(words), "little"), 0
        for ring in range(len(RINGS)):
            across = seen | seen << 8 | seen >> 8
            seen = across | (across if ring % 2 else seen) << line | (across if ring % 2 else seen) >> line  # a square, a cross: round
            found += seen & whole
        # What went out at one side came in at the other, a line further: nothing is written that near
        edges = int.from_bytes((bytes(2) + b"\7" * (self.wide - 4) + bytes(2)) * self.high, "little")
        return found & edges

    def text(self, words, x, y, size="r36", colour=DIM, align="left"):
        """`y` is the middle of its capitals. Where it ends is given back, or where it begins if it ends at `x`."""
        words = _plain(words)
        across = self.letters.wide_of(words, size)
        start = x - across * {"left": 0, "middle": 0.5, "right": 1}[align]
        at, top, points, wide = (start - self.left) * S, round((y - self.top) * S - self.letters.told[size]["middle"]), self.points, self.wide
        for letter in words:
            on, left, first, rows = self.letters.letter(size, colour, letter)
            begin = round(at) + left
            if rows and begin >= 0 and begin + len(rows[0]) <= wide and top + first >= 0 and top + first + len(rows) <= self.high:
                to, long = (top + first) * wide + begin, len(rows[0])
                for row in rows:
                    points[to : to + long] = row
                    to += wide
            at += on
        return start if align == "right" else start + across

    def fill(self, x, y, wide, high, colour):
        self._row(round((x - self.left) * S), round((y - self.top) * S), round(wide * S), round(high * S), self.letters.ink(colour))

    def _row(self, x, y, wide, high, ink):
        line = bytes((ink,)) * wide
        for at in range(y * self.wide + x, (y + high) * self.wide + x, self.wide):
            self.points[at : at + wide] = line

    def _over(self, at, colour, eighths):
        """That much of a colour over the point that is there, if there is one: the curve's dot may be cut at the foot of a small box."""
        if not 0 <= at < len(self.points):
            return
        what = self.points[at], colour, eighths
        if what not in self.letters.mixed:
            under, part = self.letters.inks[what[0]], eighths / 8
            seen = under[3] / 255 * (1 - part)
            whole = seen + part
            self.letters.mixed[what] = self.letters.ink(tuple(round((u * seen + c * part) / whole) for u, c in zip(under, colour)) + (round(255 * whole),))
        self.points[at] = self.letters.mixed[what]

    def rounded(self, x, y, wide, high, r, colour, line=0.0):
        """A box with round corners: full, or a line that thick."""
        x, y, wide, high = round((x - self.left) * S), round((y - self.top) * S), round(wide * S), round(high * S)
        r, line = min(r * S, wide / 2, high / 2), round(line * S)
        corner, ink = math.ceil(r), self.letters.ink(colour)
        for across, down, eighths in _corner(r, line):
            for to_x in {x + across, x + wide - 1 - across}:
                for to_y in {y + down, y + high - 1 - down}:
                    self._over(to_y * self.wide + to_x, colour, eighths)
        across, down = wide - 2 * corner, high - 2 * corner
        if line:
            if across > 0:
                self._row(x + corner, y, across, line, ink), self._row(x + corner, y + high - line, across, line, ink)
            if down > 0:
                self._row(x, y + corner, line, down, ink), self._row(x + wide - line, y + corner, line, down, ink)
        else:
            if across > 0:
                self._row(x + corner, y, across, high, ink)
            if down > 0:
                self._row(x, y + corner, corner, down, ink), self._row(x + wide - corner, y + corner, corner, down, ink)

    def dot(self, x, y, across, colour):
        """`x` is its left, `y` its middle."""
        self.rounded(x, y - across / 2, across, across, across / 2, colour)

    def bar(self, x, y, wide, part):
        """`part`: from 0 to 1."""
        self.rounded(x, y - 3, wide, 6, 3, EMPTY)
        if part > 0:
            self.rounded(x, y - 3, max(6, wide * min(1, part)), 6, 3, INK)

    def tag(self, words, x, y, colour=TAG, edge=TAG_EDGE):
        """`x` is its left. Where it ends is given back."""
        across = round(self.letters.wide_of(words, "b28")) + 16
        self.rounded(x, y - 11, across, 22, 4, edge, 1)
        self.text(words, x + across / 2, y, "b28", colour, "middle")
        return x + across

    def curve(self, x, y, wide, high, values, most, count, mean, px=1.0):
        """The last `count` values, up to `most`: the newest at the right. `px`: how thick its lines are, where all is drawn at another size."""
        left, top, right, foot = ((v - o) * S for v, o in ((x, self.left), (y, self.top), (x + wide - 6 * px, self.left), (y + high, self.top)))
        room, step = (high - 10 * px) * S, (right - left) / (count - 1)
        spots = [(right - (len(values) - 1 - k) * step, foot - 2 * S * px - room * min(1, value / most)) for k, value in enumerate(values)]
        if len(spots) < 2:
            return
        under, half = self.letters.ink(BLUE, UNDER), px * S
        solid = [self.letters.ink(BLUE, (k + 1) / 8) for k in range(8)]
        first, points, ends = math.ceil(spots[0][0]), self.points, self.wide * int(foot)
        heights, k = [], 0
        for column in range(first, int(right) + 1):
            while k < len(spots) - 2 and spots[k + 1][0] < column:
                k += 1
            (x0, y0), (x1, y1) = spots[k : k + 2]
            heights.append((y0 + (y1 - y0) * min(1, max(0, (column - x0) / (x1 - x0))), math.hypot(1, (y1 - y0) / (x1 - x0))))
        for column, (at, long) in enumerate(heights, first):
            points[(int(at) + 1) * self.wide + column : ends + column : self.wide] = bytes((under,)) * len(range((int(at) + 1) * self.wide + column, ends + column, self.wide))
        if mean:
            level = round(foot - 2 * S * px - room * min(1, mean / most))
            for start in range(round(left), int(right), round(8 * S * px)):
                self._row(start, level, min(round(3 * S * px), int(right) - start), max(1, round(S * px)), self.letters.ink(FAINT))
        for column, (at, long) in enumerate(heights, first):
            reach = (half + 0.5) * long
            for row in range(max(0, math.ceil(at - reach)), min(self.high, int(at + reach) + 1)):
                part = half + 0.5 - abs(row - at) / long
                if part > 0.06:
                    points[row * self.wide + column] = solid[min(7, int(part * 8))]
        x, y = spots[-1][0] / S + self.left, spots[-1][1] / S + self.top
        self.dot(x - 5.5 * px, y, 11 * px, (0, 0, 0)), self.dot(x - 4 * px, y, 8 * px, BLUE)


def _plain(words):
    return words if isinstance(words, tuple) else words.replace("\u202f", " ").replace("\u00a0", " ")  # the columns' signs have names


class Panel:
    """The panel's pictures, those that have changed since the last time."""

    def __init__(self, media):
        self._letters, self._boxes, self._drawn, self._dark = _Letters(os.path.join(media, "infos.bin")), boxes(), {}, 0.0

    def draw(self, text, f, opacity=100):
        """{part: its PNG}, from infofacts.Text and what infofacts.Watch found, over a ground that opaque, in %."""
        dark = shade(opacity)
        if dark != self._dark:  # all of them are to be drawn again
            self._dark, self._drawn = dark, {}
        return {name: part.png(dark) for name, part in self._parts(text, f).items()}

    def layers(self, text, f):
        """[(part, its PNG without a shadow, with the darkest)], one after the other: for the settings' window, where the ground
        changes and the second is seen over the first as much as it has to be (colourwindow.py). Half as fine, as the panel is
        shown small there."""
        for name, part in self._parts(text, f).items():
            yield name, part.png(small=True), part.png(DARKEST, True)

    def _parts(self, text, f):
        """{part: it, drawn}: those that have changed."""
        cells, columns = text.cells(f), text.columns(f)
        time = (text.time(f["time"]), text.time(f["length"]) if f.get("length") else "", round(BIG_BAR * min(1, f["time"] / f["length"])) if f.get("length") else None) if "time" in f else ()
        wanted = {"title": (self._title, text("title")), "time": (self._time, time)}
        for k, cell in enumerate(cells):
            wanted["cell%d" % k] = self._cell, (cell, COLUMNS[k], {0: ("kind", f.get("becomes", ""), f.get("also", "")), 3: ("rates", f.get("rates", []), f.get("average")), 4: ("goes", f.get("goes", "going"))}.get(k))
        heads = [text(name) for name in ("max", "mean", "min")]
        for k, column in enumerate(columns):
            wanted["column%d" % k] = self._column, (column, COLUMNS[k], heads if any("three" in row for row in column[2]) else None)
        found = {}
        for name, (draw, what) in wanted.items():
            key = repr(what)
            if self._drawn.get(name) != key:
                self._drawn[name] = key
                part = _Part(self._letters, self._boxes[name])
                draw(part, what)
                found[name] = part
        return found  # their PNGs once all are drawn: the colours have their numbers

    def _title(self, part, words):
        part.text(words, COLUMNS[0][0], 29, "b48", INK)

    def _time(self, part, told):
        if not told:
            return
        now, long, done = told
        right = COLUMNS[-1][1]
        if done is not None:
            part.bar(right - BIG_BAR, 29.5, BIG_BAR, done / BIG_BAR)
            right = part.text("/ " + long, right - BIG_BAR - 16, 29, "r40", DIM, "right") - 5
        part.text(now, right, 29, "b40", INK, "right")

    def _fitting(self, words, sizes, room):
        """The largest of those sizes with which that has room."""
        return next((size for size in sizes if self._letters.wide_of(_plain(words), size) <= room), sizes[-1])

    def _cell(self, part, told):
        (name, value, unit, under), (left, right), more = told
        room, at = right - left, left
        if more and more[0] == "rates":
            wide, high = GRAPH
            if len(more[1]) > 1:
                import infofacts

                most = 1.12 * max(max(more[1]), more[2] or 0)
                part.curve(right - wide, HEAD + 21, wide, high, more[1], most, infofacts.PAST + 1, more[2])
            room -= wide + 12
        if more and more[0] == "goes":
            part.dot(left, 118.5, 13, GOES[more[1]])
            at, room = left + 25, room - 25
        part.text(name, left, 87, "r32", DIM)
        if more and more[0] == "kind" and more[1]:  # what the video is, then what the box makes of it
            size = self._fitting(value + more[1], ("b60", "b52", "b48", "b40"), room - TURNS)
            end = part.text(value, at, 118, size, DIM)
            part.text(("turns",), end + (TURNS - 20) / 2, 118.5, "signs", DIM)
            part.text(more[1], end + TURNS, 118, size, INK)
            part.text(under, left, 147, self._fitting(under, ("r36", "r33", "r31"), room), DIM)
            return
        size = self._fitting(value + ("  " + unit if unit else ""), ("b60", "b52", "b48", "b40"), room)
        end = part.text(value, at, 118, size, INK)
        if unit:
            part.text(unit, end + 8, 120, "r38", DIM)
        if more and more[0] == "kind" and more[2]:  # what else the video has
            part.tag(more[2], end + 14, 118.5)
        part.text(under, left, 147, self._fitting(under, ("r36", "r33", "r31"), right - left if not more or more[0] != "rates" else room), DIM)

    def _column(self, part, told):
        (sign, name, rows), (left, right), heads = told
        part.text((sign,), left, 213, "signs", DIM)
        part.text(name.upper(), left + 30, 213, "c30", DIM)
        for words, back in zip(heads or (), THREE):
            part.text(words, right - back, 213, "r30", FAINT, "right")
        for k, row in enumerate(rows[:MOST]):
            y = FIRST + k * EACH
            if k:
                part.fill(left, y, right - left, 1, THIN)
            self._row(part, row, left, right, y + 17)

    def _row(self, part, row, left, right, y):
        at = part.text(row["name"], left, y, "r36", DIM)
        if row["badge"]:
            at = part.tag(row["badge"], at + 9, y)
        if "three" in row:
            for words, back in zip(reversed(row["three"]), THREE):
                part.text(words, right - back, y, "b37", INK, "right")
            return
        if "tags" in row:
            for words, there in reversed(row["tags"]):
                across = round(self._letters.wide_of(words, "b28")) + 16
                right -= across
                part.tag(words, right, y, GREEN if there else FAINT, (75, 128, 97) if there else EDGE)
                right -= 6
            return
        value, more = row["value"], row["more"]
        if "bar" in row or "cores" in row:
            part.text(value, right, y, "b37", INK, "right")
            if "bar" in row:
                part.bar(right - VALUE - 12 - BAR, y + 0.5, BAR, row["bar"] / 100)
            else:
                start = right - VALUE - 12 - 19 * len(row["cores"]) + 5
                for k, busy in enumerate(row["cores"]):
                    part.rounded(start + 19 * k, y - 12, 14, 24, 2, EMPTY)
                    if busy >= 2:
                        part.rounded(start + 19 * k, y + 12 - 24 * busy / 100, 14, 24 * busy / 100, min(2, 12 * busy / 100), INK)
            return
        room = right - at - 8 - (18 if "dot" in row else 0)
        for more in dict.fromkeys((more, "")):
            for size in ("37", "33", "31"):
                across = self._letters.wide_of(_plain(value), "b" + size) + (self._letters.wide_of(_plain(more), "r" + size) + (5 if value else 0) if more else 0)
                if across <= room:
                    break
            if across <= room:
                break
        while across > room and len(value) > 1:  # nothing that long is known
            value = value.rstrip("…")[:-1] + "…"
            across = self._letters.wide_of(_plain(value), "b" + size)
        if more:
            right = part.text(more, right, y, "r" + size, DIM, "right") - 5
        if value:
            right = part.text(value, right, y, "b" + size, INK, "right")
        if "dot" in row:
            part.dot(right - 18, y + 0.5, 9, GREEN if row["dot"] else OFF)


BIG_BAR = 260  # how far the video is
