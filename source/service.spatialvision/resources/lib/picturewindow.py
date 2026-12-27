"""The window "Apparence de l'analyse": how the picture's analysis (picture.py) is shown over the video: what it
shows, in a corner, over the whole picture or as a dashboard, where, how big, on which ground, and its tools; chosen
with the remote while the left shows it over a made-up film. RunScript(service.spatialvision,picturelook): run().

Made as "Apparence de la fenêtre" is (colourwindow.py), whose column, squares and buttons it has. The preview is
the analysis itself: the same drawings (scopes.py) of a picture measured the same way (media/picture_sample.bin,
that film as a bright HDR video would be read), each made when it is first seen, then kept in the add-on's data
for the next time: the first of them are made ahead, once the add-on is there (ahead.py).
"""

import collections
import json
import math
import os
import zlib
from _thread import allocate_lock, start_new_thread

import layoutwindow  # its ACCENT, read when drawn
import scopes
from colourwindow import (
    CONDITION, PROPERTY, SCREEN, SCREEN_FRAME, _ColourPlan, _next, _pixels, _slide, column_tokens, save,
)
from layoutwindow import (
    ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT, ACTION_SELECT, ACTION_UP, BACK_ACTIONS, CENTRE, HOME, SOFT, WHITE,
    _baseline,
)
from scopes import LAYOUTS, LAYOUTS_SHOWN, POSITIONS, SIZES, THREE, TOOLS, TOOLS_KEPT, VIEWS, places_of, said, tools_of
from words import language_of, percent, sayer, words_path

WHITE_ALL = "0xFFFFFFFF"  # a picture as it is
OPACITIES = tuple(range(0, 101, 10))  # the setting picture_opacity, in %
STEPS = {ACTION_LEFT: (-1, 0), ACTION_RIGHT: (1, 0), ACTION_UP: (0, -1), ACTION_DOWN: (0, 1)}  # over the grid: across, down
SECTIONS = ("display", "tools")  # what the rows below « Personnaliser » are of
PIECES = 7 + len(TOOLS)  # pictures over the film at the most: the picture, its scale, its title, its mark and that one's words, the tools; the grid, a place
WIDE, HIGH = 384, 216  # of the picture measured


