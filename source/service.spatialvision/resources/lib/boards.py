"""The levels of the speakers and the plan of the objects over the video, for one's own views (views.py): as the web page has them
(app.js, plan.js, style.css), made by the box's graphics chip (boardsheet.py), in the process that makes the room's (stagepainter.py).

Kodi needs time for each point of a picture it is given, and gives the film's pictures none meanwhile: so few are. What does not
move is given once. The bars are one narrow picture, for Kodi to make wide: from side to side a bar is of one colour. What stands
between two of them, given once too, is over it, and has the sharp edges; where the film is to be seen between them, through a
module's light ground, they are drawn with that left out: a wider picture, given half as often. The plan's room is given once, the
objects in it are one picture over it, and how many there are another, given when that changes.

Places and sizes are told at 1080 lines, from the module's corner; what is drawn is told in points of its picture. panel.py makes the
module's ground and its name.
"""

import math
import os

import letters
import scene as s
from letters import DIM, INK, NAME_HIGH

LEVELS_EACH, APART_EACH, PLAN_EACH = 0.038, 0.08, 0.08  # seconds of the film between two pictures of the levels (APART: with nothing between the bars), of the objects, at least
COUNT_EACH = 0.24  # and between two looks at how many there are
CLOSED = 0.9  # a ground less opaque than that is seen through: nothing is put between the bars then
MOST, BARS_MOST, PLAN_MOST = 2.0e6, 0.4e6, 0.8e6  # points of a picture at most, and of the bars', the objects': larger ones are made a little smaller
NAMES_OF, GAPS_OF = "meters-names", "meters-gaps"  # what does not move of the levels: below the bars, and over them
ROOM_OF = "objects-room"  # what does not move of the plan, below the objects
STILL = (NAMES_OF, GAPS_OF, ROOM_OF)
PART = 2.5  # of the bars' picture, one point from side to side at most: the way from one bar's colour to the next is within GAP
SIDE, CLEAR = 14, 8  # what stays free at a module's sides, and at its foot
FOOT, NOTCH = -70.0, 10.0  # dB: where the bars begin, and from one mark to the next
EMPTY = (42, 46, 55)  # a bar where there is no sound, or the line around it on a black ground

# The levels: the scale's width, the widest a bar is, what is between two, how round they are; below them, the names
SCALE, BAR, GAP, ROUND, NOTCHED = 32, 56, 4, 4, 2
NAMES, NUMBERS, NAME_FILL, NAME_ROOM = ("r", 13), ("r", 12), 0.88, 20.5  # with less than that from one to the next, names stand on two lines
UNDER, NAME_LINE = 5, 16  # from the bars to the names; what a line of those takes
HOLD, FALL, SHADE = 1.0, 15.0, 0.28  # the loudest of late: seconds there, then dB a second; how much of its colour is behind the level
GLOW, GLOWS = 9, 0.75  # how far its line's light goes, and how strong it is

# The plan, as plan.js: above it the words, between it and the heights, below it the two kinds; the least it is with them
TOP, BETWEEN, STRIP, ROW, LEAST = 24, 14, 18, 34, 150
UNDER_PLAN = 2 * ROW + 8  # what the kinds take below it
LABEL, KIND, HOW_MANY, NUMBER = ("r", 13), ("r", 15), ("b", 15), ("b", 13)
COUNT_WIDE, COUNT_HIGH = 36, 24  # how many there are, beside the module's name; and the room each kind's has
GROUND, FINE_LINE, LINE_OF, FRONT, SEAT, BACK, SCALE_OF, RULE = (10, 12, 16), (21, 25, 32), (43, 48, 58), (107, 115, 130), (42, 46, 55), (58, 64, 76), (27, 31, 39), (29, 33, 41)
SOFT, DARK, FRONT_OPEN = (163, 171, 185), (6, 8, 11), (214, 219, 228)  # the kinds' names; a number on its disc; the front where the film is seen through
LEAST_R, MORE_R, HALO = 10.0, 4.5, 3.5  # how large an object is: silent, that much more the louder; the light around one on its way
MANY = 13  # with more of them, all are smaller
TURNED = math.cos(0.35), math.sin(0.35)  # those that make room for one another go a little aside: several in a row find room beside it
MOVING_FOR, EASE = 2.5, 0.13  # seconds: as app.js; how soon one is where it goes, as large as it should be
SEEN_LEAST, STIRS = 0.004, 0.05
SOON = 1.0  # seconds a film that is held may go back: its pictures are made ahead of it

def rows(layout):
    """[(name, number of the speaker whose level it is)] of the bars: one for all the subwoofers."""
    return [(name, layout.subs[0] if number is None else number) for name, number in layout.meters()]


