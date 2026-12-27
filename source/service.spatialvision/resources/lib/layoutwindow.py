"""The speaker layout window, "Disposition des enceintes": the speakers on the floor, the subwoofers, the
pairs up high and how the room looks, chosen with the remote while the room on the left shows them.
RunScript(service.spatialvision,speakers), the button of the add-on's settings: run(addon).

A script's dialog, laid out on 1280 x 720 whatever the screen (default.py's _Address). The geometry is
the mock-ups' (configurateur_v2.py, siege/fenetre.py), in pixels of a 1920 x 1080 skin, divided by SKIN.

Kodi cannot measure a text: every x is fixed. A value of the column is right-aligned at a fixed x, or
left-aligned just after its colour square, and the "‹" before a right-aligned value is part of its text.
Only fonts every skin has (font13 is the one Kodi falls back on), and only the add-on's own pictures.

Each call to a control waits for Kodi's GUI. So all that may ever be seen is made once, at the start, by
Kodi itself from one file (skinfile.py), and each control is shown or hidden by one window property, as overlay.py does: its visible condition is
String.Contains(Window(Home).Property(spatialvision.speakers),_token_). A key then changes that property
once, so that the whole window changes in the same frame, and the few texts that changed.

The values themselves (Choice) need no Kodi, for the tests on a PC.
"""

import os
import unicodedata

import scene
from colours import ACCENTS
from words import sayer

from scene import (
    _DEPTH, _HEIGHT, BALL, BEHIND, CUBE_PICTURE, CUBES, DRIVER_PICTURE, EAR, FIRST_PAIRS, FLOOR_ORDER, FLOORS,
    FOUR_CORNERS, PAIR_KINDS, PAIRS, PANEL_H, PANEL_W, PLACES, SEAT_HIDES, SEAT_KINDS, SEATS, SHADOW_LIGHT, SPOTS_UP,
    STAND_WIDTH, STEM_LIGHT, SUBWOOFERS, Layout, lifted, project,
)

# ---- The values, and how they change -----------------------------------------------------------------

STYLES = ("auto", "glass", "solid")  # as the row shows them, one after the other
STYLE_SETTING = {"glass": 0, "solid": 1, "auto": 2}  # the setting "cubes"
# What a pair up high may be, in the order a row shows them: Avant · Top, Avant · Height, Avant · Height
# in line with the middle Tops, the same against the wall, Centre · Top, Centre · Height, Arrière · Top, ... (none
# in line in the middle).
PAIR_VALUES = [(spot, kind) for spot in SPOTS_UP for kind in PAIR_KINDS if (spot, kind) in PAIRS]
DRAWN = {pair: Layout(names[:1]).kinds[0] for pair, names in PAIRS.items()}  # its colour: "top" or "height"
APPEARANCE = ("style", "marks", "wave")  # the seat is chosen in "Apparence de la scène" (colourwindow.py)


def _next(values, current, way):
    values = list(values)
    return values[(values.index(current) + way) % len(values)]


def _stands(addon):
    """« Pieds des enceintes » as the settings keep it (scene.STANDS), the first for a value past them."""
    number = addon.getSettingInt("speaker_stands")
    return scene.STANDS[number] if 0 <= number < len(scene.STANDS) else scene.STANDS[0]


class Choice:
    """What the window shows and saves: the room's speakers, and how the room looks."""

    def __init__(self, floor=7, subwoofers=1, pairs=FIRST_PAIRS[2], style="auto", marks=True, seat="armchair",
                 screen=1.0, wave=True, stands=scene.STANDS[0], behind=False):
        layout = Layout.chosen(floor, subwoofers, pairs)  # what is not a room of its own is made one
        self.floor, self.subwoofers, self.pairs = layout.floor, layout.subwoofers, list(layout.pairs)
        self.behind = bool(behind)  # « Surrounds »: a little behind (scene.BEHIND), not at the sides
        self.style = style if style in STYLES else "auto"
        self.marks = bool(marks)
        self.wave = bool(wave)  # « Onde des caissons »: the rings on the floor around the subwoofers, with the bass
        self.seat = seat if seat in SEAT_KINDS else SEAT_KINDS[0]  # shown as the settings have them, not changed
        self.screen = screen  # how opaque the picture surface is, 0 when hidden
        # « Pieds des enceintes » (chosen in "Apparence de la scène"): in the high room, a stand under each
        # speaker at ear height, dark or light, or none (scene.STANDS); shown as the settings have it, not
        # changed here
        self.stands = stands if stands in scene.STANDS else scene.STANDS[0]

    @classmethod
    def read(cls, addon):
        """From the add-on's settings."""
        layout = Layout.of(addon)
        cubes = addon.getSettingInt("cubes")
        seat = addon.getSettingInt("seat")
        screen = max(1, addon.getSettingInt("screen_opacity")) / 100.0 if addon.getSettingBool("screen") else 0.0
        return cls(layout.floor, layout.subwoofers, layout.pairs,
                   next((style for style, n in STYLE_SETTING.items() if n == cubes), "glass"),
                   addon.getSettingBool("speaker_lines"), SEAT_KINDS[seat] if 0 <= seat < len(SEAT_KINDS) else None,
                   screen, addon.getSettingBool("sub_wave"), _stands(addon), layout.behind)

    def settings(self):
        """{setting: (type, value)} as the add-on keeps them."""
        return {
            "floor": ("Int", self.floor), "subwoofers": ("Int", self.subwoofers),
            "heights": ("String", self.layout().written()),
            "cubes": ("Int", STYLE_SETTING[self.style]), "speaker_lines": ("Bool", self.marks),
            "sub_wave": ("Bool", self.wave), "surrounds_behind": ("Bool", self.behind),
        }

    def layout(self):
        return Layout.chosen(self.floor, self.subwoofers, self.pairs, self.behind)

    def look(self):
        """The cubes shown: glass, or solid. Automatique is glass, as a layout is for immersive sound."""
        return "solid" if self.style == "solid" else "glass"

    def rows(self):
        """The rows of the column, top to bottom: « Surrounds » if there are some at the sides, one "pair<n>"
        for each pair up high."""
        return (["floor"] + ["behind"] * any(name in BEHIND for name in FLOORS[self.floor]) + ["subwoofers", "heights"]
                + ["pair%d" % n for n in range(1, len(self.pairs) + 1)]
                + [row for row in APPEARANCE if row != "wave" or self.subwoofers])  # no subwoofer: no wave

    def step(self, row, way):
        """The value before (way -1) or after (1) on that row, round and round."""
        if row == "floor":  # a key of FLOORS: 4 in the four corners is one of its own
            self.floor = _next(FLOOR_ORDER, self.floor, way)
        elif row == "behind":
            self.behind = not self.behind
        elif row == "subwoofers":
            self.subwoofers = _next(sorted(SUBWOOFERS), self.subwoofers, way)
        elif row == "heights":
            self.count(_next(sorted(FIRST_PAIRS), len(self.pairs), way))
        elif row.startswith("pair"):
            n = int(row[4:]) - 1
            taken = {spot for other, (spot, _) in enumerate(self.pairs) if other != n}
            self.pairs[n] = _next([value for value in PAIR_VALUES if value[0] not in taken], self.pairs[n], way)
        elif row == "style":
            self.style = _next(STYLES, self.style, way)
        elif row == "marks":
            self.marks = not self.marks
        elif row == "wave":
            self.wave = not self.wave

    def count(self, pairs):
        """So many pairs up high: where Dolby has them at first, those at a spot that stays keeping their kind."""
        kinds = dict(self.pairs)
        self.pairs = [(spot, kinds.get(spot, kind)) for spot, kind in FIRST_PAIRS[pairs]]

    def options(self, row):
        """(the values of a row of a few, in order, the one it has now); None for a pair up high: up to ten,
        and no room for their squares before its value. In the windows the choice the add-on starts with comes
        first, on the left, but for a number (the speakers, the subwoofers, the pairs): in its own order."""
        return {"floor": (FLOOR_ORDER, self.floor), "subwoofers": (sorted(SUBWOOFERS), self.subwoofers),
                "heights": (sorted(FIRST_PAIRS), len(self.pairs)), "style": (STYLES, self.style),
                "behind": ((False, True), self.behind), "marks": ((False, True), self.marks),
                "wave": ((False, True), self.wave)}.get(row)


