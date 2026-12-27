"""What the settings' large page (settingspage.py) and the panel at the side of the video (settingsside.py) are both made of: a window of our
own (skinfile.py) on 1920 x 1080, whose pictures and words have names, and are told only what changes in them.

What is seen is said by one property of Kodi's home window, a word for each thing there is: so all that a key changes there changes
in the same picture. Kodi cannot tell how wide a text is: skinletters.py works it out from the letters of the skin there is.
"""

import contextlib
import os
import threading

import colours
import skinfile
import skinletters
import xbmcgui
from words import LANGUAGES

HOME = 10000
# The remote's keys, as Kodi numbers what they do
GO_LEFT, GO_RIGHT, GO_UP, GO_DOWN, PAGE_UP, PAGE_DOWN, SELECT = 1, 2, 3, 4, 5, 6, 7
NEXT, PREVIOUS, PLAY = 14, 15, (68, 79, 229)  # the keys that skip in a film: the tabs beside; and play or pause
BACK = (9, 10, 13, 92)
LEFT, RIGHT, CENTRE = 0x4, 0x5, 0x6  # Kodi's alignments, each centred on its height
FONTS = {"title": "font14", "row": "font13", "small": "font12", "head": "font10", "number": "font60"}  # Kodi's names for the letters
INK, NAME, SOFT, DIM = "0xFFF3F5F8", "0xFFDFE3EA", "0xFFA9B0BC", "0xFF7A818F"
EMPTY, FILLED = "0xFF3A404B", "0xFFAEB5C1"  # the squares of a row, the one it has
WHITE = "0xFFFFFFFF"
VIEW_BACK = (17, 19, 22)  # panel.BACK
SQUARE, EACH = 8, 15  # how large a value's square is, and from one to the next
AIR = 16  # between the squares and the value


def argb(rgb, alpha=1.0):
    return "0x%02X%02X%02X%02X" % (round(255 * min(1.0, max(0.0, alpha))), *(int(round(each)) for each in rgb[:3]))


def lighter(rgb):
    """An accent as it is seen over a dark ground."""
    return tuple(round(each + (255 - each) * 0.18) for each in rgb)


class _Piece:
    def __init__(self, control, box, text="", file="", colour="", turn=0.0):
        self.control, self.box, self.text, self.file, self.colour, self.turn = control, tuple(box), text, file, colour, turn