class PictureChoice:
    """What the window shows and saves: the settings picture_*. `tools`: {view: its own, as such a setting has them}."""

    OWN = {"wave": "wave_ink", "cie": "diagram", "time": "values"}  # the tools with a row of their own below them

    def __init__(self, view="heat", layout="full", corner="bottomright", size=60, black=True, tools=None, values=0, opacity=100, edges=True, names=True, peak=True, diagram=0, wave_ink=0, solid=0):
        self.view = view if view in VIEWS else VIEWS[0]  # None: the tools alone
        self.layout = layout if layout in LAYOUTS else LAYOUTS[0]
        self.corner = corner if corner in POSITIONS else POSITIONS[0]
        self.size, self.black, self.opacity = _slide(SIZES, size, 0), bool(black), _slide(OPACITIES, opacity, 0)
        self.edges, self.names = bool(edges), bool(names)  # of the windows: the line around them, and what they are called
        self.peak = bool(peak)  # the mark of the lightest point
        self.kept = {each: (tools or {}).get(each, "") for each in VIEWS}
        self.values = min(3, max(0, values))  # what the curve shows in Dolby Vision (scopes.Shown)
        self.diagram = min(3, max(0, diagram))  # which « Diagramme CIE » it is (scopes.Cie)
        self.wave_ink = min(3, max(0, wave_ink))  # in which colours « Forme d'onde » is (scopes.Wave)
        self.solid = min(1, max(0, solid))  # whether « Couleurs étendues » has one colour for each space, not those of the video
        self.section = SECTIONS[0]
        self.at = self.held = None  # the row the remote is on, and the one whose window the arrows move over the grid

    @property
    def tools(self):
        """Those of the view."""
        return tools_of(self.kept[self.view])

    @property
    def grid(self):
        """Whether each window has a place of its own: over the whole picture always."""
        return bool(self.view) and self.layout == "full" or self.corner == "grid" and not (self.view and self.layout == "board")

    @property
    def inset(self):
        """Whether the picture is one of the windows."""
        return bool(self.view) and self.layout == "inset"

    def places(self):
        """{name: its place on the grid} of what is shown."""
        return places_of(self.kept[self.view] or ("" if self.view else TOOLS[0]), self.inset)

    def _keep(self, tools, places):
        """The picture's own place stays, though it is not a window now, unless a tool has taken it."""
        text, window = self.kept[self.view], {name: at for name, at in places.items() if name == "window"}
        if not window and "window:" in text:
            window = {"window": at for at in (places_of(text, True)["window"],) if at not in places.values()}
        self.kept[self.view] = scopes.kept(tools, dict({name: places[name] for name in tools if name in places}, **window))

    @classmethod
    def read(cls, addon):
        def pick(table, name):
            number = addon.getSettingInt(name)
            return table[number] if 0 <= number < len(table) else ""

        return cls(pick(VIEWS, "picture_view"), pick(LAYOUTS, "picture_display"), pick(POSITIONS, "picture_corner"),
                   addon.getSettingInt("picture_size"), addon.getSettingBool("picture_black"),
                   {view: addon.getSettingString(name) for view, name in TOOLS_KEPT.items()}, addon.getSettingInt("picture_curve"),
                   addon.getSettingInt("picture_opacity"), addon.getSettingBool("picture_edges"), addon.getSettingBool("picture_names"),
                   addon.getSettingBool("picture_peak"), addon.getSettingInt("picture_cie"), addon.getSettingInt("picture_wave"), addon.getSettingInt("picture_wide"))

    def settings(self):
        return {"picture_view": ("Int", VIEWS.index(self.view)), "picture_display": ("Int", LAYOUTS.index(self.layout)),
                "picture_corner": ("Int", POSITIONS.index(self.corner)), "picture_size": ("Int", self.size),
                "picture_black": ("Bool", self.black), "picture_opacity": ("Int", self.opacity), "picture_curve": ("Int", self.values),
                "picture_cie": ("Int", self.diagram), "picture_wave": ("Int", self.wave_ink), "picture_wide": ("Int", self.solid),
                "picture_edges": ("Bool", self.edges), "picture_names": ("Bool", self.names), "picture_peak": ("Bool", self.peak),
                **{name: ("String", self.kept[view]) for view, name in TOOLS_KEPT.items()}}

    def rows(self):
        """The tools alone are never over all; what is over all has no place, nor a size but for its tools. What the curve
        shows comes with it, as the diagram's own and the waveform's."""
        if self.section == "tools":
            found = ["section"] + ["window"] * (self.grid and self.inset)
            for tool in TOOLS:
                found.append(tool)
                if tool in self.OWN and tool in self.tools:
                    found.append(self.OWN[tool])
            return found
        cornered = not self.view or self.layout == "inset"
        sized = cornered or self.layout == "full" and self.tools
        return (["section", "view"] + ["solid"] * (self.view == "wide") + ["layout"] * bool(self.view) + ["corner"] * cornered + ["size"] * bool(sized)
                + ["black", "opacity", "edges", "names"] + ["peak"] * (self.view == "heat"))

    def step(self, row, way):
        if row == "section":
            self.section = _next(SECTIONS, self.section, way)
        elif row == "view":
            self.view = _next(VIEWS, self.view, way)
        elif row == "layout":
            self.layout = _next(LAYOUTS_SHOWN, self.layout, way)
        elif row == "corner":
            self.corner = _next(POSITIONS, self.corner, way)
        elif row == "size":
            self.size = _slide(SIZES, self.size, way)
        elif row in ("values", "diagram", "wave_ink"):
            setattr(self, row, _next((0, 1, 2, 3), getattr(self, row), way))
        elif row == "solid":
            self.solid = _next((0, 1), self.solid, way)
        elif row == "black":
            self.black = not self.black
        elif row == "opacity":
            self.opacity = _slide(OPACITIES, self.opacity, way)
        elif row in ("edges", "names", "peak"):
            setattr(self, row, not getattr(self, row))
        elif row == "window":  # to the next place that is free
            places = places_of(self.kept[self.view], True)
            free = [at for at in range(THREE * THREE) if at == places["window"] or at not in places.values()]
            places["window"] = _next(free, places["window"], way)
            self._keep(self.tools, places)
        else:  # the others stay where they are
            places, tools = self.places() if self.tools else {}, [tool for tool in TOOLS if (tool in self.tools) != (tool == row)]
            if not self.grid:
                places = {name: at for name, at in places.items() if "%s:%d" % (name, at) in self.kept[self.view].split()}
            self._keep(tools, places)
            if self.grid and row in tools:
                self._keep(tools, self.places())

    def hold(self, row):
        """OK on a window's row: the arrows move it, until OK again. Whether there is something to move."""
        if not self.grid or row not in TOOLS + ("window",):
            return False
        if row in TOOLS and row not in self.tools:
            self.step(row, 1)
        self.held = row
        return True

    def move(self, across, down):
        """The window held to the place beside: with the one that is there, if there is one."""
        places = self.places()
        line, column = divmod(places[self.held], THREE)
        to = min(THREE - 1, max(0, line + down)) * THREE + min(THREE - 1, max(0, column + across))
        places.update({name: places[self.held] for name, at in places.items() if at == to}, **{self.held: to})
        self._keep(self.tools, places)

    def marked(self):
        """Whether the lightest point is shown."""
        return self.view == "heat" and self.layout != "inset" and self.peak

    def options(self, row):
        """A row of a few values has its squares."""
        if row == "opacity":
            return None
        return {"section": (SECTIONS, self.section), "view": (VIEWS, self.view), "solid": ((0, 1), self.solid), "layout": (LAYOUTS_SHOWN, self.layout),
                "corner": (POSITIONS, self.corner), "size": (SIZES, self.size), "black": ((False, True), self.black),
                "edges": ((True, False), self.edges), "names": ((True, False), self.names), "peak": ((True, False), self.peak), "values": ((0, 1, 2, 3), self.values),
                "diagram": ((0, 1, 2, 3), self.diagram), "wave_ink": ((0, 1, 2, 3), self.wave_ink),
                "window": (tuple(range(THREE * THREE)), places_of(self.kept[self.view], True)["window"]),
                }.get(row) or ((False, True), row in self.tools)


