"""« Infos de lecture » in one's own views, over the video: the whole panel, one of its large facts, one of its sections, or rows
chosen from them, each in a box of its own, laid out as the web page's modules are (infos.js, infos.css: the same measures, most of
them told in "em", the size of the words). What is written is infofacts.Text's, drawn as the panel's is (infosheet.py).

A module is two pictures: its ground with its lines, made once, and what is written, made again when it has changed; the whole
panel has one for each of its parts. Words are drawn at one of two sizes (FONTS), and Kodi shows the picture as large as it is to be.
Boxes are told in points of a video 1920 x 1080.
"""

import functools
import math
import os
import re

import infofacts
import infosheet
import scopes
from infosheet import DIM, EDGE, EMPTY, FAINT, GOES, GREEN, INK, OFF, TAG, TAG_EDGE, THIN

FILES = "infos.bin", "infos_little.bin"  # the panel's letters, and smaller ones (tools/make_infos_media.py)
FONTS = {
    18: {"name": ("r32",), "value": ("b60", "b52", "b48", "b40"), "turns": ("b52", "b48", "b40"), "unit": ("r38",), "text": ("r36", "r33", "r31"),
         "title": ("c30",), "head": ("r30",), "bold": ("b37",), "more": ("r37",), "tag": ("b28",), "signs": ("signs",)},
    12: {"name": ("r22",), "value": ("b40", "b34", "b31", "b28"), "turns": ("b34", "b31", "b28"), "unit": ("r25",), "text": ("r24", "r22", "r20"),
         "title": ("c20",), "head": ("r20",), "bold": ("b25",), "more": ("r25",), "tag": ("b19",), "signs": ("signs27",)},
}  # how many points of 1080 lines the words are drawn high: each kind's own, then smaller ones for what has no room
CARD, WHOLE = scopes.PANEL, (10, 12, 16)  # the grounds: a piece alone, the whole panel
LEAST, HARDLY, MOST_ROWS, MOST_CELL = 11, 9.4, 25.9, 38.4  # how small the words of rows are, and may be for all of them to have
# room: else the last rows are left out; and at their largest

# All the rows there may be, in infofacts.Text.columns()'s order: a section's name, then its keys.
SECTIONS = {
    "video": ("video", "codec decoder colours track aspect bars active detection deinterlacing"),
    "output": ("output", "mode signal transport eotf vs10 vp raised module target"),
    "sound": ("sound", "content resolution rate channels way dialogue dialogue_applied audio subtitles"),
    "light": ("metadata", "l1 l1_code source source_code l6 hdr10 l6_cll hdr10_cll layers curve primaries range"),
    "box": ("system", "processor temperature memory cache video_queue video_data audio_queue audio_data shown"),
}
NAMES = {("sound", "rate"): "sound_rate", ("light", "l1"): "picture", ("light", "l1_code"): "picture_code", ("light", "l6"): "mastering", ("light", "hdr10"): "mastering"}
SAME = {("output", "vs10"): "VS10", ("light", "l6_cll"): "MaxCLL · MaxFALL", ("light", "hdr10_cll"): "MaxCLL · MaxFALL"}
BADGES = {("video", "active"): "L5", ("light", "l1"): "L1", ("light", "l6"): "L6", ("light", "hdr10"): "HDR10", ("light", "l6_cll"): "L6", ("light", "hdr10_cll"): "HDR10"}

# In em: a large fact's three lines, their middles, all of them; what is above a column's rows, how high a row is, at least and at
# most; how far from the right two of the three values end; a sign and what is after it.
LINES, CELL = (0.61, 2.47, 4.43), 5.13
TITLE, ROW, HIGHEST, TWO, SIGN = 1.72, 1.85, 3.7, (3.7, 6.8), 1.72
SIDE, ABOVE, UNDER = 1.1, 0.95, 0.7  # around a piece alone
BETWEEN = 2.4  # two columns of rows
GAP = 10  # points between the frames of the whole panel, where it is no longer one
FIVE = (361, 353, 355, 395, 360)  # its columns, in one