# ---- The texts --------------------------------------------------------------------------------------

FLOOR_UNDER = {1: 32264, 2: 32214, 3: 32215, 4: 32265, FOUR_CORNERS: 32267, 5: 32216, 6: 32266, 7: 32217, 9: 32218}
BEHIND_WORD = {False: 32449, True: 32450}  # Sur les côtés, En retrait
BEHIND_UNDER = {False: 32451, True: 32452}
SUBS_UNDER = {0: 32219, 1: 32220, 2: 32221, 3: 32222, 4: 32223}
SPOT_WORD = {"front": 32227, "middle": 32228, "rear": 32229}
KIND_WORD = {"top": 32230, "height": 32231, "inline": 32257, "inner": 32407}  # Top, Height, Height alignée, centrée
PAIR_UNDER = {("front", "top"): 32232, ("middle", "top"): 32233, ("rear", "top"): 32234,
              ("front", "height"): 32235, ("middle", "height"): 32236, ("rear", "height"): 32237,
              ("front", "inline"): 32262, ("rear", "inline"): 32263, ("front", "inner"): 32408, ("rear", "inner"): 32409}
STYLE_WORD = {"auto": 32015, "glass": 32013, "solid": 32014}
STYLE_UNDER = {"auto": 32238, "glass": 32239, "solid": 32240}
MARKS_WORD = {True: 32241, False: 32049}
WAVE_WORD = {True: 32396, False: 32397}  # Affichée, Masquée
WAVE_UNDER = {True: 32423, False: 32424}
SEAT_WORD = {"armchair": 32243, "sofa": 32244, "radar": 32245, "none": 32246}
SEAT_UNDER = {"armchair": 32247, "sofa": 32248, "radar": 32249, "none": 32250}
ROW_WORD = {"floor": 32206, "behind": 32448, "subwoofers": 32207, "heights": 32208, "style": 32012, "marks": 32212, "wave": 32422,
            "seat": 32213}


def _fill(text, number):
    """text % number, or the text as it is: Kodi has no new text before a restart (an empty one)."""
    try:
        return text % number
    except (TypeError, ValueError):
        return text


class _Words:
    def __init__(self, words):
        self.say = words

    def title(self, row):
        return _fill(self.say(32209), int(row[4:])) if row.startswith("pair") else self.say(ROW_WORD[row])

    def pair(self, spot, kind):
        """"Avant · Top": where a pair up high is, and what it is."""
        return "%s · %s" % (self.say(SPOT_WORD[spot]), self.say(KIND_WORD[kind]))

    def value(self, choice, row):
        if row == "floor":
            return str(len(FLOORS[choice.floor]))
        if row == "behind":
            return self.say(BEHIND_WORD[choice.behind])
        if row == "subwoofers":
            return str(choice.subwoofers)
        if row == "heights":
            return str(2 * len(choice.pairs))
        if row.startswith("pair"):
            if int(row[4:]) > len(choice.pairs):
                return ""  # a pair there is not: its row is hidden
            return self.pair(*choice.pairs[int(row[4:]) - 1])
        if row == "style":
            return self.say(STYLE_WORD[choice.style])
        if row == "marks":
            return self.say(MARKS_WORD[choice.marks])
        if row == "wave":
            return self.say(WAVE_WORD[choice.wave])
        return self.say(SEAT_WORD[choice.seat])

    def values(self, row):
        """The words of each value of a row of a few (Choice.options), None for the others."""
        choice = Choice()
        if choice.options(row) is None:
            return None
        said = []
        for _ in choice.options(row)[0]:
            said.append(self.value(choice, row))
            choice.step(row, 1)
        return said

    def under(self, choice, row):
        if row == "floor":
            return self.say(FLOOR_UNDER[choice.floor])
        if row == "behind":
            return self.say(BEHIND_UNDER[choice.behind])
        if row == "subwoofers":
            return self.say(SUBS_UNDER[choice.subwoofers])
        if row == "heights":
            pairs = len(choice.pairs)
            return self.say(32224) if not pairs else self.say(32225) if pairs == 1 else _fill(self.say(32226), pairs)
        if row.startswith("pair"):
            if int(row[4:]) > len(choice.pairs):
                return ""
            return self.say(PAIR_UNDER[choice.pairs[int(row[4:]) - 1]])
        if row == "style":
            return self.say(STYLE_UNDER[choice.style])
        if row == "marks":
            return self.say(32242)
        if row == "wave":
            return self.say(WAVE_UNDER[choice.wave])
        return self.say(SEAT_UNDER[choice.seat])

    def number(self, choice):
        return "[B]%s[/B]" % choice.layout().text

    def summary(self, choice):
        """"7 en base · 1 caisson · 4 en haut": caisson for 0 and 1, as French has it."""
        layout = choice.layout()
        subs = len(layout.subs)
        return "%s · %s · %s" % (_fill(self.say(32202), len(FLOORS[choice.floor])),
                                          _fill(self.say(32204 if subs > 1 else 32436 if subs == 0 else 32203), subs),  # « 0 caisson », "0 subwoofers"
                                          _fill(self.say(32205), layout.high))