class _PictureWords:
    """What the column says of each row: (its name, its value, its second line, its colour or None)."""

    CORNER = {"bottomright": 32003, "bottomleft": 32004, "topright": 32005, "topleft": 32006, "grid": 32627}
    PLACE = (32006, 32629, 32005, 32630, 32631, 32632, 32004, 32633, 32003)  # on the grid, from the top left
    OWN = {"heat": 32634, "wide": 32635, None: 32636}  # whose tools they are
    SECTION = {"display": (32000, 32605), "tools": (32604, None)}
    VIEW = {"heat": (32455, 32509), "wide": (32456, 32510), None: (32607, 32608)}
    LAYOUT = {"inset": (32495, 32511), "full": (32496, 32512), "board": (32610, 32611)}
    # A tool: its name, « Masqué » and « Affiché » as that name has it, its second line
    TOOL = {"wave": (32458, (32397, 32396), 32516), "cie": (32459, (32387, 32386), 32517), "histogram": (32460, (32387, 32386), 32518),
            "time": (32461, (32397, 32396), 32519), "parade": (32462, (32397, 32396), 32520), "vector": (32463, (32387, 32386), 32521),
            "facts": (32464, (32560, 32561), 32522)}

    def __init__(self, say):
        self.say = say

    def row(self, c, row):
        say = self.say
        if row == "section":
            word, under = self.SECTION[c.section]
            return say(32360), say(word), say(self.OWN[c.view] if c.section == "tools" else under), None
        if row == "view":
            word, under = self.VIEW[c.view]
            return say(32465), say(word), say(under if c.view or c.tools else 32609), None
        if row == "solid":
            return say(32903), say(32904 + c.solid), say(32906 + c.solid), None
        if row == "layout":
            word, under = self.LAYOUT[c.layout]
            return say(32494), say(word), say(under), None
        if row == "corner":
            return say(32002), say(self.CORNER[c.corner]), say(32628 if c.corner == "grid" else 32523), None
        if row == "window":
            return say(32637), say(self.PLACE[c.options(row)[1]]), say(32638), None
        if row == "size":
            return say(32007), percent(say, c.size), say(32524), None
        if row == "black":
            return say(32497), say(32498 + c.black), say(32513 + c.black), None
        if row == "opacity":
            return say(32023), percent(say, c.opacity), say(32641), None
        if row in ("edges", "names"):
            word = {"edges": 32642, "names": 32644}[row]
            return say(word), say(32241 if getattr(c, row) else 32049), say(word + 1), None
        if row == "peak":  # an inset has none, though the shortcut's menu may show all of them
            return say(32646), say(32386 if c.peak else 32387), say(32648 if c.layout == "inset" else 32647), None
        if row == "values":
            return say(32590), say((32476, 32591, 32592, 32593)[c.values]), say(32594 + c.values), None
        if row == "diagram":
            return say(32649), say(32650 + c.diagram), say(32654 + c.diagram), None
        if row == "wave_ink":
            return say(32321), say((32658, 32659, 32345, 32355)[c.wave_ink]), say((32661, 32663, 32660, 32662)[c.wave_ink]), None
        word, there, under = self.TOOL[row]
        return say(word), say(there[row in c.tools]), say(under), None

    def ends(self, c):
        return None

    def note(self, c):
        """Under the film: what the remote does to the window of the row it is on."""
        if c.held:
            return self.say(32639)
        return self.say(32640 if c.grid and c.at in c.places() else 32395)