class Face(skinfile.Window):
    size = "1080i"

    def __init__(self, media, name):
        super().__init__()
        self.letters = skinletters.of_kodi()
        self.media, self._name = media, name
        self._condition = "String.Contains(Window(Home).Property(%s),_%%s_)" % name
        self._group = None
        self.made, self.door = {}, threading.RLock()  # one at a time: the remote's keys, the pictures that come
        self._home, self._seen, self.tokens = xbmcgui.Window(HOME), None, set()

    # ---- what there is
    def image(self, name, box, file="", colour=WHITE, token=None):
        box = tuple(int(round(each)) for each in box)
        self._add(name, _Piece(skinfile.Image(*box, self.path(file), colorDiffuse=colour), box, file=file, colour=colour), token)

    def label(self, name, x, middle, wide_, font, colour, align=LEFT, text="", token=None):
        """`x`: where it begins, ends or has its middle, as `align` says."""
        high = 2 * skinletters.MOST[FONTS[font]]
        left = x if align == LEFT else x - wide_ if align == RIGHT else x - wide_ / 2
        box = tuple(int(round(each)) for each in (left, middle - high / 2, wide_, high))
        self._add(name, _Piece(skinfile.Label(*box, text, font=FONTS[font], textColor=colour, alignment=align), box, text=text), token)

    def _add(self, name, piece, token):
        assert name not in self.made, name
        self.made[name] = piece
        piece.control.group = self._group
        if token:
            piece.control.setVisibleCondition(self._condition % token)

    @contextlib.contextmanager
    def together(self, slides):
        """What is added within goes where they say: (how far to the right, how far down, the word that says so), and in how many ms."""
        before = self._group
        self._group = skinfile.Group([("conditional", "effect=slide end=%d,%d time=%d%s condition=%s" % (
            x, y, time, " tween=cubic easing=inout" * bool(time), self._condition % token)) for x, y, token, time in slides], before)
        yield
        self._group = before

    def across(self, text, font):
        """How wide that is."""
        return self.letters.wide(text, FONTS[font])

    def path(self, file):
        """A file of the add-on's media, or one that has a place of its own."""
        return os.path.join(self.media, file) if file and not os.path.isabs(file) else file

    def begin(self):
        """All of it is there: the window's file can be written."""
        self.addControls([piece.control for piece in self.made.values()])
        self.will_change(self.made.values())

    # ---- what changes
    def differs(self, name, file, box, colour, turn):
        """How many calls to Kodi put() would make for a picture to be so."""
        piece = self.made[name]
        box = self._whole(box)
        return (box[:2] != piece.box[:2]) + (box[2] != piece.box[2]) + (box[3] != piece.box[3]) + (file != piece.file) + (colour != piece.colour) + (turn != piece.turn)

    @staticmethod
    def _whole(box):
        box = tuple(int(round(each)) for each in box)
        return box[:2] + tuple(max(1, each) for each in box[2:])

    def put(self, name, text=None, file=None, colour=None, box=None, turn=None):
        """Tell it what is new, if it is."""
        piece = self.made[name]
        control = piece.control
        if text is not None and text != piece.text:
            piece.text = text
            control.setLabel(text)
        if box is not None:
            box = self._whole(box)
            if box != piece.box:
                piece.box = box
                control.setPosition(*box[:2])
                control.setWidth(box[2])
                control.setHeight(box[3])
        if colour is not None and colour != piece.colour:
            piece.colour = colour
            control.setColorDiffuse(colour)
        if file is not None and file != piece.file:
            piece.file = file
            control.setImage(self.path(file), False)
        if turn is not None and turn != piece.turn:
            piece.turn = turn
            control.setAnimations([("conditional", "effect=rotate start=%.2f end=%.2f center=auto time=0 condition=true" % (-turn, -turn))])

    def reach(self, name, x, wide_, align=LEFT):
        """A label moved sideways, and as wide as that."""
        _, top, _, high = self.made[name].box
        self.put(name, box=(x if align == LEFT else x - wide_ if align == RIGHT else x - wide_ / 2, top, wide_, high))

    def see(self, tokens):
        self.tokens = set(tokens)
        shown = "".join("_%s_" % token for token in sorted(tokens))
        if shown != self._seen:
            self._seen = shown
            self._home.setProperty(self._name, shown)

    def over(self):
        """The window is closed: nothing of it stays."""
        self._home.clearProperty(self._name)
        skinfile.keep(self)

    def onControl(self, control):
        pass