# About how wide a text is in Inter, the font of many skins, in hundredths of its size: for the few things
# placed after a text of any language (the legend, the line after APPARENCE). An unknown letter is an "n".
_WIDTHS = dict(zip(
    " !\"#$%&'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`abcdefghijklmnopqrstuvwxyz{|}~",
    (28, 29, 47, 63, 64, 98, 64, 30, 36, 36, 50, 66, 29, 46, 29, 36, 63, 63, 63, 63, 63, 63, 63, 63, 63, 63,
     29, 30, 66, 66, 66, 51, 97, 69, 65, 73, 72, 60, 59, 75, 74, 27, 57, 67, 56, 90, 75, 76, 64, 76, 64, 64,
     65, 74, 69, 98, 68, 68, 63, 36, 36, 36, 47, 46, 32, 56, 61, 57, 61, 58, 37, 61, 59, 24, 24, 55, 24, 88,
     59, 60, 61, 61, 38, 53, 33, 59, 56, 82, 55, 56, 55, 43, 33, 43, 66)))
_WIDTHS.update({"·": 29, "‹": 38, "›": 38, "’": 26, " ": 28, "«": 58, "»": 58})


def wide(text, size):
    """About how many 1080p pixels a text of that font size takes ([B] and [/B] left out)."""
    text = text.replace("[B]", "").replace("[/B]", "")
    return sum(_WIDTHS.get(unicodedata.normalize("NFD", letter)[:1], 59) for letter in text) * size / 100.0


# ---- Where things are -------------------------------------------------------------------------------

SKIN = 1.5  # pixels of a 1080p skin (the mock-ups') for each of the window's 1280 x 720
PROPERTY = "spatialvision.speakers"
CONDITION = "String.Contains(Window(Home).Property(%s),_%%s_)" % PROPERTY
HOME = 10000

WHITE, BACK = (255, 255, 255), (17, 19, 22)
TEXT, DIM, SOFT = (236, 239, 244), (150, 158, 172), (196, 202, 212)
PANEL_FILL, ROW_LINE, GROUP_LINE = (27, 30, 37), (44, 48, 57), (52, 57, 68)
BUTTON_FILL, BUTTON_EDGE = (38, 42, 51), (70, 76, 90)
# « Couleur d'accentuation » (the setting accent): the colour of what is chosen, and of a second line on it.
ACCENT, ON_DIM = ACCENTS[0]
KIND = {"floor": (214, 222, 235), "height": (178, 140, 255), "top": (255, 205, 90), "sub": (60, 63, 70)}
GREY = (214, 222, 235)  # the lines and shadows below a speaker up high, as on the TV
SEEN = {"floor": 0.75, "height": 0.85, "top": 0.85}  # how opaque a glass cube is; chosen, or solid, it is 1
BASS_SEEN = 0.6  # how lit a subwoofer's driver is, and its rings on the floor (« Onde des caissons »)
CEILING = 0.035  # how much of a white the ceiling is filled with

# Kodi's fonts: font13 is in every skin, and the one Kodi takes for a font a skin does not have. Their
# size in a skin with Inter and in one with Noto Sans, in 1080p pixels: font10 21 / 23, font12 24 / 25,
# font13 28 / 30, font14 32 / 33, font45 43 / 45, font60 56 / 60.
FONTS = {"title": ("font45", 43), "number": ("font60", 56), "row": ("font14", 32), "under": ("font10", 21),
         "small": ("font12", 24), "button": ("font13", 28)}
LEFT, RIGHT, CENTRE = 0x4, 0x5, 0x6  # XBFONT_CENTER_Y, with XBFONT_RIGHT or XBFONT_CENTER_X
# A label is centred on its box's middle: with Inter, the base line of its letters is that much of the
# font's size below it (measured on the TV, see the mock-ups' compose.py).
BASE_LINE = 0.41

ROOM_AREA = (40, 140, 1110, 830)  # x, y, w, h: the room and every place a speaker may have, as big as fits
PANEL = (1180, 40, 700, 1000)  # the column
ROW_H, GROUP_H, TOP_PAD = 88, 42, 20  # a row of the other windows (colourwindow.py); this one has up to ten:
LAYOUT_ROW_H, ROW_GAP, ROW_LIFT = 84, 6, 4.5  # lower ones, so far apart, what they have inside that much higher
TEXT_X = PANEL[0] + 34  # where the rows' words start
EDGE = PANEL[0] + PANEL[2] - 34  # where "›" ends
KEEP = EDGE - 34  # where a value without a square ends
BUTTONS = (950, 66, 318, 16)  # y, height, width of each, and between them
LEGEND = (70, 1000)  # where the legend starts, and its middle


def _baseline(base, font):
    """The middle of a label whose letters stand on that line."""
    return base - BASE_LINE * FONTS[font][1]


ROW_MIDDLE = 39.5 - BASE_LINE * 32  # in a row: the words of the first line, the value, the arrows
UNDER_MIDDLE = 71.3 - BASE_LINE * 21  # the second line
CHIP_MIDDLE = 27.5  # the colour square: on the value's capitals
# A row of a few values (PAGES at most) has a small square for each, the value shown filled, on its first line
# before its value, where the widest of them would start: how big, between them (5 of the window's pixels, all
# alike), before that value and after the row's name, how near those of two rows must be to be put on one column;
# their middle, between the capitals' and the small letters' (as "‹" and "›"). Their look on the row chosen ("f")
# or another ("u"), for the value shown ("c") or another ("o").
PAGE, PAGE_GAP, PAGE_AIR, NAME_AIR, PAGE_SNAP, PAGES = 12, 7.5, 18, 16, 60, 9
PAGE_MIDDLE = 28.5
PAGE_LOOKS = (("fc", WHITE, 1.0), ("fo", WHITE, 0.35), ("uc", TEXT, 0.9), ("uo", DIM, 0.45))
PAGED = {}  # the rows that have them, line name -> how many, as the last window made has them (its words): tokens()


def pages_end(name, values, end=None):
    """Where the squares of a row end: at `end`, or before the widest of its values (right-aligned, "‹" before
    them); None for a row of one value or too many, or with no room for them after its name, at Noto Sans's size (a
    little bigger)."""
    if not values or not 1 < len(values) <= PAGES:
        return None
    if end is None:
        end = KEEP - max(wide("[B]‹[/B]  " + value, 33) for value in values) - PAGE_AIR
    start = end - len(values) * PAGE - (len(values) - 1) * PAGE_GAP
    return end if TEXT_X + wide(name, 33) + NAME_AIR <= start else None