class Sample:
    """The analysis of the made-up film: files(choice) -> [(its file, its box over a video of 1920 x 1080, its colour)],
    from the first drawn to the last. The files are kept in `folder`, the film measured only when one is missing, or
    meanwhile (measure())."""

    FACTS = {"name": "Dolby Vision", "size": "3840 × 2160 · 10 bits", "primaries": "P3", "mastering": (0.0001, 1000),
             "cll": 1000, "fall": 64, "dovi": {"profile": "8.1", "layer": "", "version": "CM v4.0", "active": (3840, 2160),
                                                "l1": (0.0001, 4, 1000), "l6": True}}

    # Seconds, and how light: the lightest point and the average, beside this picture's own.
    SCENES = ((7, 0.36, 0.6), (4.5, 1.2, 2.2), (6, 0.2, 0.25), (3, 2.4, 5.0), (5.5, 0.8, 1.4), (8, 0.28, 0.4), (2.5, 1.8, 3.6), (6.5, 0.5, 0.9), (7, 0.14, 0.18), (10, 1.0, 1.0))

    def __init__(self, media, say, folder):
        self._folder, self._from = folder, media
        self._language = language_of(say)
        self._words = scopes.Words(said(say), self._language)
        self._film, self._measuring = None, allocate_lock()
        self._made, self._stamp = {}, self._drawn_with()  # Kodi remembers pictures by their names: other drawings, other names
        try:
            os.makedirs(folder, exist_ok=True)
            self._kept = {name for name in os.listdir(folder) if name.startswith("analysis-")}
            for name in [name for name in self._kept if not name.startswith(self._stamp) or name.endswith(".part")]:  # another version's, or half made
                self._kept.remove(name)
                os.remove(os.path.join(folder, name))
        except OSError:
            self._kept = set()

    def _drawn_with(self):
        """How the names begin of what is drawn with these programs, these letters, this film and these words."""
        here = os.path.dirname(os.path.abspath(__file__))
        used = [os.path.join(here, name + ".py") for name in ("analysis", "capture", "picturewindow", "scopes", "words")]
        used += [os.path.join(self._from, name) for name in ("picture.bin", "picture_sample.bin")]
        used.append(words_path(os.path.dirname(os.path.dirname(here)), self._language))
        told = [os.stat(path) for path in used]
        return "analysis-%s-%08x-" % (self._language, zlib.crc32(repr([(each.st_size, each.st_mtime_ns) for each in told]).encode()))

    def _measured(self):
        """The film's picture, and what is found in it."""
        with self._measuring:
            if not self._film:
                import analysis  # only here: they take their time
                import capture

                with open(os.path.join(self._from, "picture_sample.bin"), "rb") as file:
                    points = zlib.decompress(file.read())
                self._media, self._tables = scopes.load(self._from), analysis.Tables("pq", capture.MATRIX)
                film = analysis.Picture(points, WIDE, HIGH, self._tables)
                self._found = film.measure(True)
                self._film = film
            return self._film

    def measure(self):
        """The film measured while the window is looked at: a value changed soon needs it."""
        def meanwhile():
            try:
                self._measured()
            except (OSError, ValueError, zlib.error):
                pass  # said when a picture needs it

        if not self._film:
            start_new_thread(meanwhile, ())

    def _write(self, name, data):
        """A file of the add-on's data, never seen half written: its path, "" if it cannot be."""
        path = os.path.join(self._folder, name)
        try:
            with open(path + ".part", "wb") as file:
                file.write(data)
            os.replace(path + ".part", path)
        except OSError:
            return ""
        self._kept.add(name)
        return path

    def _lightest(self):
        """Where the film's lightest point is, in parts of its picture."""
        name = self._stamp + "lightest.json"
        try:
            with open(os.path.join(self._folder, name), "rb") as file:
                across, down = json.loads(file.read())
        except (OSError, ValueError, TypeError):
            self._measured()
            across, down = (self._found["at"][0] + 0.5) / WIDE, (self._found["at"][1] + 0.5) / HIGH
            self._write(name, json.dumps([across, down]).encode())
        return across, down

    def _shown(self, how=0):
        """A minute of it, one scene after the other, for « Courbe de luminosité », and what Dolby Vision would tell of each."""
        peak, mean = self._found["peak"], self._found["mean"]
        times, when = collections.deque(), 0.0
        for seconds, light, its_mean in self.SCENES:
            stated = self.FACTS["dovi"]["l1"][2] * light, max(2.4, self.FACTS["dovi"]["l1"][1] * its_mean)
            for k in range(round(seconds * 10)):
                moves = 1.0 + 0.05 * math.sin(when * 2.3) + 0.03 * math.sin(when * 7.1)
                times.append(scopes.moment(when, peak * light * moves, mean * its_mean * (2 + moves) / 3, stated))
                when += 0.1
        times.append(scopes.moment(when, peak, mean, stated))
        return scopes.Shown(self._film, self._film.half(), self._found, times, (peak, mean), self.FACTS, self._found, how)

    def _draw(self, name, view, size):
        if name == "ground":
            return scopes.png(8, 8, bytes(64), [(0, 0, 0)])
        if name in ("grid", "place", "held"):
            return _lines(*size, name)
        picture = self._measured()
        media, words = self._media, self._words
        if name == "picture":
            return scopes.picture_png(picture, view, self._tables)
        if name == "window":
            return scopes.Window(media, words, view, size).png(self._found)
        if name == "mark":
            return scopes.Spot(media, words).mark()
        if name in ("spot", "spot_left"):
            return scopes.Spot(media, words).png(self._found, name == "spot_left")
        if name in ("scale", "title"):
            return scopes.Bars(media, words, view).pngs(self._found)[name == "title"]
        name, how = name.partition("+")[::2]
        return scopes.KIND[name](media, words, size, self._tables).png(self._shown(int(how or 0)))

    def _file(self, name, view, ground, size=None):
        """`view`: "solid" for « Couleurs étendues » where it has one colour for each space."""
        # The view tells two pictures of the windows apart; the tools, the same in both, are drawn once.
        key = (name, view if name in ("picture", "window", "scale", "title") else "any", ground if name not in ("ground", "picture", "grid", "place", "held") else (0, 0, 1, 1), size)
        if key not in self._made:
            file = self._stamp + "%s-%s-%d%03d%d%d-%dx%d.png" % (key[:2] + key[2] + (size or (0, 0)))
            if file in self._kept:
                self._made[key] = os.path.join(self._folder, file)
            else:
                number = int(name.partition("+")[2] or 0)  # that is the diagram's, the waveform's or the curve's own
                scopes.use_look(*key[2], number, number, key[1] != "solid")
                self._made[key] = self._write(file, self._draw(name, "wide" if view == "solid" else view, size))
        return self._made[key]

    def files(self, c):
        found, places, ground = [], c.places() if c.grid else None, (c.black, c.opacity, c.edges, c.names)
        tools = c.tools if c.view or c.tools else [TOOLS[0]]  # as picture.look_of() has it
        view = "solid" if c.view == "wide" and c.solid else c.view
        for name, box, drawn in scopes.arrangement(c.view, c.layout, c.corner, c.size, tools, True, places, c.names):
            own = {"time": c.values, "cie": c.diagram, "wave": c.wave_ink}.get(name)
            if own:
                name += "+%d" % own
            colour = "0x%02XFFFFFF" % round(2.55 * c.opacity) if name == "ground" else WHITE_ALL
            found.append((self._file(name, view, ground, drawn), box, colour))
            if name == "picture":
                picture = box
            if name == ("title" if c.layout == "full" else "picture") and c.marked():  # its lightest point
                square, place, left = scopes.Spot.place(picture, self._lightest())
                found.append((self._file("mark", None, ground), (*square, *scopes.Spot.MARK), WHITE_ALL))
                found.append((self._file("spot_left" if left else "spot", c.view, ground), (*place, *scopes.Spot.SIZE), WHITE_ALL))
        if places and c.at in places:  # the grid, and the place of the window whose row it is
            boxes = scopes.cells(c.layout == "full" and c.view)
            (x, y, wide, high), (right, low) = boxes[0], (sum(boxes[-1][k::2]) for k in (0, 1))
            found.append((self._file("grid", None, ground, (round(right - x), round(low - y))), (x, y, right - x, low - y), WHITE_ALL))
            found.append((self._file("held" if c.held else "place", None, ground, (round(wide), round(high))), boxes[places[c.at]],
                          "0xFF%02X%02X%02X" % layoutwindow.ACCENT))
        return found

    def clear(self):
        scopes.use_look(False, 90)