def chosen(rows):
    """Those chosen for a module, as (section, key): "video-codec", or the two apart, as pages keep them."""
    pairs = [tuple(row) if not isinstance(row, str) else tuple(re.split("[^a-z]", row, maxsplit=1)) for row in rows]
    return [pair for pair in pairs if len(pair) == 2 and pair[0] in SECTIONS and pair[1] in SECTIONS[pair[0]][1].split()]


class _Told:
    """What there is to write this time."""

    def __init__(self, text, f):
        self.text, cells = text, text.cells(f)
        self.cells = dict(zip(infofacts.CELLS, cells))
        self.more = {"kind": (f.get("becomes", ""), f.get("also", "")), "rate": (f.get("rates", []), f.get("average")), "goes": f.get("goes", "going")}
        self.columns = {section: (name, rows) for section, name, rows in text.columns(f)}
        self.heads = [text(name) for name in ("max", "mean", "min")]
        self.film = text.language, [cell[1:] for cell in cells[:3]], f.get("becomes")

    def section(self, which):
        return self.columns[which] if which in self.columns else (self.text(SECTIONS[which][0]), [])

    def row(self, pair):
        """That one as this video has it, else its name alone."""
        found = next((row for row in self.section(pair[0])[1] if row["key"] == pair[1]), None)
        return found or {"key": pair[1], "name": SAME.get(pair) or self.text(NAMES.get(pair, pair[1])), "badge": BADGES.get(pair, ""), "value": "", "more": "–"}


class _Pen:
    """Draws in one of the pictures; places and sizes in em, from the corner of the frame it is in."""

    def __init__(self, letters, size, em, places=(0, 0), room=(1, 1)):
        """`size`: which of FONTS; `em`: how many points of the video there are in one; the picture's own place and room, in em."""
        self.size, self.px, self.letters = size, 1 / em, letters
        self.part = infosheet._Part(letters, (places[0] * size, places[1] * size, room[0] * size, room[1] * size))

    def text(self, words, x, y, font="text", colour=DIM, align="left", room=None):
        """With a smaller font if there is no room, and then not all of it. Where it ends is given back, or begins if it ends at `x`."""
        fonts, wide = FONTS[self.size][font], self.letters.wide_of
        words = infosheet._plain(words)
        font = next((one for one in fonts if room is None or wide(words, one) <= room * self.size), fonts[-1])
        while room is not None and len(words) > 1 and wide(words, font) > room * self.size:
            words = words.rstrip("…")[:-1].rstrip() + "…"
        return self.part.text(words, x * self.size, y * self.size, font, colour, align) / self.size

    def rounded(self, x, y, wide, high, r, colour, line=0.0):
        self.part.rounded(*(each * self.size for each in (x, y, wide, high, r)), colour, line * self.size)

    def dot(self, x, y, across, colour):
        self.rounded(x, y - across / 2, across, across, across / 2, colour)

    def bar(self, x, y, wide, part):
        self.rounded(x, y - 1 / 6, wide, 1 / 3, 1 / 6, EMPTY)
        if part > 0:
            self.rounded(x, y - 1 / 6, max(1 / 3, wide * min(1, part)), 1 / 3, 1 / 6, INK)

    def tag(self, words, x, y, colour=TAG, edge=TAG_EDGE):
        """`x` is its left. Where it ends is given back."""
        across = tag_wide(self.letters, words)
        self.rounded(x, y - 0.61, across, 1.22, 0.22, edge, 1 / 18)
        self.text(words, x + across / 2, y, "tag", colour, "middle")
        return x + across


def wide_of(letters, words, font="text"):
    """In em, at whichever of the two sizes it is drawn."""
    words = infosheet._plain(words)
    return max(letters.wide_of(words, FONTS[size][font][0]) / size for size in FONTS)


def tag_wide(letters, words):
    return wide_of(letters, words, "tag") + 0.89