def page_ends(rows):
    """{row: where its squares end} for the rows of a window, {row: (its name, the words of its values)}: each
    before its widest value, those within PAGE_SNAP of one another on one column, the leftmost of them, where
    their names leave room."""
    ends = {row: pages_end(*rows[row]) for row in rows}
    ends = {row: end for row, end in ends.items() if end is not None}
    column = None
    for row in sorted(ends, key=lambda row: (ends[row], row)):
        if column is None or ends[row] > column + PAGE_SNAP or pages_end(*rows[row], column) is None:
            column = ends[row]
        ends[row] = column
    return ends


def page_tokens(token, options, chosen):
    """The tokens of a row's squares (token % (its number, its look)): `options` (its values, the one shown) as
    Choice.options() has them, `chosen` whether the row is."""
    values, now = list(options[0]), options[1]
    return {token % (n, ("f" if chosen else "u") + ("c" if value == now else "o")) for n, value in enumerate(values)}


UPPER = ("floor", "behind", "subwoofers", "heights", "pair1", "pair2", "pair3")  # the rows above APPARENCE
FEWEST = 3  # of them there always are: not « Surrounds » with no speaker at the sides, nor a pair there is not
GROUPS = range(FEWEST, len(UPPER) + 1)  # so many there may be


def _positions():
    """The y of every place a row may be at: those above APPARENCE, then those after it."""
    first = PANEL[1] + TOP_PAD
    after = first + FEWEST * LAYOUT_ROW_H + GROUP_H
    return ([first + n * LAYOUT_ROW_H for n in range(len(UPPER))]
            + [after + n * LAYOUT_ROW_H for n in range(len(UPPER) - FEWEST + len(APPEARANCE))])


POSITIONS = _positions()


def after_group(rows):
    """Where in POSITIONS the first row after APPARENCE is, with so many rows above it."""
    return len(UPPER) - FEWEST + rows


class Line:
    """A row of the column where it is: the `at`th of them. Each has as many places as there may be rows above it."""

    def __init__(self, row, at):
        self.row = row
        self.name = "%s%d" % (row, at)  # in its tokens, with letters and figures only
        self.position = at if row in UPPER else after_group(0) + at
        self.ruled = row not in ("floor", APPEARANCE[0])  # whether a line is drawn above it
        self.y = POSITIONS[self.position]


def _lines():
    """Every row at each place it may have: {(row, at): Line}."""
    found = [("floor", 0), ("behind", 1)]
    found += [(row, at + n) for at, row in enumerate(UPPER[2:], 1) for n in (0, 1)]  # « Surrounds » above it or not
    found += [(row, above + n) for above in GROUPS for n, row in enumerate(APPEARANCE)]
    return {each: Line(*each) for each in found}


LINES = _lines()


def room_box():
    """Where the room is drawn: its panel's corner in 1080p pixels, and 1080p pixels for each of the panel's.

    As big as fits in ROOM_AREA with every place a speaker or a subwoofer may have, and studio.png's lines,
    in the classic room in both frames (scene.FRAMES), "tall" or not (scene.room_tall()): the others are drawn
    to fit in the same panel, and a window that shows both frames has the same box for each."""
    if _BOX:
        return _BOX[0]
    drawn, framed, was_tall, view = scene.ROOM, scene.FRAME, scene.TALL, scene.VIEW
    half = CUBES["glass"][0]
    x0 = y0 = float("inf")
    x1 = y1 = -float("inf")
    for frame, tall in [(frame, tall) for frame in scene.FRAMES for tall in (False, True)]:
        scene.use_room(scene.ROOMS[0], frame, tall, "default")
        for place in map(scene.stood, PLACES.values()):
            across, up, near = project(*lifted(*place, half))
            r = near * CUBE_PICTURE / 2 * 0.75  # the cube, without its picture's empty edge
            x0, y0, x1, y1 = min(x0, across - r), min(y0, up - r), max(x1, across + r), max(y1, up + r)
        wide, deep, high = scene.room_box()
        line = 1.2  # panel pixels studio.png's outer lines reach beyond its corners: half their width, smoothed
        for corner in ((x, y, z) for x in (-wide, wide) for y in (-deep, deep) for z in (0.0, high)):
            across, up, _ = project(*corner)
            x0, y0, x1, y1 = min(x0, across - line), min(y0, up - line), max(x1, across + line), max(y1, up + line)
    scene.use_room(drawn, framed, was_tall, view)
    ax, ay, aw, ah = ROOM_AREA
    k = min(aw / (x1 - x0), ah / (y1 - y0))
    _BOX.append((ax + aw / 2 - (x0 + x1) / 2 * k, ay + ah / 2 - (y0 + y1) / 2 * k, k))
    return _BOX[0]


_BOX = []  # room_box(), once worked out


def _corner_y(place, half):
    """How far below a cube's middle its lowest front edge is, in its picture's pixels (scene.cube_corner)."""
    x, y, z = lifted(*place, half)
    _, middle, near = project(x, y, z)
    _, corner, _ = project(x, y - half / _DEPTH, z - half / scene._HEIGHT)  # of the room drawn
    return (corner - middle) / near


def _px(value):
    return int(round(value / SKIN))


def _argb(rgb, alpha=1.0):
    return "0x%02X%02X%02X%02X" % ((int(round(255 * alpha)),) + tuple(rgb))


class Spec:
    """One control: what it shows and where, in the window's pixels, and the token it is seen with."""

    def __init__(self, kind, box, token, **what):
        self.kind, self.box, self.token = kind, box, token
        self.file = what.get("file")
        self.colour = what.get("colour")
        self.font, self.align, self.say = what.get("font"), what.get("align"), what.get("say")
        self.control, self.said = None, None