def _lines(wide, high, what):
    """The grid over the video, or one of its places, white: Kodi colours it as what is chosen everywhere is."""
    one, other = ((each - (THREE - 1) * scopes.GAP) / THREE if what == "grid" else each for each in (wide, high))
    boxes = [(round(k % THREE * (one + scopes.GAP)), round(k // THREE * (other + scopes.GAP))) for k in range(THREE * THREE if what == "grid" else 1)]
    points, thick = bytearray(wide * high), {"grid": 2, "place": 5, "held": 7}[what]
    for x, y in boxes:
        across, down = round(one), round(other)
        for row in range(y, min(high, y + down)):
            whole = row < y + thick or row >= y + down - thick
            line = b"\2" * across if whole else b"\2" * thick + b"\1" * (across - 2 * thick) + b"\2" * thick
            line = line[: wide - x]
            points[row * wide + x : row * wide + x + len(line)] = line
    inside, edge = {"grid": (20, 120), "place": (0, 255), "held": (64, 255)}[what]
    return scopes.png(wide, high, bytes(points), [(0, 0, 0, 0), (255, 255, 255, inside), (255, 255, 255, edge)])


def preview(plan, count=PIECES, note=None):
    """The left: the film, and over it the places of as many pictures (Window.place()); `note`: what is said under them."""
    x, y, wide = SCREEN
    high = wide * 9 / 16.0
    plan.rounded((x - 10, y - 10, wide + 20, high + 20), 16, SCREEN_FRAME, 1.0)
    plan.image("film.png", (x, y, wide, high))
    for k in range(count):
        plan.image("", (x, y, 10, 10), WHITE, 1.0, "piece%d" % k)
        plan.specs[-1].piece = k
    plan.label(x + wide / 2, _baseline(1008.7, "small"), wide, "small", SOFT, CENTRE, note or plan.words(32395))


def _parts(addon, say, media, profile):
    """What window() makes this one of: its title's text, its values, their words, its pictures, its left."""
    rows = _PictureWords(say)
    return 32492, PictureChoice.read(addon), rows, Sample(media, say, profile), lambda plan: preview(plan, PIECES, rows.note)


def window(addon, media=None, profile=None, parts=_parts):
    """The window, made and set to the settings, not shown yet: run() shows it. `parts`: another's (menuwindow.py)."""
    import skinfile
    import xbmcgui
    import xbmcvfs

    layoutwindow.use_accent(addon)
    folder = media or os.path.join(addon.getAddonInfo("path"), "resources", "media")
    profile = profile or xbmcvfs.translatePath(addon.getAddonInfo("profile"))
    say = sayer(addon)  # the add-on's language (« Language »)

    class Window(skinfile.Window):
        buttons = ("cancel", "save")

        def __init__(self):
            super().__init__()  # drawn on 1280 x 720, whatever the screen
            title, self.choice, rows, self.sample, left = parts(addon, say, folder, profile)
            plan = _ColourPlan(say, rows)
            self.specs = plan.build(title, left, None, self.buttons, self.choice)
            self.paged = plan.paged
            self.focus, self.button, self.saved = ("row", 0), "save", False
            self.home, self.shown = xbmcgui.Window(HOME), None
            for spec in self.specs:
                if spec.kind == "image":
                    path = os.path.join(folder, spec.file) if spec.file else ""
                    spec.control = skinfile.Image(*spec.box, path, colorDiffuse=spec.colour)
                else:
                    spec.said = spec.say(self.choice) if callable(spec.say) else spec.say
                    spec.control = skinfile.Label(*spec.box, spec.said, font=spec.font, textColor=spec.colour,
                                                  alignment=spec.align)
            self.addControls([spec.control for spec in self.specs])
            self.will_change(spec for spec in self.specs if callable(spec.say) or hasattr(spec, "piece"))
            for spec in self.specs:
                if spec.token:
                    spec.control.setVisibleCondition(CONDITION % spec.token)
            self.pieces = {spec.piece: spec for spec in self.specs if hasattr(spec, "piece")}
            self.update()

        def onInit(self):
            super().onInit()
            self.sample.measure()

        def place(self):
            """The pictures where they go: what changed. How many there are."""
            files = self.sample.files(self.choice)
            part = SCREEN[2] / 1920.0
            for k, (file, (x, y, wide, high), colour) in enumerate(files):
                spec = self.pieces[k]
                box = _pixels(SCREEN[0] + x * part, SCREEN[1] + y * part, wide * part, high * part)
                if box != spec.box:
                    spec.control.setPosition(box[0], box[1])
                    spec.control.setWidth(box[2])
                    spec.control.setHeight(box[3])
                    spec.box = box
                if file != spec.file:
                    spec.control.setImage(file, False)
                    spec.file = file
                if colour != spec.colour:
                    spec.control.setColorDiffuse(colour)
                    spec.colour = colour
            return len(files)

        def update(self):
            """Show what goes with the values and the row chosen: what changed, then all at once."""
            rows, (where, at) = self.choice.rows(), self.focus
            self.choice.at = rows[at] if where == "row" and at < len(rows) else None
            self.gather()
            seen = column_tokens(self.choice, self.focus, self.paged)
            seen |= {"piece%d" % k for k in range(self.place())}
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
            if getattr(self.choice, "held", None):  # a window is being placed: the arrows are for it
                if code in STEPS:
                    self.choice.move(*STEPS[code])
                elif code == ACTION_SELECT or code in BACK_ACTIONS:
                    self.choice.held = None
                else:
                    return
                self.update()
                return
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
                elif code == ACTION_SELECT and hasattr(self.choice, "hold") and self.choice.hold(rows[at]):
                    pass
                elif code in (ACTION_LEFT, ACTION_RIGHT, ACTION_SELECT):
                    self.choice.step(rows[at], -1 if code == ACTION_LEFT else 1)
                else:
                    return
            elif code == ACTION_UP:
                where, at = "row", len(rows) - 1
            elif code == ACTION_DOWN:
                where, at = "row", 0
            elif code in (ACTION_LEFT, ACTION_RIGHT):
                at = self.buttons[0 if code == ACTION_LEFT else 1]
            elif code == ACTION_SELECT:
                self.saved = at == "save"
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


def run(addon, parts=_parts):
    """The settings' button: the window, then the settings written if Enregistrer was pressed."""
    import skinfile
    import xbmcgui

    shown = window(addon, parts=parts)
    before = shown.choice.settings()
    try:
        shown.doModal()
        if shown.saved:
            save(layoutwindow.fresh(), before, shown.choice.settings())
    finally:
        xbmcgui.Window(HOME).clearProperty(PROPERTY)
        shown.sample.clear()
        skinfile.keep(shown)