def bars(place, count):
    """(left, top, from one bar to the next, a bar's width, their height) in a module of that size."""
    wide, high = place[2], place[3]
    room = wide - 10 - SIDE - SCALE
    each = min(BAR + GAP, (room + GAP) / max(1, count))
    left = 10 + SCALE + max(0.0, (room + GAP - count * each) / 2.0)
    top = NAME_HIGH + 6
    return round(left), top, each, each - GAP, max(20, round(high - CLEAR - UNDER - _name_lines(place, count) * NAME_LINE - top))


def _name_lines(place, count):
    """How many lines the names take: two where they would be too small to be read on one."""
    each = min(BAR + GAP, (place[2] - 10 - SIDE - SCALE + GAP) / max(1, count))
    return 2 if each < NAME_ROOM else 1


def plan(place, told):
    """Where all of it stands in a module of that size, as fit() of plan.js: {"x", "y", "s": the room's square; "strip": the middle
    of the heights, "high": how wide what is said over them is; "legend": (left, top, width), None without room; "k": the objects'}."""
    wide_of, words = told["letters"].wide, told["words"]
    high = max(STRIP, wide_of(words["height"], LABEL))
    kinds = max(wide_of(words[name], KIND) for name in ("moving", "static")) + 24 + 44
    wide, tall = place[2] - 2 * SIDE - BETWEEN - high, place[3] - NAME_HIGH - TOP - 12
    ways = (min(wide, tall - UNDER_PLAN), "under"), (min(wide - 2 * BETWEEN - kinds, tall), "beside"), (min(wide, tall), "")
    size, way = max(ways[:2], key=lambda one: one[0])
    if size < min(LEAST, ways[2][0]):
        size, way = ways[2]
    s_ = max(40, math.floor(size))
    all_ = s_ + BETWEEN + high + (2 * BETWEEN + kinds if way == "beside" else 0)
    x = round((place[2] - all_) / 2.0)
    y = NAME_HIGH + TOP + round(min(12.0, max(0.0, (tall - s_ - (UNDER_PLAN if way == "under" else 0)) / 2.0)))
    legend = {"under": (x, y + s_ + 8, all_), "beside": (x + s_ + 3 * BETWEEN + high, y + round(s_ / 2.0) - ROW, kinds), "": None}[way]
    return {"x": x, "y": y, "s": s_, "strip": x + s_ + BETWEEN + high / 2.0, "high": high, "legend": legend, "k": min(2.0, max(0.72, s_ / 240.0))}