class _Plan:
    """All the controls of the window, in the order Kodi draws them."""

    def __init__(self, words):
        self.words = words
        self.say = _Words(words)
        self.specs = []
        # A pair's value starts after its square, so that the widest of them ends where the other values do
        # (at Noto Sans's size, a little bigger), but not before the row's own words.
        widest = max(wide(self.say.pair(*value), 33) for value in PAIR_VALUES)
        self.value_x = max(KEEP - widest, TEXT_X + wide(self.say.title("pair3"), 33) + 90)

    def image(self, file, box, colour=WHITE, alpha=1.0, token=None):
        x, y, w, h = box
        x0, y0, x1, y1 = _px(x), _px(y), _px(x + w), _px(y + h)
        self.picture(file, (x0, y0, max(1, x1 - x0), max(1, y1 - y0)), colour, alpha, token)

    def picture(self, file, box, colour=WHITE, alpha=1.0, token=None):
        self.specs.append(Spec("image", box, token, file=file, colour=_argb(colour, alpha)))

    def thin(self, x0, x1, middle, colour, token=None):
        """A line one pixel of the window high."""
        self.picture("white.png", (_px(x0), int(middle / SKIN), _px(x1) - _px(x0), 1), colour, 1.0, token)

    def rounded(self, box, radius, colour, alpha, token=None, inset=0):
        """A box with rounded corners, of four corners and three rectangles that do not overlap."""
        x, y, w, h = box
        x0, y0, x1, y1 = _px(x) + inset, _px(y) + inset, _px(x + w) - inset, _px(y + h) - inset
        r = min(_px(radius) - inset, (x1 - x0) // 2, (y1 - y0) // 2)
        pieces = [("corner_tl.png", x0, y0, r, r), ("corner_tr.png", x1 - r, y0, r, r),
                  ("corner_bl.png", x0, y1 - r, r, r), ("corner_br.png", x1 - r, y1 - r, r, r),
                  ("white.png", x0, y0 + r, r, y1 - y0 - 2 * r), ("white.png", x0 + r, y0, x1 - x0 - 2 * r, y1 - y0),
                  ("white.png", x1 - r, y0 + r, r, y1 - y0 - 2 * r)]
        for file, px, py, pw, ph in pieces:
            if pw > 0 and ph > 0:
                self.picture(file, (px, py, pw, ph), colour, alpha, token)

    def pages(self, end, y, count, token):
        """A row's squares, one for each of its `count` values, the last ending at `end`, on the first line of the
        row at y; each in its four looks (PAGE_LOOKS), seen with token % (its number, its look)."""
        for n in range(count):
            x = end - (count - n) * PAGE - (count - 1 - n) * PAGE_GAP
            for look, colour, alpha in PAGE_LOOKS:
                self.image("lw_chip.png", (x, y + PAGE_MIDDLE - PAGE / 2, PAGE, PAGE), colour, alpha, token % (n, look))

    def label(self, x, middle, width, font, colour, align, say, token=None):
        """Words whose middle is at that height: x is their start, their end (RIGHT) or their middle (CENTRE)."""
        size, wanted = FONTS[font][1], middle / SKIN
        # Twice the font's height, give or take a pixel: the one whose middle is nearest where it is wanted.
        boxes = [(int(round(wanted - h / 2.0)), h) for h in (2 * int(round(size / SKIN)), 2 * int(round(size / SKIN)) + 1)]
        y, h = min(boxes, key=lambda box: abs(box[0] + box[1] / 2.0 - wanted))
        left = x if align == LEFT else x - width if align == RIGHT else x - width / 2
        x0, x1 = _px(left), _px(left + width)
        self.specs.append(Spec("label", (x0, y, x1 - x0, h), token,
                               font=FONTS[font][0], colour=_argb(colour), align=align, say=say))

    # ---- the parts of the window

    def build(self):
        PAGED.clear()  # the rows given their squares (row())
        self.image("white.png", (0, 0, 1920, 1080), BACK, 0.96)  # over what was there
        start = len(self.specs)
        self.room()
        if scene.pick_frame(scene.FRAME) == "wide":  # the room "tall" or not, as the pairs chosen have it
            self.specs = in_heights(self.specs, start, len(self.specs), self.other_room())
        self.top()
        self.legend()
        self.column()
        return self.specs

    def other_room(self):
        """The controls of room(), were the room drawn "tall" if it is not, and the other way round: as many, in the
        same order (in_heights())."""
        specs, self.specs = self.specs, []
        scene.use_room(scene.ROOM, scene.FRAME, not scene.TALL)
        try:
            self.room()
        finally:
            scene.use_room(scene.ROOM, scene.FRAME, not scene.TALL)
            found, self.specs = self.specs, specs
        return found

    def room(self):
        """The room as the TV shows it, every speaker it may have in each look, and the seats."""
        places = {name: scene.stood(place) for name, place in PLACES.items()}  # as the room drawn has them
        left, top, k = room_box()
        studio = (left, top, PANEL_W * k, PANEL_H * k)
        self.image("studio.png", studio)
        self.image("screen.png", studio, token="scr")  # as opaque as the settings have it: Window sets it
        self.image("lw_ceiling.png", studio, WHITE, CEILING)
        speakers = [name for name in PLACES if not name.startswith("S")]
        high = [name for name in speakers if PLACES[name][2] > EAR]
        # with a line to the floor: those up high (« Repères »), and in the high room those at ear height,
        # up in the air there, on their stands (« Pieds des enceintes »), dark or light as chosen: tokens()
        stands = getattr(self, "stands", scene.STANDS[0])
        lined = [name for name in speakers if PLACES[name][2] > EAR or scene.FLOATING and stands != "none"]
        bases = scene.bases_of([places[name] for name in speakers], stands)
        hides = min(SEAT_HIDES.values()) if SEAT_HIDES else 2.0
        looks = [(look, look[0]) + CUBES[look][:2] for look in ("glass", "solid")]

        def marks(names, prefix):
            """What is on the floor below each one (its light there, or its stand's base), then its line to the floor; a
            token for each look."""
            shadows, stems = [], []
            # those up high first: a stand and its base are over the line and the light of one right above
            for name in sorted(names, key=lambda name: PLACES[name][2] <= EAR):
                place = places[name]
                for look, letter, half, ball in looks:
                    _, up, near = project(*lifted(*place, half))
                    kind = stands if place[2] <= EAR else None
                    across, floor = scene.stand_foot(*place[:2], kind) if kind else scene.foot(*place[:2], bases)
                    line = floor - up - near * _corner_y(place, half)
                    if line <= 1.0:
                        continue
                    fx, fy, zoom = left + across * k, top + floor * k, near * ball / BALL
                    token = prefix + letter + name.lower()
                    dark = kind == "dark"  # a dark stand: a thin bar
                    wide = STAND_WIDTH * 28 * zoom * k if dark else 2 * k
                    if kind:
                        x, y, *size = scene.base_box(*place[:2])
                        shadows.append(("base_%s.png" % name, (left + x * k, top + y * k, size[0] * k, size[1] * k),
                                        scene.BASE_RIM[kind], 1.0, token))
                    else:
                        x, y, _ = project(place[0], place[1], 0.0)
                        shadows.append(("shadow_%s.png" % name, (left + (x - 14 * zoom) * k, top + (y - 7 * zoom) * k,
                                                                 28 * zoom * k, 14 * zoom * k), GREY, SHADOW_LIGHT, token))
                    stems.append(("stand.png" if dark else "white.png", (fx - wide / 2, fy - line * k, wide, line * k),
                                  *((WHITE, 1.0) if dark else (GREY, STEM_LIGHT)), token))
            for each in shadows + stems:
                self.image(*each)

        def middle(place, half, grounded=False):
            across, up, near = project(*lifted(*place, half, grounded))
            return left + across * k, top + up * k, near

        def centred(file, cx, cy, size, colour=WHITE, alpha=1.0, token=None):
            self.image(file, (cx - size / 2, cy - size / 2, size, size), colour, alpha, token)

        def subwoofers(names):
            """Of glass with glass cubes, solid with solid ones; drawn for the glass cubes' size, as overlay.py's;
            on the floor in every room. Their drivers lit, as while the bass is heard: with their rings on the
            floor (token "v") or without (token "x"), as « Onde des caissons » has it."""
            for name in names:
                for look, letter, half, _ in looks:
                    cx, cy, near = middle(PLACES[name], half, True)
                    size = near * half / CUBES["glass"][0] * k
                    centred(("subglass_%s.png" if look == "glass" else "sub_%s.png") % name, cx, cy,
                            CUBE_PICTURE * size, token="w" + letter + name.lower())
                    for file, prefix in (("bass_%s.png", "v"), ("bass_nowave_%s.png", "x")):
                        centred(file % name, cx, cy, DRIVER_PICTURE * size, GREY, BASS_SEEN, prefix + letter + name.lower())

        # The lines to the floor go over the subwoofers, as in the room on the TV and on the web page. Those
        # at the front are behind the seat, those at the back before it; a seat as wide as a sofa hides
        # what is below a speaker in front of the listener: drawn before it.
        subs = [name for name in PLACES if name.startswith("S")]
        subwoofers([name for name in subs if PLACES[name][1] > 0])
        marks([name for name in lined if PLACES[name][1] > hides], "u")
        for kind in SEAT_KINDS:
            if SEATS.get(kind):
                x, y, w, h = SEATS[kind]
                self.image("seat_%s.png" % kind, (left + x * k, top + y * k, w * k, h * k), token=kind)
        subwoofers([name for name in subs if PLACES[name][1] <= 0])
        marks(lined, "m")
        glass, solid = CUBES["glass"][0], CUBES["solid"][0]
        kinds = dict(zip(speakers, Layout(speakers).kinds))
        # Behind the objects (there are none here) what a glass cube shows of its back; the one chosen glows.
        for name in speakers:
            colour, seen, n = KIND[kinds[name]], SEEN[kinds[name]], name.lower()
            cx, cy, near = middle(places[name], glass)
            size = near * CUBE_PICTURE * k
            if name in high:
                centred("lw_halo.png", cx, cy, size * 1.6, ACCENT, 0.9, "k" + n)
            centred("behind_%s.png" % name, cx, cy, size, colour, seen, "g" + n)
            if name in high:
                centred("behind_%s.png" % name, cx, cy, size, colour, 1.0, "k" + n)
                sx, sy, far = middle(places[name], solid)
                centred("lw_halo.png", sx, sy, far * CUBE_PICTURE * k * 1.6, ACCENT, 0.9, "h" + n)
        for name in speakers:
            colour, seen, n = KIND[kinds[name]], SEEN[kinds[name]], name.lower()
            cx, cy, near = middle(places[name], glass)
            size = near * CUBE_PICTURE * k
            centred("glass_%s.png" % name, cx, cy, size, colour, seen, "g" + n)
            if name in high:
                centred("glass_%s.png" % name, cx, cy, size, colour, 1.0, "k" + n)
            sx, sy, far = middle(places[name], solid)
            centred("solid_%s.png" % name, sx, sy, far * CUBE_PICTURE * k, colour, 1.0, "s" + n)

    def top(self):
        """The title on the left; over the room on the right, the layout as it is written."""
        words, right = self.say, ROOM_AREA[0] + ROOM_AREA[2]
        self.label(60, _baseline(90, "title"), 760, "title", TEXT, LEFT, "[B]%s[/B]" % self.words(32200))
        self.label(right, _baseline(90, "number"), 260, "number", TEXT, RIGHT, words.number)
        # "Votre installation" ends where the widest of them starts, "9.4.6" (all as wide in Inter).
        self.label(right - 138 - 22, _baseline(90, "small"), 340, "small", DIM, RIGHT, self.words(32201))
        self.label(right, _baseline(127.3, "small"), 720, "small", SOFT, RIGHT, words.summary)

    def legend(self):
        x, middle = LEGEND
        items = [(self.words(word), kind) for word, kind in
                 ((32251, "floor"), (32252, "height"), (32253, "top"), (32254, "sub"))]
        # 46 between them, less if the words are long: the last ends within the room's width. Estimated a
        # little wide, as Noto Sans's font12 is a little bigger than Inter's.
        gap = min(46, (ROOM_AREA[0] + ROOM_AREA[2] - x - sum(34 + wide(text, 26) for text, _ in items)) / 3)
        for text, kind in items:
            self.image("lw_chip.png", (x, middle - 11, 22, 22), KIND[kind])
            self.label(x + 34, _baseline(1008.7, "small"), 300, "small", SOFT, LEFT, text)
            x += 34 + wide(text, 25) + gap

    def column(self):
        words = self.say
        px, py, pw, ph = PANEL
        self.rounded(PANEL, 22, PANEL_FILL, 0.97)
        for position, y in enumerate(POSITIONS):  # the blue of the row chosen, wherever it is
            self.rounded((px + 14, y, pw - 28, LAYOUT_ROW_H - ROW_GAP), 14, ACCENT, 0.95, "hl%d" % position)
        ruled = sorted({line.position for line in LINES.values() if line.ruled})
        for position in ruled:
            self.thin(px + 30, px + pw - 30, POSITIONS[position] - 3, ROW_LINE, "sp%d" % position)
        title = "[B]%s[/B]" % self.words(32210)
        for above in GROUPS:
            y = POSITIONS[after_group(above)] - GROUP_H
            self.label(TEXT_X, _baseline(y + 31.6, "under"), 300, "under", DIM, LEFT, title, "app%d" % above)
            start = TEXT_X + wide(title, 23) + 14
            self.thin(start, px + pw - 30, y + 24, GROUP_LINE, "app%d" % above)
        self.ends = page_ends({row: (words.title(row), words.values(row)) for row in UPPER + APPEARANCE
                               if not row.startswith("pair")})
        for line in LINES.values():
            self.row(line, words)
        y, high, width, gap = BUTTONS
        for n, (word, token) in enumerate(((32255, "bcancel"), (32256, "bsave"))):
            x = px + 24 + n * (width + gap)
            self.rounded((x, y, width, high), high / 2, BUTTON_EDGE, 1.0)
            self.rounded((x, y, width, high), high / 2, BUTTON_FILL, 1.0, inset=1)
            self.rounded((x, y, width, high), high / 2, ACCENT, 0.95, token)
            self.label(x + width / 2, _baseline(y + 42.45, "button"), width - 20, "button", TEXT, CENTRE,
                       self.words(word))

    def row(self, line, words):
        y, row, name = line.y - ROW_LIFT, line.row, line.name
        on, off = "on" + name, "off" + name
        middle = y + ROW_MIDDLE
        self.label(TEXT_X, middle, 420, "row", TEXT, LEFT, words.title(row), "at" + name)
        for colour, token in ((DIM, off), (ON_DIM, on)):
            self.label(TEXT_X, y + UNDER_MIDDLE, PANEL[0] + PANEL[2] - 14 - TEXT_X, "under", colour, LEFT,
                       lambda choice, row=row: words.under(choice, row), token)
        if row.startswith("pair"):
            x = self.value_x
            for kind in ("top", "height"):
                self.image("lw_chip.png", (x - 34, y + CHIP_MIDDLE - 11, 22, 22), KIND[kind], 1.0,
                           "c%s%s" % (kind[0], name))
            for colour, token in ((SOFT, off), (WHITE, on)):
                self.label(x, middle, EDGE - 14 - x, "row", colour, LEFT,
                           lambda choice, row=row: words.value(choice, row), token)
            self.label(x - 48, middle, 40, "row", WHITE, RIGHT, "[B]‹[/B]", on)
        else:
            self.label(KEEP, middle, 320, "row", SOFT, RIGHT, lambda choice, row=row: words.value(choice, row), off)
            self.label(KEEP, middle, 320, "row", WHITE, RIGHT,
                       lambda choice, row=row: "[B]‹[/B]  " + words.value(choice, row), on)
            if row in self.ends:
                PAGED[name] = len(words.values(row))
                self.pages(self.ends[row], y, PAGED[name], "pg%s%%d%%s" % name)
        self.label(EDGE, middle, 40, "row", WHITE, RIGHT, "[B]›[/B]", on)


def tokens(choice, focus):
    """The tokens of all that is seen: `focus` is ("row", index in choice.rows()) or ("button", 0 or 1)."""
    found = set()
    layout, look = choice.layout(), choice.look()
    rows = choice.rows()
    row = rows[focus[1]] if focus[0] == "row" else None
    glowing = PAIRS[choice.pairs[int(row[4:]) - 1]] if row and row.startswith("pair") else ()
    under = SEAT_HIDES.get(choice.seat)
    for name in layout.names:
        n, place = name.lower(), PLACES[name]
        if look == "glass":
            found.add(("k" if name in glowing else "g") + n)
        else:
            found.add("s" + n)
            if name in glowing:
                found.add("h" + n)
        if choice.marks and place[2] > EAR or choice.stands != "none" and place[2] <= EAR and scene.FLOATING:
            found.add(("u" if under is not None and place[1] > under else "m") + look[0] + n)
    for number in layout.subs:
        n = look[0] + layout.things[number].lower()
        found |= {"w" + n, ("v" if choice.wave else "x") + n}
    if choice.seat != "none":
        found.add(choice.seat)
    if choice.screen > 0.0:
        found.add("scr")
    found.add("app%d" % sum(each in UPPER for each in rows))
    for at, each in enumerate(rows):
        line = LINES[each, at]
        found.add("at" + line.name)
        if each.startswith("pair"):
            found.add("c%s%s" % (DRAWN[choice.pairs[int(each[4:]) - 1]][0], line.name))
        if each == row:
            found |= {"on" + line.name, "hl%d" % line.position}
        else:
            found.add("off" + line.name)
            if line.ruled:
                found.add("sp%d" % line.position)
        if line.name in PAGED:  # its squares, the value shown filled
            found |= page_tokens("pg%s%%d%%s" % line.name, choice.options(each), each == row)
    if focus[0] == "button":
        found.add(("bcancel", "bsave")[focus[1]])
    if scene.pick_frame(scene.FRAME) == "wide":  # the room drawn "tall" or not (in_heights())
        found.add(TALL_TOKENS[scene.room_tall(choice.pairs)])
    return found


# ---- Kodi's part ------------------------------------------------------------------------------------

ACTION_LEFT, ACTION_RIGHT, ACTION_UP, ACTION_DOWN, ACTION_SELECT = 1, 2, 3, 4, 7
BACK_ACTIONS = (9, 10, 92)  # parent directory, previous menu, back: Annuler


def drawn_room(addon):
    """The room drawn, as the settings keep it (scene.ROOMS, « Hauteur »): the first for a value past them."""
    number = addon.getSettingInt("room")
    return scene.ROOMS[number] if 0 <= number < len(scene.ROOMS) else scene.ROOMS[0]


def drawn_frame(addon):
    """The frame of the room drawn, as the settings keep it (scene.FRAMES, « Position »): the first for a value
    past them."""
    number = addon.getSettingInt("room_frame")
    return scene.FRAMES[number] if 0 <= number < len(scene.FRAMES) else scene.FRAMES[0]


# In "wide", the room is "tall" with « Height alignée » (scene.room_tall()), the same room seen a little smaller:
# the window draws it as the pairs chosen at first have it, and the other at once when they change, with one
# call (the token of the other, and the pictures' zoom, Kodi's: in_heights()).
TALL_TOKENS = {False: "rp", True: "rt"}  # the room drawn as it is now: not "tall", "tall"
OWN_LINES = ("studio.png", "lw_ceiling.png")  # each room's own: shown as it is, not zoomed


def in_heights(specs, start, end, others):
    """The window's controls (`specs`, those of the room drawn now from `start` to `end`, "tall" or not as
    scene.TALL says) so that the room may be drawn as the other too: each of its pictures zoomed as that one
    has it while its token is seen (spec.zoom: Kodi's animation), the room's own lines of each shown with its
    token (spec.tall: which room's file it shows). The speakers on a wall up high are at the top in each (scene.stood()),
    which is not as high: each of their pictures goes where it is among the other's controls (`others`), zoomed about
    its middle, then slid (spec.slide). Returns the controls, those lines of the other added."""
    room, frame, tall = scene.ROOM, scene.FRAME, scene.TALL
    focal, centre = scene._FOCAL, (scene._CENTRE_X, scene._CENTRE_Y)
    scene.use_room(room, frame, not tall)
    other_focal, other_centre = scene._FOCAL, (scene._CENTRE_X, scene._CENTRE_Y)
    scene.use_room(room, frame, tall)
    k = other_focal / focal  # the other is this one zoomed by k about one point (the same camera)
    left, top, scale = room_box()
    fixed = [(corner + scale * (o - k * c) / (1.0 - k)) / SKIN for corner, o, c in zip((left, top), other_centre, centre)]
    mine, other = TALL_TOKENS[tall], TALL_TOKENS[not tall]
    zoom = ("conditional", "effect=zoom start=100 end=%.4f center=%.2f,%.2f time=0 reversible=false condition=%s"
            % (100.0 * k, fixed[0], fixed[1], CONDITION % other))
    on_wall = tuple(name.lower() for name, place in PLACES.items() if place[2] == scene.WALL_TOP)  # as tokens end
    out = specs[:start]
    for spec, there in zip(specs[start:end], others):
        out.append(spec)
        if spec.kind != "image":
            continue
        if spec.file in OWN_LINES and spec.token is None:
            spec.token = mine
            twin = Spec("image", spec.box, other, file=spec.file, colour=spec.colour)
            twin.tall = not tall
            out.append(twin)
        elif spec.token and spec.token.endswith(on_wall) and not spec.file.startswith("shadow_"):  # its shadow stays on the floor
            (x, y, w, h), (ox, oy, ow, oh) = spec.box, there.box
            spec.zoom = ("conditional", "effect=zoom start=100 end=%.4f,%.4f center=%.2f,%.2f time=0 reversible=false condition=%s"
                         % (100.0 * k, 100.0 * (k if w == h else oh / h), x + w / 2.0, y + h / 2.0, CONDITION % other))
            spec.slide = ("conditional", "effect=slide start=0,0 end=%.2f,%.2f time=0 reversible=false condition=%s"
                          % (ox + ow / 2.0 - x - w / 2.0, oy + oh / 2.0 - y - h / 2.0, CONDITION % other))
        else:
            spec.zoom = zoom
    return out + specs[end:]


def use_accent(addon):
    """The colour of « Couleur d'accentuation » for the windows made from now on (this one's, colourwindow's)."""
    global ACCENT, ON_DIM
    try:
        k = addon.getSettingInt("accent")
    except Exception:  # noqa: BLE001 - not in these settings: the first
        k = 0
    ACCENT, ON_DIM = ACCENTS[k if 0 <= k < len(ACCENTS) else 0]

def window(addon, media=None, choice=None):
    """The window, made and set to the settings (or to `choice`), not shown yet: run() shows it."""
    import skinfile
    import xbmcgui

    use_accent(addon)

    room, frame = drawn_room(addon), drawn_frame(addon)
    scene.use_room(room, frame, False)

    class Window(skinfile.Window):
        def __init__(self):
            super().__init__()  # drawn on 1280 x 720, whatever the screen
            folder = media or os.path.join(addon.getAddonInfo("path"), "resources", "media")
            self.choice = choice or Choice.read(addon)
            self.focus = ("row", 0)
            self.button = 1  # the button last on (Enregistrer at first): the remote comes back to it
            self.saved = False
            self.home = xbmcgui.Window(HOME)
            self.shown = None
            scene.use_room(room, frame, scene.room_tall(self.choice.pairs))  # "tall" as the pairs are at first
            plan = _Plan(sayer(addon))  # the add-on's language (« Language »)
            plan.stands = self.choice.stands  # those drawn, as chosen in "Apparence de la scène"
            self.specs = plan.build()
            controls = []
            for spec in self.specs:
                if spec.kind == "image":
                    if spec.file == "screen.png":
                        spec.colour = _argb(WHITE, self.choice.screen)
                    if spec.file.startswith("shadow_"):  # it ends where the floor does
                        spec.file = scene.shadow_file(folder, spec.file[7:-4])
                    path = scene.room_file(folder, spec.file, tall=getattr(spec, "tall", None))
                    spec.control = skinfile.Image(*spec.box, os.path.join(folder, path), colorDiffuse=spec.colour)
                else:
                    spec.said = spec.say(self.choice) if callable(spec.say) else spec.say
                    spec.control = skinfile.Label(*spec.box, spec.said, font=spec.font,
                                                  textColor=spec.colour, alignment=spec.align)
                controls.append(spec.control)
            self.addControls(controls)
            self.will_change(spec for spec in self.specs if callable(spec.say))
            for spec in self.specs:
                if spec.token:
                    spec.control.setVisibleCondition(CONDITION % spec.token)
                if getattr(spec, "zoom", None):
                    slide = getattr(spec, "slide", None)
                    spec.control.setAnimations([slide, spec.zoom] if slide else [spec.zoom])  # the last is done first
            self.update()

        def update(self):
            """Show what goes with the values and the row chosen (the room "tall" or not among them): the texts
            that changed, then all at once."""
            self.gather()
            seen = tokens(self.choice, self.focus)
            for spec in self.specs:
                if spec.kind == "label" and callable(spec.say) and (spec.token is None or spec.token in seen):
                    text = spec.say(self.choice)
                    if text != spec.said:
                        spec.control.setLabel(text)
                        spec.said = text
            shown = "".join("_%s_" % token for token in sorted(seen))
            self.give()
            if shown != self.shown:
                self.home.setProperty(PROPERTY, shown)
                self.shown = shown

        def onAction(self, action):
            code = action.getId()
            if code in BACK_ACTIONS:
                self.close()
                return
            rows = self.choice.rows()
            where, at = self.focus
            if where == "row":
                if code == ACTION_UP:  # from the first row, round to the button last on
                    where, at = ("row", at - 1) if at > 0 else ("button", self.button)
                elif code == ACTION_DOWN:
                    where, at = ("row", at + 1) if at + 1 < len(rows) else ("button", self.button)
                elif code in (ACTION_LEFT, ACTION_RIGHT, ACTION_SELECT):
                    self.choice.step(rows[at], -1 if code == ACTION_LEFT else 1)
                else:
                    return
            else:
                if code == ACTION_UP:
                    where, at = "row", len(rows) - 1
                elif code == ACTION_DOWN:  # from the buttons, round to the first row
                    where, at = "row", 0
                elif code in (ACTION_LEFT, ACTION_RIGHT):
                    at = 0 if code == ACTION_LEFT else 1
                elif code == ACTION_SELECT:
                    self.saved = at == 1
                    self.close()
                    return
                else:
                    return
            self.focus = (where, at)
            if where == "button":
                self.button = at
            self.update()

        def onControl(self, control):
            pass

    return Window()


def fresh():
    """The add-on as its settings are now: the one a window was opened with has them all as they were then, and would write
    them all, those changed on the web page meanwhile too."""
    import xbmcaddon

    return xbmcaddon.Addon("service.spatialvision")


def save(addon, before, after):
    """Write the settings that changed: the service then makes its room again by itself."""
    old = before.settings()
    for name, (kind, value) in after.settings().items():
        if old[name][1] != value:
            getattr(addon, "setSetting" + kind)(name, value)


def run(addon):
    """The settings' button: the window, then the settings written if Enregistrer was pressed."""
    import skinfile
    import xbmcgui

    before = Choice.read(addon)
    shown = window(addon)
    try:
        shown.doModal()
        if shown.saved:
            save(fresh(), before, shown.choice)
    finally:
        xbmcgui.Window(HOME).clearProperty(PROPERTY)
        skinfile.keep(shown)