class Lines(Face):
    """A window with the rows of the tab shown, one below the other under their titles: `c` (allsettings.All), `rows` (Rows), `tab`, and `at` and
    `top`, which of its rows the remote is on and the first line seen of each tab. The measures are those of the large page.

    All that differs on the row the remote is on has controls of its own on every line: from one row to the next Kodi is told in one go.
    And each line is a row's own as long as it is seen, wherever that is: as they scroll, or as a value adds rows or takes some away, the
    others go to their new place all at once with their words, and only those that come are to be written, out of sight."""

    SLOT, FIRST, SLOTS = 62, 48, 16  # a line's height, from where down, how many are seen
    SPARE = 6  # lines besides: a value that adds rows has them there
    NAME_X, VALUE_X, INDENT = 305, 850, 24  # where a name begins, where all of a row ends but its arrow, and a row that depends on another
    BACK, BACK_FILE, MARK = (281, 607), "set_row.png", (4, 15)  # behind the row the remote is on; its mark: how wide, how far from its ends
    NAMES, VALUES, HEAD_DOWN = "row", "row", 12  # the letters; how far below a line's middle a title is
    LONG, SHORT, THICK, KNOB = 170, 70, 5, 17  # a slider: how long, the least there is any use for, how thick, its knob
    ARROW, CLEAR = 22, 12  # what the arrow before a value takes, and what is left free after a name
    INKS = 1.0  # how large the colours a row is about are
    SCROLL = 895
    DOWN = ("a", 1), ("b", 2), ("c", 4), ("d", 8)  # so many lines down from the first one's place, together up to 15
    OF_A_LINE = "head", "on", "off", "slide", "dots", "bar", "litbar", "dot", "litdot", "ink", "prev", "next"  # its words for what is seen

    def _lines(self):
        """Their controls, once."""
        self._on, self._seen_at, self._round = {}, {}, 0  # {what a line is about: the line}; when each was seen last, in rounds of _list()
        self._fresh, self._taken = set(), set()  # those that have just changed to another row; and which of them were seen
        for k in range(self.SLOTS + self.SPARE):
            with self.together([(0, self.SLOT * lines, "down%d%s" % (k, each), 0) for each, lines in self.DOWN]):
                self._line(k)

    def _line(self, k):
        y = self.FIRST  # all of them: each goes down from there
        middle = y + self.SLOT / 2
        self.label("head%d" % k, self.NAME_X, middle + self.HEAD_DOWN, self.VALUE_X - self.NAME_X, "head", DIM, token="head%d" % k)
        self.image("back%d" % k, (self.BACK[0], y + 2, self.BACK[1], self.SLOT - 4), self.BACK_FILE, token="on%d" % k)
        self.image("mark%d" % k, (self.BACK[0] + 1, y + self.MARK[1], self.MARK[0], self.SLOT - 2 * self.MARK[1]), "white.png", token="on%d" % k)
        self.image("track%d" % k, (0, middle, self.LONG, self.THICK), "set_track.png", EMPTY, token="slide%d" % k)
        self.image("dots%d" % k, (0, middle - 2, 10, SQUARE), "set_dots_2.png", EMPTY, token="dots%d" % k)
        for lit in "", "lit":  # elsewhere, and on the row the remote is on
            self.image("%sfill%d" % (lit, k), (0, middle, 10, self.THICK), "white.png", FILLED, token="%sbar%d" % (lit, k))
            self.image("%sknob%d" % (lit, k), (0, middle + self.THICK // 2 - self.KNOB // 2, self.KNOB, self.KNOB), "set_knob.png", NAME, token="%sbar%d" % (lit, k))
            self.image("%sdot%d" % (lit, k), (0, middle - 2, SQUARE, SQUARE), "white.png", FILLED, token="%sdot%d" % (lit, k))
        self.image("ink%d" % k, (0, middle - 4, 112, 12), "", token="ink%d" % k)
        self.label("prev%d" % k, 0, middle, 30, self.NAMES, SOFT, RIGHT, "‹", "prev%d" % k)
        self.label("next%d" % k, self.VALUE_X + 10, middle, 30, self.NAMES, SOFT, text="›", token="next%d" % k)
        for state, colour in ("off", NAME), ("on", INK):
            self.label("name%d%s" % (k, state), self.NAME_X, middle, 560, self.NAMES, colour, token="%s%d" % (state, k))
            self.label("value%d%s" % (k, state), self.VALUE_X, middle, 400, self.VALUES, SOFT if state == "off" else INK, RIGHT, token="%s%d" % (state, k))

    def entries(self):
        """[(a title's text, None) or (its number, a row)] of the tab, one after the other."""
        found = []
        for title, rows in self.c.groups(self.tab):
            found.append((title, None))
            found += [(title, row) for row in rows]
        return found

    @property
    def row(self):
        rows = self.c.rows(self.tab)
        return rows[min(self.at[self.tab], len(rows) - 1)]

    def _scrolled(self, entries):
        """The first entry shown: as before, but for the row the remote is on, its title and the one after it to be there."""
        at = next(k for k, each in enumerate(entries) if each[1] == self.row)
        first = min(self.top[self.tab], max(0, at - 1))
        first = max(first, min(at + 1, len(entries) - 1) - self.SLOTS + 1)
        self.top[self.tab] = min(first, max(0, len(entries) - self.SLOTS))
        return self.top[self.tab]

    def _list(self, lit):
        """All of them; `lit`: whether the remote is on one of them."""
        c, said, entries, seen = self.c, self.rows.said, self.entries(), set()
        first, accent, here = self._scrolled(entries), argb(self.rows.accent(c)), self.row
        for place, (k, (title, row)) in enumerate(self._placed(entries[first:first + self.SLOTS])):
            seen |= {"down%d%s" % (k, each) for each, lines in self.DOWN if place & lines}
            if row is None:
                self.put("head%d" % k, text=said.say(title).upper())
                seen.add("head%d" % k)
                continue
            on = row == here and lit
            seen.add("%s%d" % ("on" if on else "off", k))
            self._row(k, row, accent, seen)
        if first + self.SLOTS < len(entries):
            seen.add("more")
        if len(entries) > self.SLOTS:
            whole = self.SLOT * self.SLOTS - 20
            self.put("scroll", box=(self.SCROLL, self.FIRST + whole * first / len(entries), 3, whole * self.SLOTS / len(entries)))
            seen.add("scroll")
        return seen

    def _placed(self, entries):
        """[(its line, the entry)]: the one it has already, else the one that has been out of sight for the longest."""
        abouts = [(self.tab, *each) for each in entries]
        there = {k for k in range(self.SLOTS + self.SPARE) if not self.tokens.isdisjoint(("head%d" % k, "on%d" % k, "off%d" % k))}
        mine = {self._on[each] for each in abouts if each in self._on}
        free = sorted((k for k in range(self.SLOTS + self.SPARE) if k not in mine), key=lambda k: (k in there, self._seen_at.get(k, 0)))
        self._round += 1
        found, self._taken = [], set()
        self._fresh = set()
        for about, entry in zip(abouts, entries):
            if about not in self._on:
                k = free.pop(0)
                self._on = {each: line for each, line in self._on.items() if line != k}
                self._on[about] = k
                self._fresh.add(k)
                if k in there:
                    self._taken.add(k)
            found.append((self._on[about], entry))
            self._seen_at[self._on[about]] = self._round
        return found

    def _without(self, seen, lines):
        """What there is to see, but for those lines."""
        return seen - {"%s%d" % (name, k) for k in lines for name in self.OF_A_LINE}

    @staticmethod
    def _lit(tokens):
        return {each for each in tokens if each[:2] == "on" and each[2:].isdigit() or each[:3] == "at_"}

    def _show(self, seen, changed):
        """That is what there is to see from now on, once Kodi is told what is new in it. `changed`: by another value of a row: what
        was there stays until all is told. Else the row the remote is on is seen there at once, then the words that are new."""
        if changed:
            if self._taken:
                self.see(self._without(self.tokens, self._taken))
        elif self._fresh or self._lit(seen) != self._lit(self.tokens):
            self.see(self._without(seen, self._fresh))
        self.give()
        self.see(seen)

    def _place_of(self, row):
        """How many of the tab's entries are before that row, None if it is not there."""
        return next((k for k, each in enumerate(self.entries()) if each[1] == row), None)

    def _stay(self, row, before):
        """A value was changed, there may be more rows above now, or fewer: the remote is on the same one still, where it was seen;
        `before`: its _place_of() until then."""
        rows, now = self.c.rows(self.tab), self._place_of(row)
        if now is None:
            self.at[self.tab] = min(self.at[self.tab], len(rows) - 1)
        else:
            self.at[self.tab], self.top[self.tab] = rows.index(row), max(0, self.top[self.tab] + now - before)

    def _wrapped(self, text, font, wide, most):
        """The words on lines as wide as that, so many at the most."""
        lines = [""]
        for word in text.split(" "):
            longer = lines[-1] + " " * bool(lines[-1]) + word
            if lines[-1] and len(lines) < most and self.across(longer, font) > wide:
                lines.append(word)
            else:
                lines[-1] = longer
        return lines

    def _named(self, row, name, room):
        """What a row is called where there is so much room."""
        return name

    def _row(self, k, row, accent, seen):
        """A row, from the right: the slider or the squares, its value, the colours it is about; its name has what is left."""
        c, on = self.c, "on%d" % k in seen
        lit, whole = "lit" if on else "", self.VALUE_X - self.NAME_X
        middle, x, right = self.FIRST + self.SLOT / 2, self.NAME_X + self.INDENT * c.child(row), self.VALUE_X
        name, value, _, ink = self.rows.said.row(c, row)
        slider = c.slider(row)
        values, ink = None if slider is not None else self.rows.values(c, row), self.rows.swatch(c, row, ink)
        if ink:
            file, tint, (wide, high) = ink
            wide, high = round(wide * self.INKS), round(high * self.INKS)
        long = self.LONG if slider is not None else EACH * len(values) - EACH + SQUARE if values and len(values) > 1 else 0
        parts = self.across(value, self.VALUES), wide + AIR if ink else 0
        name = self._named(row, name, right - x - sum(parts) - long - 2 * AIR - self.ARROW - self.CLEAR)
        held = "[B]%s[/B]" % name
        room = int(right - x - sum(parts) - (self.ARROW + self.CLEAR + self.across(held, self.NAMES)) - AIR) - 2  # for the slider or the squares
        if slider is not None:
            long = min(long, room)
        if long and long <= room and (slider is None or long > self.SHORT):
            start = right - long
            if slider is not None:
                self.put("track%d" % k, box=(start, middle, long, self.THICK))
                for each, colour in ("", None), ("lit", accent):
                    self.put("%sfill%d" % (each, k), box=(start + 1, middle, (long - 2) * slider, self.THICK), colour=colour)
                    self.put("%sknob%d" % (each, k), box=(start + (long - self.KNOB) * slider, middle + self.THICK // 2 - self.KNOB // 2, self.KNOB, self.KNOB), colour=colour)
                seen |= {"slide%d" % k, "%sbar%d" % (lit, k)}
            else:
                options, now = c.options(row)
                self.put("dots%d" % k, file="set_dots_%d.png" % len(values), box=(start, middle - 2, long, SQUARE))
                for each, colour in ("", None), ("lit", accent):
                    self.put("%sdot%d" % (each, k), box=(start + EACH * list(options).index(now), middle - 2, SQUARE, SQUARE), colour=colour)
                seen |= {"dots%d" % k, "%sdot%d" % (lit, k)}
            right = start - AIR
        for state, words in ("off", name), ("on", held):
            self.put("name%d%s" % (k, state), text=words)
            self.put("value%d%s" % (k, state), text=value)
            self.reach("value%d%s" % (k, state), right, max(whole * 0.6, parts[0] + 20), RIGHT)  # as wide each time: that much less to tell Kodi
        left = right - parts[0]
        if ink:
            left -= AIR + wide
            self.put("ink%d" % k, file=file, colour=tint, box=(left, middle + 2 - high / 2, wide, high))
            seen.add("ink%d" % k)
        room = left - self.ARROW - self.CLEAR - x
        for state in ("off", "on"):
            self.reach("name%d%s" % (k, state), x, whole if self.across(held, self.NAMES) <= room else room)  # Kodi cuts what is longer
        self.put("mark%d" % k, colour=accent)
        if not c.opens(row):
            self.reach("prev%d" % k, left - 10, 30, RIGHT)
        if on:
            seen |= {"next%d" % k} | {"prev%d" % k for _ in range(not c.opens(row))}


# ---- What a row shows besides its words --------------------------------------------------------------

class Rows:
    """What each row looks like, in the language and with the accent chosen."""

    def __init__(self, addon, paints, across):
        self._addon, self._paints, self._across, self._told = addon, paints, across, {}
        self.said = self.language = None

    def speak(self, c):
        """The texts of the language chosen: whether that is another than before."""
        import allsettings

        language = c.general.language
        if language == self.language:
            return False
        self.language = language
        self.said = allsettings.Said(self._addon, LANGUAGES[language])
        self._told.clear()
        return True

    def accent(self, c):
        return lighter(colours.ACCENTS[c.general.accent][0])

    def values(self, c, row):
        """The words of its few values, None for a row without: worked out once for the same values of all the others."""
        options = c.options(row)
        if not options or len(options[0]) > 9:
            return None
        key = row, tuple(options[0])
        if key not in self._told:
            self._told[key] = [text for text, _ in self.said.values(c, row)]
        return self._told[key]

    def widest(self, c, row, value):
        """The widest its value may be."""
        if c.slider(row) is not None:
            return ("-500 ms" if row.endswith("offset_ms") else self.said.percent(100))
        return max(self.values(c, row) or [value], key=lambda text: self._across(text, "row"))

    def swatch(self, c, row, colour):
        """(the file of the colours it chooses, how wide), None for the others."""
        found = c.swatch(row)
        if found:
            from colourwindow import painted, ramp

            rgbs = tuple(tuple(int(v) for v in each[:3]) for each in found)
            return self._paints.get(("bar", rgbs), lambda: (256, 1, painted(bytes(range(256)), b"\xff" * 256, ramp(rgbs)))), WHITE, (112, 12)
        return colour and ("white.png", argb(colour), (22, 22))