def areas(kind, place, layout, told):
    """{name: (left, top, width, height) on the video} of a module's pictures, the lower ones first: those of STILL do not change.
    `told`: Boards's, at least "letters", "words" and "open"."""
    left, top, wide, high = place
    if kind == "objects":
        at, more = plan(place, told), math.ceil(HALO * 2)  # around the room: the light around an object at a wall
        beside = letters.after(told["letters"], told["words"]["objects"])
        found = {"objects-count": (left + int(beside) - 1, top + letters.NAME_AT[1] - COUNT_HIGH // 2, COUNT_WIDE, COUNT_HIGH),
                 ROOM_OF: (left, top + NAME_HIGH, wide, high - NAME_HIGH)}
        if at["legend"]:
            x, y, long = at["legend"]
            found["objects-many"] = (left + math.ceil(x + long) - COUNT_WIDE - 1, top + y, COUNT_WIDE + 2, 2 * ROW)
        found["objects"] = (left + at["x"] - more, top + at["y"] - more, min(wide - at["x"] + more, math.ceil(at["strip"] - at["x"] + 9) + more), at["s"] + 2 * more)
        return found
    count = len(rows(layout))
    x, y, each, _, tall = bars(place, count)
    moving = left + x - GAP // 2, top + y, max(1, round(count * each)), tall  # from the middle of one gap to that of the next
    found = {NAMES_OF: (left, top + NAME_HIGH, wide, high - NAME_HIGH), "meters": moving}
    return found if told["open"] else dict(found, **{GAPS_OF: moving})


def fineness(area, lines, most):
    """How many points a picture has for each of its pixels at 1080 lines, on a display of so many lines."""
    return min(lines / 1080.0, math.sqrt(most / (area[2] * area[3])))


def _tone(colour):
    return tuple(each / 255.0 for each in colour)


def _box(x, y, wide, high, colour, opacity=1.0):
    return ("white.png", x, y, wide, high, *colour, opacity)


def _rounded(name, x, y, wide, high, r, colour):
    """A box with those round corners: pieces that do not overlap."""
    return [_box(x + r, y, wide - 2 * r, high, colour), _box(x, y + r, r, high - 2 * r, colour), _box(x + wide - r, y + r, r, high - 2 * r, colour),
            (name + "tl", x, y, r, r, *colour, 1.0), (name + "tr", x + wide - r, y, r, r, *colour, 1.0),
            (name + "bl", x, y + high - r, r, r, *colour, 1.0), (name + "br", x + wide - r, y + high - r, r, r, *colour, 1.0)]


class _Board:
    """What both have: `place`: the module's, on the video; `lines`: the display's."""

    def __init__(self, kind, place, layout, lines, told):
        self.kind, self.place, self.told, self.letters = kind, place, told, told["letters"]
        self.areas = areas(kind, place, layout, told)
        self.fine = {name: fineness(area, lines, MOST) for name, area in self.areas.items()}
        self.again()

    def again(self):
        """What was heard so far is over."""
        self._last, self._there = None, {}

    def anew(self):
        """The next ones are to be made, be they the same as the last."""
        self._last, self._there = None, {}

    def size(self, name):
        k, (_, _, wide, high) = self.fine[name], self.areas[name]
        return max(1, round(wide * k)), max(1, round(high * k))

    def origin(self, name):
        """Where that picture is, from the module's corner."""
        return self.areas[name][0] - self.place[0], self.areas[name][1] - self.place[1]

    def pictures(self, seen):
        """[(name, what is drawn of it, its size)]: of what look() told, those that changed since the last time."""
        found = []
        for name, what in self.parts(seen).items():
            if name not in self._there or self._there[name] != what:
                self._there[name] = what
                found.append((name, self.drawn(name, what), self.size(name)) if what is not None else (name, [], (2, 2)))
        return found

    def written(self, words, x, y, size, colour, k, origin=(0, 0), opacity=1.0, apart=0.0):
        """The letters of that, `x` and `y` (the middle of its capitals) from the module's corner: on whole points where they are
        as large as they are kept."""
        found, whole = [], abs(self.letters.best(size)[1] * k / letters.FINE - 1.0) < 0.001
        lift = 0.0
        if whole:
            up = (y - self.letters.told[self.letters.best(size)[0]]["middle"] / letters.FINE - origin[1]) * k
            lift = (round(up) - up) / k
        for name, letter, left, top, wide, high in self.letters.place(words, x, y + lift, size, apart):
            left, top = (left - origin[0]) * k, (top - origin[1]) * k
            found.append((name + letter, round(left) if whole else left, round(top) if whole else top, wide * k, high * k, *colour, opacity))
        return found


class Meters(_Board):
    """The levels: a bar for each speaker, from FOOT to 0 dB, in the speakers' colours, and the loudest of late."""

    def __init__(self, place, layout, lines, told):
        self.rows = rows(layout)
        super().__init__("meters", place, layout, lines, told)
        self.left, self.top, self.each, self.wide, self.high = bars(place, len(self.rows))
        area = self.areas["meters"]
        self._across = max(5, math.ceil(area[2] / len(self.rows) / (1.0 if told["open"] else PART)))  # points of a bar from side to side, with half a gap at each
        self._apart = max(1, round(GAP / 2.0 * self._across / self.each)) if told["open"] else 0  # that half, left out
        self.every = APART_EACH if told["open"] else LEVELS_EACH
        k = min(lines / 1080.0, BARS_MOST / (self._across * len(self.rows) * area[3]))
        self.fine.update({name: self.fine[NAMES_OF] for name in self.areas}, meters=k)  # what does not move is on the same points, below and above
        self._tall = max(1, round(area[3] * k))
        self._r = max(2, round(ROUND * k))
        self._cuts = self._between(self._tall, k)

    def size(self, name):
        return (self._across * len(self.rows), self._tall) if name == "meters" else super().size(name)

    def again(self):
        super().again()
        self._loud, self._at = [[-100.0, 0.0] for _ in self.rows], None

    def _between(self, tall, k):
        """[(top, foot)] of what is left free between a bar's parts, from the top: nothing where they have no notches."""
        if not self.told["notches"]:
            return []
        steps, gap = round(FOOT / -NOTCH), max(1, round(NOTCHED * k))
        cuts = [round(tall * step / steps - gap / 2.0) for step in range(1, steps)]
        return [(cut, cut + gap) for cut in cuts]

    # ---- what does not move
    def names(self):
        """(the size of the names, [(name, the middle of its bar, its line)])."""
        two = _name_lines(self.place, len(self.rows)) > 1
        room = NAME_FILL * self.each * (2 if two else 1)
        widest = max((self.letters.wide(name, NAMES) for name, _ in self.rows), default=1.0)
        size = NAMES[0], min(NAMES[1], round(NAMES[1] * room / widest, 1))
        return size, [(name, self.left + number * self.each + self.wide / 2.0, number % 2 if two else 0) for number, (name, _) in enumerate(self.rows)]

    def numbers(self):
        """[(what is written, the middle of it down from the module's top)]: every one that has room."""
        steps = round(FOOT / -NOTCH)
        every = 1 if self.high / steps >= 13.0 else 2
        return [("0" if not step else "\u2212%d" % (NOTCH * step), self.top + self.high * step / steps) for step in range(0, steps + 1, every)]

    def still(self, name):
        """What is drawn of NAMES_OF, or of GAPS_OF."""
        return self._names() if name == NAMES_OF else self._gaps()

    def _gaps(self):
        """What is between the bars and around their corners: as the ground is, and nothing seen through it."""
        k, (wide, tall), colour = self.fine[GAPS_OF], self.size(GAPS_OF), _tone(self.told["ground"])
        r, x0, found, last = max(2, round(ROUND * k)), round(self.left * k) - round((self.left - GAP // 2) * k), [], 0
        for number in range(len(self.rows)):
            x, right = (x0 + round((number * self.each + more) * k) for more in (0.0, self.wide))
            found.append(_box(last, 0, x - last, tall, colour))
            found += [("out" + which, at, up, r, r, *colour, 1.0) for which, at, up in (("tl", x, 0), ("tr", right - r, 0), ("bl", x, tall - r), ("br", right - r, tall - r))]
            last = right
        return found + [_box(last, 0, wide - last, tall, colour)] * (last < wide)

    def _names(self):
        k, origin, dim, found = self.fine[NAMES_OF], self.origin(NAMES_OF), _tone(DIM), []
        x0, y0, foot = round((self.left - origin[0]) * k), round((self.top - origin[1]) * k), self.top + self.high
        tall, r, line = round(self.high * k), max(2, round(ROUND * k)), max(1, round(k))
        cuts, black, empty = self._between(tall, k), self.told["black"], _tone(EMPTY)
        parts = list(zip([0] + [foot for _, foot in cuts], [top for top, _ in cuts] + [tall]))
        for number in range(len(self.rows)):
            x, right = x0 + round(number * self.each * k), x0 + round((number * self.each + self.wide) * k)
            found += self._empty(x, y0, right - x, tall, r, line, parts, (0.0, 0.0, 0.0) if black else empty, empty if black else None)
        end = self.left - 10
        mark = max(1, round((NOTCHED if self.told["notches"] else 1) * k))
        for words, y in self.numbers():
            found += self.written(words, end - self.letters.wide(words, NUMBERS), y, NUMBERS, dim, k, origin)
            at = min(max(round((y - origin[1]) * k - mark / 2.0), y0), y0 + tall - mark)
            found.append(_box(round((end + 2 - origin[0]) * k), at, round(3 * k), mark, dim))
        size, names = self.names()
        line_of = lambda row: foot + UNDER + 7 + row * NAME_LINE  # noqa: E731
        found += self.written("dB", end - self.letters.wide("dB", NUMBERS), line_of(0), NUMBERS, dim, k, origin)
        for name, middle, row in names:
            found += self.written(name, middle - self.letters.wide(name, size) / 2.0, line_of(row), size, dim, k, origin)
        return found

    @staticmethod
    def _empty(x, y, wide, tall, r, line, parts, colour, edge):
        """A bar where there is no sound."""
        found = []
        for top, foot in parts:
            first, last = top == 0, foot == tall
            begins, ends = top + r * first, foot - r * last
            found.append(_box(x, y + begins, wide, ends - begins, colour))
            for there, at, one, other in ((first, y, "tl", "tr"), (last, y + tall - r, "bl", "br")):
                if there:
                    found += [_box(x + r, at, wide - 2 * r, r, colour), ("disc" + one, x, at, r, r, *colour, 1.0),
                              ("disc" + other, x + wide - r, at, r, r, *colour, 1.0)]
                    if edge:
                        found += [_box(x + r, at if at == y else at + r - line, wide - 2 * r, line, edge), ("ring" + one, x, at, r, r, *edge, 1.0),
                                  ("ring" + other, x + wide - r, at, r, r, *edge, 1.0)]
            if edge:
                found += [_box(x, y + begins, line, ends - begins, edge), _box(x + wide - line, y + begins, line, ends - begins, edge)]
        return found

    # ---- what does
    def look(self, levels, when):
        """The levels at that film time, in dB, None before any is known: what is drawn of them, None if that is what there was."""
        gone = 0.0 if self._at is None else min(0.25, max(0.0, when - self._at))
        self._at, seen = when, []
        for (_, number), loud in zip(self.rows, self._loud):
            level = levels[number] if levels else -100.0
            if level >= loud[0]:
                loud[:] = level, when
            elif not 0.0 <= when - loud[1] <= HOLD:
                loud[0] = max(level, loud[0] - FALL * gone)
            seen.append((self._height(level), s.heard(level)[1:], self._height(loud[0]), s.heard(loud[0])[1:]))
        if not self.told["peaks"]:
            seen = [(up, colour, 0, colour) for up, colour, _, _ in seen]
        if seen == self._last:
            return None
        self._last = seen
        return seen

    def _height(self, level):
        """How many points of a bar are lit at that level."""
        return round(self._tall * min(1.0, max(0.0, 1.0 - level / FOOT)))

    def parts(self, seen):
        return {"meters": seen}

    def drawn(self, _, seen):
        """In points of that narrow picture: a bar is `_across` of them wide, all the same but for its upper corners."""
        if self._apart:
            return self._drawn_apart(seen)
        found, lines, tall, r, each, k = [], [], self._tall, self._r, self._across, self.fine["meters"]
        line, glow, ground = max(1, round(2 * k)), round(GLOW * k), _tone(self.told["ground"])
        for number, (up, colour, loud, shade) in enumerate(seen):
            x, top = number * each, tall - up
            if loud > up:  # behind the level's round top too
                found.append(_box(x, tall - loud, each, min(tall, top + r) - (tall - loud), shade, SHADE))
            if up:
                high = max(1, round(r * up / tall))
                found += [("softl", x, top, 2, high, *colour, 1.0), _box(x + 2, top, each - 4, high, colour), ("softr", x + each - 2, top, 2, high, *colour, 1.0)]
                if up > high:
                    found.append(_box(x, top + high, each, up - high, colour))
            if loud:
                at = tall - loud
                lines += [("glow", x, at + line // 2 - glow, each, 2 * glow, 1.0, 1.0, 1.0, 1.0), _box(x, at, each, min(line, loud), (1.0, 1.0, 1.0))]
        return found + [_box(0, top, each * len(self.rows), foot - top, ground) for top, foot in self._cuts] + lines

    def _drawn_apart(self, seen):
        """Each bar with its own edges and corners, and nothing between two, nor in the notches."""
        found, tall, r, k, wide = [], self._tall, self._r, self.fine["meters"], self._across - 2 * self._apart
        line, glow = max(1, round(2 * k)), round(GLOW * k)
        for number, (up, colour, loud, shade) in enumerate(seen):
            x, top = number * self._across + self._apart, tall - up
            if loud > up:  # behind the level's round top too
                found += self._part(x, wide, tall - loud, min(tall, top + r), 0, shade, SHADE)
            if up:
                found += self._part(x, wide, top, tall, round(r * up / tall), colour, 1.0)
            if loud:
                at = tall - loud
                found += [("glow", x, at + line // 2 - glow, wide, 2 * glow, 1.0, 1.0, 1.0, 1.0), _box(x, at, wide, min(line, loud), (1.0, 1.0, 1.0))]
        return found

    def _part(self, x, wide, top, foot, high, colour, opacity):
        """A bar from `top` down to `foot`, its corners up there that high; at the bar's own foot, and at its top, round as it is."""
        found, r, tall, rx = [], self._r, self._tall, max(1, round(ROUND * self._across / self.each))
        for first, last in zip([0] + [end for _, end in self._cuts], [begin for begin, _ in self._cuts] + [tall]):
            begins, ends = max(first, top), min(last, foot)
            if begins >= ends:
                continue
            above = min(high, ends - begins) if begins == top else 0
            above = max(above, min(r, ends) - begins) if begins < r else above
            below = min(r, ends - begins - above) if ends == tall else 0
            for at, much, one, other in ((begins, above, "tl", "tr"), (ends - below, below, "bl", "br")):
                if much > 0:
                    found += [("disc" + one, x, at, rx, much, *colour, opacity), _box(x + rx, at, wide - 2 * rx, much, colour, opacity),
                              ("disc" + other, x + wide - rx, at, rx, much, *colour, opacity)]
            if ends - below > begins + above:
                found.append(_box(x, begins + above, wide, ends - below - begins - above, colour, opacity))
        return found


def apart(all_, most, room):
    """Those that would hide one another, [(x, y, r, number)], put apart a little, `most` at most and none out of `room` (left, top,
    right, foot): how far each goes, [(x, y)]. As plan.js."""
    to, count = [[x, y] for x, y, _, _ in all_], len(all_)
    mid_x, mid_y = (room[0] + room[2]) / 2.0, (room[1] + room[3]) / 2.0

    def go(n, dx, dy):
        x, y = all_[n][:2]
        dx, dy = dx + to[n][0] - x, dy + to[n][1] - y
        far = math.hypot(dx, dy)
        part = most / far if far > most else 1.0
        to[n][0], to[n][1] = min(room[2], max(room[0], x + dx * part)), min(room[3], max(room[1], y + dy * part))

    for _ in range(16):
        moved = False
        for a in range(count):
            for b in range(a + 1, count):
                dx, dy, need = to[b][0] - to[a][0], to[b][1] - to[a][1], all_[a][2] + all_[b][2] + 1.0
                if abs(dx) >= need or abs(dy) >= need:
                    continue
                far = math.hypot(dx, dy)
                if far >= need - 0.2:
                    continue
                push = (need - far) / 2.0
                if far < 0.01:  # into the room, not into its corner
                    turned = math.atan2(mid_y - to[a][1], mid_x - to[a][0]) + 0.9 * (all_[b][3] % 3 - 1) + 0.1
                    dx, dy, far = math.cos(turned), math.sin(turned), 1.0
                push /= far
                px, py = (dx * TURNED[0] - dy * TURNED[1]) * push, (dx * TURNED[1] + dy * TURNED[0]) * push
                go(a, -px, -py)
                go(b, px, py)
                moved = True
        if not moved:
            break
    return [(x - x0, y - y0) for (x, y), (x0, y0, _, _) in zip(to, all_)]


class Objects(_Board):
    """The room seen from above: each object heard where it is, with its number and in its colour, the louder the larger: a disc for
    one on its way, a ring for one that stays; beside it how high each is, below how many there are of each kind."""

    every = PLAN_EACH

    def __init__(self, place, layout, lines, told):
        self.at = plan(place, told)
        super().__init__("objects", place, layout, lines, told)
        self.fine["objects"] = fineness(self.areas["objects"], lines, PLAN_MOST)
        self.words = words = told["words"]
        s_, legend = self.at["s"], self.at["legend"]
        self.ahead = self._fitting(LABEL, s_, [words["front"]])
        self.kinds = legend and self._fitting(KIND, legend[2] - 24 - 40, [words["moving"], words["static"]])

    def _fitting(self, size, room, texts):
        """That size, or as much smaller as the longest of these needs to have room."""
        widest = max(self.letters.wide(text, size) for text in texts)
        return size if widest <= room else (size[0], round(size[1] * room / widest - 0.05, 1))

    def again(self):
        super().again()
        self._still, self._moved, self._seen, self._when, self._counts = {}, {}, {}, None, None

    def _moves(self, index, place, stir, when):
        """Whether it is on its way, or was not long ago."""
        was = self._still.get(index)
        if stir or was is not None and math.dist(was, place) > 0.01:
            self._moved[index], self._still[index] = when, place
        elif was is None:
            self._still[index] = place
        return -SOON < when - self._moved.get(index, -1e9) < MOVING_FOR

    def look(self, heard, when):
        """`heard`: [(index, (x, y, z), how opaque its ball is, whether it is on its way)]: what is drawn, None if that is what there was."""
        at, k = self.at, self.at["k"]
        gone = when - self._when if self._when is not None else -1.0
        soon = 1.0 - math.exp(-gone / EASE) if 0.0 <= gone < 0.5 else 1.0
        self._when = when
        crowd = min(1.0, math.sqrt(MANY / max(1.0, len(heard))))
        inset, half, found, seen = 16.0 * k + 2.0, at["s"] / 2.0, [], {}
        for index, (x, y, z), light, stir in sorted(heard, key=lambda one: one[0]):
            to = (LEAST_R + MORE_R * min(1.0, max(0.0, light))) * k * crowd
            r, dx, dy = self._seen.get(index, (to, None, None))
            r += (to - r) * soon
            spot = at["x"] + half + min(1.0, max(-1.0, x)) * (half - inset), at["y"] + half - min(1.0, max(-1.0, y)) * (half - inset)
            found.append((index, spot, min(1.0, max(0.0, z)), r, dx, dy, min(1.0, light / 0.12), self._moves(index, (x, y, z), stir, when)))
        room = at["x"] + inset - 2.0, at["y"] + inset - 2.0, at["x"] + at["s"] - inset + 2.0, at["y"] + at["s"] - inset + 2.0
        ways = apart([(*one[1], one[3], one[0]) for one in found], 30.0 * k * crowd, room)
        whole, discs = self.fine["objects"], []
        for (index, (x, y), z, r, dx, dy, light, moving), (to_x, to_y) in zip(found, ways):
            dx, dy = (to_x, to_y) if dx is None else (dx + (to_x - dx) * soon, dy + (to_y - dy) * soon)
            seen[index] = r, dx, dy
            x, y = min(room[2], max(room[0], x + dx)), min(room[3], max(room[1], y + dy))
            discs.append((round(z, 2), index, round(x * whole) / whole, round(y * whole) / whole, round(r * whole) / whole, round(light, 1),
                          s.rgb(round(z * 40) / 40.0), moving))
        self._seen = seen
        if self._counts is None or not 0.0 <= when - self._counts[0] < COUNT_EACH:
            moving = sum(one[-1] for one in discs)
            self._counts = when, (len(discs) - moving, moving)  # as they are written: those that stay first
        told = tuple(sorted(discs)), self._counts[1], crowd  # as from above: the higher over the lower
        if told == self._last:
            return None
        self._last = told
        return told

    # ---- as pictures
    def parts(self, seen):
        """{the name of each picture: what is in it, None for nothing}, of what look() told."""
        discs, counts, crowd = seen
        found = {"objects": (discs, crowd) if discs else None, "objects-count": sum(counts) or None if self.words["objects"] else None}  # not a number alone
        if self.at["legend"]:
            found["objects-many"] = counts
        return found

    def drawn(self, name, what):
        k, origin, dim, ink = self.fine[name], self.origin(name), _tone(DIM), _tone(INK)
        text = lambda words, x, y, size, colour, opacity=1.0: self.written(words, x, y, size, colour, k, origin, opacity)  # noqa: E731
        if name == "objects-count":
            return text(str(what), letters.after(self.letters, self.words["objects"]), letters.NAME_AT[1], letters.SMALL, dim)
        at = self.at
        if name == "objects-many":
            x, y, long = at["legend"]
            return [quad for row, many in enumerate(what) for quad in text(str(many), x + long - self.letters.wide(str(many), HOW_MANY), y + ROW * (row + 0.5), HOW_MANY, ink)]
        discs, crowd = what
        found, open_, line = [], self.told["open"], max(1.0, 2.0 * at["k"] * math.sqrt(crowd))
        disc = lambda which, x, y, r, colour, opacity: (which, (x - r - origin[0]) * k, (y - r - origin[1]) * k, 2.0 * r * k, 2.0 * r * k, *colour, opacity)  # noqa: E731
        marks = []
        for z, index, x, y, r, light, colour, moving in discs:
            colour, number = _tone(colour), str(index + 1)
            if moving:
                found += [disc("dot", x, y, r + HALO * at["k"] * crowd, colour, 0.2 * light), disc("dot", x, y, r, colour, light)]
            else:  # a ring: its colour, and the ground within
                if open_:
                    found += [disc("dot", x, y, r, (0.0, 0.0, 0.0), 0.55 * light), disc("hoop", x, y, r, colour, light)]
                else:
                    found += [disc("dot", x, y, r, colour, light), disc("dot", x, y, r - line, _tone(GROUND), light)]
            size = NUMBER[0], min(12.5 * at["k"] * crowd, 1.62 * r / max(1.05, self.letters.wide(number, NUMBER) / NUMBER[1]))
            found += text(number, x - self.letters.wide(number, size) / 2.0, y, size, _tone(DARK) if moving else ink, light)
            marks.append(_box(round((at["strip"] - 8 - origin[0]) * k), round((at["y"] + 6 + (1.0 - z) * (at["s"] - 12) - 1.5 - origin[1]) * k), round(16 * k), max(1, round(3 * k)), colour, light))
        return found + marks

    # ---- what does not move
    def still(self, _):
        """The room, where its front is, the seat, the scale of the heights, the names of the kinds."""
        k, origin, at, dim, soft = self.fine[ROOM_OF], self.origin(ROOM_OF), self.at, _tone(DIM), _tone(SOFT)
        px, line = lambda x: round((x - origin[0]) * k), max(1, round(k))
        py = lambda y: round((y - origin[1]) * k)  # noqa: E731
        x, y, s_ = at["x"], at["y"], at["s"]
        left, top, wide, r, found = px(x), py(y), round(s_ * k), round(8 * k), []
        if not self.told["open"]:
            found += _rounded("plan", left, top, wide, wide, r, _tone(GROUND))
        for part in (1, 2, 3):
            d = round(wide * part / 4.0)
            found += [_box(left + d, top, line, wide, _tone(FINE_LINE)), _box(left, top + d, wide, line, _tone(FINE_LINE))]
        edge = _tone(LINE_OF)
        found += [_box(left + r, top, wide - 2 * r, line, edge), _box(left + r, top + wide - line, wide - 2 * r, line, edge),
                  _box(left, top + r, line, wide - 2 * r, edge), _box(left + wide - line, top + r, line, wide - 2 * r, edge)]
        found += [("edge" + which, a, b, r, r, *edge, 1.0) for which, a, b in (("tl", left, top), ("tr", left + wide - r, top), ("bl", left, top + wide - r), ("br", left + wide - r, top + wide - r))]
        half, c = x + s_ / 2.0, 0.075 * s_
        found.append(_box(px(half - 0.2 * s_), py(y + 5), round(0.4 * s_ * k), max(1, round(2 * k)), _tone(FRONT_OPEN if self.told["open"] else FRONT)))
        for up, tall, round_, colour in ((-0.42, 0.8, 0.22, SEAT), (0.2, 0.34, 0.16, BACK)):  # the seat, seen from above: its back is behind
            found += _rounded("plan", px(half - c / 2.0), py(y + s_ / 2.0 + up * c), round(c * k), max(2, round(tall * c * k)), max(1, round(round_ * c * k)), _tone(colour))
        for words, middle, size in ((self.words["front"], half, self.ahead), (self.words["height"], at["strip"], LABEL)):
            found += self.written(words, middle - self.letters.wide(words, size) / 2.0, y - 12, size, dim, k, origin)
        found.append(_box(px(at["strip"] - 2), top, round(4 * k), wide, _tone(SCALE_OF)))
        if at["legend"]:
            x, y, long = at["legend"]
            for row, name in enumerate(("static", "moving")):
                middle, r = y + ROW * (row + 0.5), 6 * k
                found.append(("disc-of" if row else "ring-of", px(x + 1), py(middle) - r, 2 * r, 2 * r, *soft, 1.0))
                found += self.written(self.words[name], x + 24, middle, self.kinds, soft, k, origin)
            found.append(_box(px(x), py(y + ROW), round(long * k), line, _tone(RULE)))
        return found


KINDS = {"meters": Meters, "objects": Objects}
# The modules' names, that of the 3D view and of the heat map with them, and all that is written in the plan
WORDS = {"scene": 32615, "heat": 32037, "meters": 32830, "objects": 32361, "static": 32831, "moving": 32832,
         "front": 32838, "height": 32021}
TITLED = "scene", "heat", *KINDS


def words_of(say, named=True):
    """What is written, in the language `say` speaks: words.sayer()'s. `named`: whether the modules' names are (« Noms des fenêtres »)."""
    said = {name: say(number) if named or name not in TITLED else "" for name, number in WORDS.items()}
    return dict(said, front=said["front"][:1].upper() + said["front"][1:])  # it is a word of a line elsewhere


class Boards:
    """All of them for a view: `told`: {"boards": [(kind, place on the video)], "layout": the listener's, "around": whether the view is
    the binaural one, which has no speakers: the film's own channels are shown; "apart": whether what is in the room changes the
    scene it is told; "words": words_of(); "black", "notches", "peaks": as panel.View has them; "ground": the modules' colour; "open":
    whether the film is seen through it}; `lines`: the display's; `files`: where the pictures' come from (keptfiles.Files)."""

    def __init__(self, told, media, lines, files=None):
        from boardsheet import Slate

        told = dict(told, letters=letters.load(media))
        self._layout, self._around = s.Mix() if told["around"] else told["layout"], told["around"]
        self._apart, self._scene, self._copy = told["apart"] or told["around"], None, None
        self.boards = [KINDS[kind](place, self._layout, lines, told) for kind, place in told["boards"]]
        self._last = {}  # {kind: the film time of its last picture}
        text = "0123456789.\u2212 dB" + "".join(told["words"].values())
        text += "".join(name for name, _ in rows(self._layout))
        self._slate = Slate(self.boards, media, set(letters.plain(text)))
        self._slate.files = files

    def still(self, path):
        """Make the pictures of what does not move: [(name, its file)]; `path(name)`: where."""
        made = []
        for board in self.boards:
            for name in STILL:
                if name in board.areas:
                    file = path(board.kind)
                    self._slate.make(board.still(name), board.size(name), file)
                    made.append((name, file))
        return made

    # ---- what is heard
    def hears(self, scene):
        """Another scene is told from now on: as it is, before anything in the room changes it."""
        self.again()
        self._scene = scene
        if self._apart:
            copy = self._copy = s.Scene.__new__(s.Scene)
            copy.layout, copy.mixed = (self._layout, True) if self._around else (scene.layout, scene.mixed)
            copy._times, copy._volumes = [], []

    def again(self):
        self._last = {}
        for board in self.boards:
            board.again()

    def _told(self):
        """The scene as it is for these: the same sounds, and volumes of its own."""
        if not self._apart:
            return self._scene
        self._copy.__dict__.update((name, value) for name, value in self._scene.__dict__.items() if name not in ("layout", "mixed", "_times", "_volumes"))
        return self._copy

    @staticmethod
    def _levels(scene, when):
        if scene.weighed < when:
            scene.weigh(when)
        looks = scene.looks(when, 1)
        return looks[0] if looks else None

    @staticmethod
    def _objects(scene, when):
        found, peak = [], scene.peak
        for index in sorted(scene.visible(when)):
            if index < s.MAX_OBJECTS:
                light, place = scene.lights(index, when, s.LOOK, 1)[0][0], scene.place(index, when)
                if place and light > SEEN_LEAST:
                    found.append((index, (place[0], place[1], place[2] / peak), light, scene.stirs(index, when, s.LOOK, 1)[0] > STIRS))
        return found

    def make(self, when, path, held=False):
        """Make those that are due at that film time and have changed: [(name, file)]; `held`: the film stands still there."""
        made = []
        self._scene.advance(when)
        for board in self.boards:
            last = self._last.get(board.kind)
            if last is not None and not held and 0.0 <= when - last < board.every:
                continue
            self._last[board.kind] = when
            scene = self._told()
            if held:
                board.anew()
            seen = board.look(self._levels(scene, when) if board.kind == "meters" else self._objects(scene, when), when)
            for name, quads, size in board.pictures(seen) if seen is not None else ():
                file = path(board.kind)
                self._slate.make(quads, size, file)
                made.append((name, file))
        return made