class Boxes:
    """`modules`: [(module, box)], as views.boxes() has them; of those, the ones that are of the playback info. `edged`: whether each
    has a line around it."""

    def __init__(self, media, modules, edged=True):
        self._letters = infosheet._Letters(*(os.path.join(media, file) for file in FILES))
        self._wide = functools.lru_cache(4000)(functools.partial(wide_of, self._letters))
        self._modules = [_Module(self, "%d-" % k, module, box) for k, (module, box) in enumerate(modules)]
        self._drawn, self._dark, self._opacity, self._edged = {}, 0.0, None, edged
        self.places = {}  # of each picture there is: (left, top, wide, high)

    def draw(self, text, f, opacity=100):
        """{picture: its PNG}, those that have changed; where each is, and which there are, is then in `places`."""
        dark = infosheet.shade(opacity)
        if (dark, opacity) != (self._dark, self._opacity):
            self._dark, self._opacity, self._drawn = dark, opacity, {}
        told, places, made = _Told(text, f), {}, {}
        for module in self._modules:
            for name, box, what, draw in module.pictures(told):
                places[name] = box
                key = repr((box, what))
                if self._drawn.get(name) != key:
                    self._drawn[name], made[name] = key, draw()
        self.places = places
        self._drawn = {name: key for name, key in self._drawn.items() if name in places}
        return {name: each if isinstance(each, bytes) else each.part.png(dark) for name, each in made.items()}  # once all colours have their numbers

    def ground(self, box, frames, rules):
        """The PNG of a module's ground: `frames`, [(left, top, wide, high, how round, colour)], with a line around; then `rules`,
        [(left, top, wide, high, colour)]. Of a large one, half as fine as the words."""
        left, top, wide, high = box
        k = 1.0 if wide * high < 1e6 else 0.5
        inks = infosheet._Inks()
        part = infosheet._Part(inks, (left * k, top * k, wide * k, high * k))
        for x, y, w, h, r, colour in frames:
            part.rounded(x * k, y * k, w * k, h * k, r * k, colour + (round(2.55 * self._opacity),))
            if self._edged:
                part.rounded(x * k, y * k, w * k, h * k, r * k, EDGE, k)
        for x, y, w, h, colour in rules:
            part.fill(round(x) * k, round(y) * k, round(w) * k, round(h) * k, colour)
        return part.png()

    # ---- how wide things are, in em
    def cell_wide(self, cell, more):
        """A large fact's (name, value, unit, under), its widest line."""
        (name, value, unit, under), wide = cell, self._wide
        kind, more = more
        if kind == "kind" and more[0]:
            line = wide(value, "turns") + 2.33 + wide(more[0], "turns")
        else:
            line = wide(value, "value") + (1.4 if kind == "goes" else 0) + (0.4 + wide(unit, "unit") if unit else 0)
            if kind == "kind" and more[1]:
                line += 0.78 + tag_wide(self._letters, more[1])
        return max(wide(name, "name"), line, wide(under))

    def row_wide(self, row):
        wide = self._wide
        own = wide(row["name"]) + (0.5 + tag_wide(self._letters, row["badge"]) if row["badge"] else 0) + 0.7
        if "three" in row:
            return own + max(wide(row["three"][0], "bold") + TWO[1], wide(row["three"][1], "bold") + TWO[0], wide(row["three"][2], "bold"))
        if "tags" in row:
            return own + sum(tag_wide(self._letters, words) + 0.45 for words, _ in row["tags"])
        if "bar" in row:
            return own + 5.4 + 3.35
        if "cores" in row:
            return 1.06 * len(row["cores"]) + (0 if row.get("alone") else own + 3.2)
        return own + (1 if "dot" in row else 0) + wide(row["value"], "bold") + (0.35 + wide(row["more"], "more") if row["more"] else 0)


class _Module:
    def __init__(self, sheet, name, module, box):
        self.sheet, self.name, self.module, self.box = sheet, name, module, box
        self._film, self._most = None, {}

    def pictures(self, told):
        """[(its name, its box, what it is made from, how)]."""
        kind = self.module["kind"]
        if told.film != self._film:  # what the last one had no room for is gone
            self._film, self._most = told.film, {}
        if kind == "infos":
            return self._whole(told)
        if kind == "cell":
            return self._cell(told, self.module.get("cell"))
        pairs = chosen(self.module.get("rows") or ()) if kind == "rows" else None
        if pairs is None:
            section = self.module.get("column")
            return self._column(section, *told.section(section), told.heads) if section in SECTIONS else []
        of = {section for section, _ in pairs}
        one = pairs[0][0] if len(of) == 1 else ""
        return self._column(one, self.module.get("name") or (told.text(SECTIONS[one][0]) if one else told.text("infos")), [told.row(pair) for pair in pairs], told.heads)

    def _kept(self, what, wide):
        """The widest that has been since the video began: nothing grows and shrinks as numbers change."""
        self._most[what] = max(wide, self._most.get(what, 0))
        return self._most[what]

    def _picture(self, name, frame, em, inside, what, draw):
        """One that has words: `frame`, the corner it is told from; `inside`, (left, top, wide, high) in em from there; `draw(pen)`."""
        left, top = math.floor(frame[0] + inside[0] * em), math.floor(frame[1] + inside[1] * em)
        box = left, top, math.ceil(frame[0] + (inside[0] + inside[2]) * em) - left, math.ceil(frame[1] + (inside[1] + inside[3]) * em) - top
        size = 12 if em < 14 else 18

        def made():
            pen = _Pen(self.sheet._letters, size, em, ((left - frame[0]) / em, (top - frame[1]) / em), (box[2] / em, box[3] / em))
            draw(pen)
            return pen

        return self.name + name, box, (round(em, 3), what), made

    # ---- a large fact alone: infos.js cellSize()
    def _cell(self, told, kind):
        if kind not in told.cells:
            return []
        x, y, wide, high = self.box
        w, h, rate, cell, more = wide - 2, high - 2, kind == "rate", told.cells[kind], (kind, told.more.get(kind))
        beside, under = min(w / (20 if rate else 17), h / 6.6), min(w / 13.5, h / 13.2) if rate else 0
        em, short, bare, tall = min(max(beside, under), MOST_CELL), False, False, under > beside
        if em < 10:
            short, tall = h / 6.6 < min(10, w / 14), False
            em = max(min(beside, 10), min(w / 13.5, h / (4.9 if short else 6.6), 11))
            bare = w / em < 18
        words = self._kept("cell", self.sheet.cell_wide(cell, more))
        em = max(min(em, w / (words + 2 * SIDE + 0.05)), min(em, 9))
        right, down, lines = w / em - SIDE, h / em, CELL if not short else CELL - 1.4
        graph = None
        if rate and not bare:
            if tall:
                own = min(9, down - 2 - lines - 1.3)
                top = (down - lines - 1.3 - own) / 2
                graph = SIDE, top + lines + 1, right - SIDE - 5 / em, own
            else:
                own = min(11, right - SIDE - words - 0.7 - 5 / em)
                graph = (right - own - 5 / em, 1, own, down - 1.9) if own > 2 else None
        if not (rate and tall):
            top = (down - lines) / 2
        what = cell, more, short
        frame = x + 1, y + 1
        return [self._ground([(x, y, wide, high, 6, CARD)], [])] + [self._picture(
            "words", frame, em, (0.6, 0.2, w / em - 1.2, down - 0.4), (what, graph), lambda pen: _large(pen, cell, more, SIDE, right, top, graph, short))]

    def _ground(self, frames, rules):
        return self.name + "ground", self.box, (frames, rules), lambda: self.sheet.ground(self.box, frames, rules)

    # ---- rows under a name: infos.js rowsSize()
    def _column(self, section, name, rows, heads):
        x, y, wide, high = self.box
        w, h, many = wide - 2, high - 2, max(1, len(rows))
        three = any("three" in row for row in rows)
        cut, room = (many + 1) // 2, lambda count: h / (3.6 + ROW * count)
        one, two = min(w / 21, room(many)), min(w / 42, room(cut)) if many > 2 and not three else 0
        need = self._kept("rows", max([self.sheet.row_wide(row) for row in rows], default=0))
        twice = 2 * need + 2 * SIDE + BETWEEN
        both = two > 1.12 * one and w / twice >= HARDLY
        em = min(max(two if both else one, min(LEAST, w / (36 if both else 18))), MOST_ROWS)
        need = twice if both else need + 2 * SIDE
        em = max(min(em, w / (need + 0.05)), min(em, HARDLY))
        close = h / (ABOVE + TITLE + 0.25 + ROW * (cut if both else many))  # with hardly anything under the last row
        if HARDLY <= close < em:
            em = close
        free = h / em - ABOVE - TITLE - UNDER
        fit = max(1, int((free + UNDER - 0.25) / ROW + 0.01))
        if both:
            cut = min(cut, fit)
            parts = [rows[:cut], rows[cut:2 * cut]]
        else:
            parts = [rows[:fit]]
        step = min(HIGHEST, max(ROW, free / max(1, len(parts[0]))))
        across = (w / em - 2 * SIDE - BETWEEN * (len(parts) - 1)) / len(parts)
        lefts = [SIDE + k * (across + BETWEEN) for k in range(len(parts))]
        first, rules = ABOVE + TITLE, []
        for left, part in zip(lefts, parts):
            rules += [(x + 1 + left * em, y + 1 + (first + k * step) * em, across * em, 1, THIN) for k in range(1, len(part))]

        def draw(pen):
            _title(pen, section, name, heads if three else (), SIDE, w / em - SIDE, ABOVE + 0.67)
            for left, part in zip(lefts, parts):
                for k, row in enumerate(part):
                    _row(pen, row, left, left + across, first + (k + 0.5) * step)
            if not rows:
                pen.text("–", w / em / 2, h / em / 2, "text", FAINT, "middle")

        end = first + step * max(1, len(parts[0])) if rows else h / em
        return [self._ground([(x, y, wide, high, 6, CARD)], rules),
                self._picture("words", (x + 1, y + 1), em, (0.6, 0.3, w / em - 1.2, min(h / em - 0.4, end) - 0.3), (section, name, parts, heads if three else None, w, h), draw)]

    # ---- the whole panel: infos.js wholeSize()
    def _whole(self, told):
        x, y, w, h = self.box
        sections = [(section,) + told.section(section) for section in SECTIONS]
        cells = [(told.cells[kind], (kind, told.more.get(kind))) for kind in infofacts.CELLS]
        rows = [self._kept(section, max([self.sheet.row_wide(row) for row in found], default=0)) for section, _, found in sections]
        large = [0.68 * self._kept(kind, self.sheet.cell_wide(cell, (kind, more))) for cell, (kind, more) in cells]  # they have smaller letters
        counts = [len(found) for _, _, found in sections]
        # Each way to lay it out: the size of the words the page takes, and the one with which all has room.
        ways = {"five": (min(40, max(12.6, min(0.0093 * (w + 16), 0.0205 * (h + 70)))), self._five(w, h, counts, rows, large))}
        for way in ("six", "four"):
            ways[way] = min(16.5, max(14, 0.0142 * (w + 16))), min(self._frames(way, w, h, counts, rows, large))
        way = "five" if w + 16 >= 1280 else "six" if w + 16 >= 1000 else "four"
        if ways[way][0] > ways[way][1]:  # the page has it go on below: here all of it is seen at once
            sizes = {each: min(ways[each]) for each in ways}
            best = max(sizes, key=sizes.get)
            way = way if sizes[way] > 0.9 * sizes[best] else best
        em = min(ways[way])
        frames, rules, places = (self._laid_five if way == "five" else functools.partial(self._laid, way))(w, h, em, counts)
        found = [self._ground(frames, rules)]
        for k, (cell, more) in enumerate(cells):
            left, top, wide, high, side, above = places[k]
            right = wide / em - side
            graph = None
            if more[0] == "rate":
                own = min(11 if way == "five" else 16, right - side - self._kept("rate words", self.sheet.cell_wide(cell, more)) - 0.7 - 5 / em)
                graph = (right - own - 5 / em, above + 0.35, own, CELL - 0.35) if own > 2 else None
            found.append(self._picture("cell%d" % k, (left, top), em, (side - 0.4, above - 0.1, wide / em - 2 * side + 0.8, CELL + 0.3), (cell, more, graph), functools.partial(
                _large, cell=cell, more=more, left=side, right=right, top=above, graph=graph)))
        for k, (section, name, own) in enumerate(sections):
            left, top, wide, side, above, step, cut = places[5 + k]
            parts = [own[0::2], own[1::2]] if cut else [own]
            across = (wide / em - 2 * side - BETWEEN * (len(parts) - 1)) / len(parts)
            heads = told.heads if any("three" in row for row in own) else ()
            found.append(self._picture("column%d" % k, (left, top), em, (side - 0.4, above - 0.1, wide / em - 2 * side + 0.8, TITLE + step * max(1, len(parts[0])) + 0.2), (section, name, own, heads, step, cut), functools.partial(
                self._rows, section=section, name=name, parts=parts, heads=heads, side=side, above=above, across=across, wide=wide / em, step=step)))
        return found

    @staticmethod
    def _rows(pen, section, name, parts, heads, side, above, across, wide, step):
        _title(pen, section, name, heads, side, wide - side, above + 0.67)
        for n, part in enumerate(parts):
            left = side + n * (across + BETWEEN)
            for k, row in enumerate(part):
                _row(pen, row, left, left + across, above + TITLE + (k + 0.5) * step)

    @staticmethod
    def _five(w, h, counts, rows, large):
        shares = [share * (w - 2) / sum(FIVE) for share in FIVE]
        return min([share / (max(need, own) + 2.75) for share, need, own in zip(shares, rows, large)] + [(h - 3) / (2 * 1.15 + CELL + 2 + TITLE + ROW * max(counts))])

    @staticmethod
    def _grid(way, counts):
        """Which places the columns have, of six: [(row, first, how many)]; then how high each row of them is, in em; `box`: its rows in two."""
        spots = [(0, 0, 2), (0, 2, 2), (0, 4, 2), (1, 0, 3), (1, 3, 3)] if way == "six" else [(0, 0, 3), (0, 3, 3), (1, 0, 3), (1, 3, 3), (2, 0, 6)]
        high = [0.0] * (spots[-1][0] + 1)
        for (row, _, _), count, last in zip(spots, counts, (False,) * 4 + (way == "four",)):
            high[row] = max(high[row], ABOVE + TITLE + 0.4 + 2.05 * ((count + 1) // 2 if last else count))
        return spots, high

    def _frames(self, way, w, h, counts, rows, large):
        """The sizes of words with which each of its frames has room."""
        spots, high = self._grid(way, counts)
        one = (w - 5 * GAP) / 6
        wide = lambda many: many * one + (many - 1) * GAP - 2  # noqa: E731
        found = [(h - (len(high) + 1) * GAP - (len(high) + 2) * 3) / (2 * (CELL + 1.65) + sum(high))]  # 3: its lines, and whole points
        found += [wide(2 if k < 3 else 3) / (own + 2 * SIDE + 0.05) for k, own in enumerate(large)]
        for k, ((_, _, many), need) in enumerate(zip(spots, rows)):
            both = way == "four" and k == 4
            found.append(wide(many) / ((2 * need + BETWEEN if both else need) + 2 * SIDE + 0.05))
        return found

    def _laid(self, way, w, h, em, counts):
        """Its frames, the lines in them, and where each piece is: for a cell (left, top, wide, high, side, above), for a column
        (left, top, wide, side, above, a row's height, how many rows in the first of two columns, 0 for one)."""
        x, y = self.box[:2]
        spots, high = self._grid(way, counts)
        one, tall = (w - 5 * GAP) / 6 + GAP, (CELL + 1.65) * em + 2
        frames, rules, places = [], [], []
        for row, first, many in ((0, 0, 2), (0, 2, 2), (0, 4, 2), (1, 0, 3), (1, 3, 3)):
            left, top = round(x + first * one), round(y + row * (tall + GAP))
            wide = round(x + (first + many) * one) - GAP - left
            frames.append((left, top, wide, round(tall), 6, WHOLE))
            places.append((left + 1, top + 1, wide - 2, tall - 2, SIDE, 0.8))
        tops = [y + 2 * (tall + GAP)]
        for each in high:
            tops.append(tops[-1] + each * em + 2 + GAP)
        for k, ((row, first, many), count) in enumerate(zip(spots, counts)):
            left, top, cut = round(x + first * one), round(tops[row]), (count + 1) // 2 if way == "four" and k == 4 else 0
            wide = round(x + (first + many) * one) - GAP - left
            frames.append((left, top, wide, round(high[row] * em) + 2, 6, WHOLE))
            places.append((left + 1, top + 1, wide - 2, SIDE, ABOVE, 2.05, cut))
            parts = (cut, count - cut) if cut else (count,)
            across = ((wide - 2) / em - 2 * SIDE - BETWEEN * (len(parts) - 1)) / len(parts)
            for n, own in enumerate(parts):
                rules += [(left + 1 + (SIDE + n * (across + BETWEEN)) * em, top + 1 + (ABOVE + TITLE + 2.05 * j) * em, across * em, 1, THIN) for j in range(1, own)]
        return frames, rules, places

    def _laid_five(self, w, h, em, counts):
        """The same, in one."""
        x, y = self.box[:2]
        above = min(3, max(1.15, 0.03 * (h + 70) / em), ((h - 3) / em - CELL - 2 - TITLE - ROW * max(counts)) / 2)
        tall = (2 * above + CELL) * em
        rules, places, columns, left = [(x + 1, y + 1 + tall, w - 2, 1, EDGE)], [], [], x + 1.0
        free = (h - 3 - tall) / em - 1.1 - TITLE - 0.9
        for k, (share, count) in enumerate(zip(FIVE, counts)):
            wide, side = share * (w - 2) / sum(FIVE), 1.35
            step = min(HIGHEST, max(ROW, free / max(1, count)))
            if k:
                rules += [(left, y + 1 + 1.05 * em, 1, tall - 2.1 * em, THIN), (left, y + 2 + tall + 1.05 * em, 1, h - 3 - tall - 2.1 * em, THIN)]
            rules += [(left + side * em, y + 2 + tall + (1.1 + TITLE + j * step) * em, wide - 2 * side * em, 1, THIN) for j in range(1, count)]
            places.append((left, y + 1, wide, tall, side, above))
            columns.append((left, y + 2 + tall, wide, side, 1.1, step, 0))
            left += wide
        return [(x, y, w, h, 10, WHOLE)], rules, places + columns


def _large(pen, cell, more, left, right, top, graph=None, short=False):
    """A large fact: its name, what it is, and a line under; `graph`: where the last minute of the bitrate is."""
    (name, value, unit, under), (kind, more) = cell, more
    first, second, third = (top + each for each in LINES)
    if graph:
        x, y, wide, high = graph
        if len(more[0]) > 1:
            size, px = pen.size, pen.px * pen.size
            pen.part.curve(x * size, y * size, wide * size + 6 * px, high * size, more[0], 1.12 * max(max(more[0]), more[1] or 0), infofacts.PAST + 1, more[1], px)
        right = x - 0.6 if y < third else right
    room = right - left
    pen.text(name, left, first, "name", DIM, room=room)
    if kind == "kind" and more[0]:  # what the video is, then what the box makes of it
        fonts, wide = FONTS[pen.size]["turns"], lambda font: pen.letters.wide_of(infosheet._plain(value + more[0]), font) / pen.size
        font = next((each for each in fonts if wide(each) <= room - 2.33), fonts[-1])
        end = pen.part.text(value, left * pen.size, second * pen.size, font, DIM) / pen.size
        pen.text(("turns",), end + (2.33 - 1.11) / 2, second, "signs", DIM)
        pen.part.text(more[0], (end + 2.33) * pen.size, second * pen.size, font, INK)
    else:
        at = left
        if kind == "goes":
            pen.dot(left, second, 0.7, GOES[more])
            at = left + 1.4
        after = (0.4 + pen.letters.wide_of(infosheet._plain(unit), FONTS[pen.size]["unit"][0]) / pen.size) if unit else 0.78 + tag_wide(pen.letters, more[1]) if kind == "kind" and more[1] else 0
        end = pen.text(value, at, second, "value", INK, room=right - at - after)
        if unit:
            pen.text(unit, end + 0.4, second + 0.2, "unit", DIM)
        elif after:  # what else the video has
            pen.tag(more[1], end + 0.78, second)
    if not short:
        pen.text(under, left, third, "text", DIM, room=room)


def _title(pen, section, name, heads, left, right, y):
    if section:
        pen.text((section,), left, y, "signs", DIM)
        left += SIGN
    end = right
    for words, back in zip(heads, (0,) + TWO):
        end = pen.text(words, right - back, y, "head", FAINT, "right") - 0.6
    pen.text(name.upper(), left, y, "title", DIM, room=end - left)


def _row(pen, row, left, right, y):
    at = pen.text(row["name"], left, y, "text", DIM)
    if row["badge"]:
        at = pen.tag(row["badge"], at + 0.5, y)
    if "three" in row:
        for words, back in zip(reversed(row["three"]), (0,) + TWO):
            pen.text(words, right - back, y, "bold", INK, "right")
        return
    if "tags" in row:
        for words, there in reversed(row["tags"]):
            right -= tag_wide(pen.letters, words)
            pen.tag(words, right, y, GREEN if there else FAINT, (75, 128, 97) if there else EDGE)
            right -= 0.45
        return
    value, more = row["value"], row["more"]
    if "cores" in row and row.get("alone"):  # on a line of its own (x86): the bars from the left edge, as many as there are, as wide as the line lets them be
        count = len(row["cores"])
        scale = min(1.0, (right - left) / (1.06 * count))
        pitch, thin = 1.06 * scale, 0.78 * scale
        for k, busy in enumerate(row["cores"]):
            x = left + pitch * k
            pen.rounded(x, y - 0.67, thin, 1.34, min(0.11, thin / 2), EMPTY)
            if busy >= 2:
                pen.rounded(x, y + 0.67 - 1.34 * busy / 100, thin, 1.34 * busy / 100, min(0.11, thin / 2, 0.67 * busy / 100), INK)
        return
    if "bar" in row or "cores" in row:
        pen.text(value, right, y, "bold", INK, "right")
        if "bar" in row:
            pen.bar(right - 3.35 - 5.4, y, 5.4, row["bar"] / 100)
            return
        for k, busy in enumerate(row["cores"]):
            x = right - 3.2 - 0.78 - 1.06 * (len(row["cores"]) - 1 - k)
            pen.rounded(x, y - 0.67, 0.78, 1.34, 0.11, EMPTY)
            if busy >= 2:
                pen.rounded(x, y + 0.67 - 1.34 * busy / 100, 0.78, 1.34 * busy / 100, min(0.11, 0.67 * busy / 100), INK)
        return
    room, wide = right - at - 0.5 - (1 if "dot" in row else 0), lambda words, font: pen.letters.wide_of(infosheet._plain(words), FONTS[pen.size][font][0]) / pen.size
    if value and more and wide(value, "bold") + 0.35 + wide(more, "more") > room:
        more = ""
    if more:
        right = pen.text(more, right, y, "more", DIM, "right", room) - 0.35
    if value:
        right = pen.text(value, right, y, "bold", INK, "right", room)
    if "dot" in row:
        pen.dot(right - 1, y, 0.5, GREEN if row["dot"] else OFF)
