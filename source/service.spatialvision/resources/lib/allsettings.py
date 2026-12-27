"""All the settings of the add-on, tab by tab, as the large page (settingspage.py) and the panel at the side of the
video (settingsside.py) show them: which rows there are, under which titles, what each says, and what the remote does to it.

The values themselves are those of the windows there were before (layoutwindow.Choice, colourwindow's, picturewindow's,
menuwindow's), and Options here for the few others. A row is "part.name": the name is that of the row in its own window.
No Kodi here, for the tests on a PC.
"""

import copy

import colours
from colourwindow import (
    OPACITIES, SCREEN_STEPS, SEAT_STEPS, SIZES, BinauralChoice, HeatChoice, SceneChoice, WindowChoice,
    _BinauralWords, _chipped, _fill, _HeatWords, _next, _SceneWords, _slide, _WindowWords,
)
from layoutwindow import Choice, _Words
from menuwindow import MenuChoice, _MenuWords
from picturewindow import OPACITIES as PICTURE_OPACITIES, PictureChoice, _PictureWords
from scopes import SIZES as PICTURE_SIZES
from words import LANGUAGES, percent, sayer

TABS = ("general", "speakers", "scene", "binaural", "heat", "window", "picture")
TAB_WORD = {"speakers": 32362, "scene": 32031, "binaural": 32567, "heat": 32037, "window": 32030, "picture": 32454, "general": 32028}
try:  # in Kodi, not in the tests on a PC: no tab for the headphones' view where Kodi has no such setting (viewer.Viewer._headphones())
    import xbmcaddon
    if not xbmcaddon.Addon("service.spatialvision").getSettingBool("kodi_binaural"):
        TABS = tuple(name for name in TABS if name != "binaural")
except Exception:  # noqa: BLE001 - all the tabs, then
    pass
OFFSETS = tuple(range(-500, 501, 5))  # the setting offset_ms
PORTS = (1024, 65535)  # and web_port, from one to the other
LOOKS = ("scene.sizes",)  # of two looks, neither of them is « off »: the first one is that of a new installation
OPEN = ("key", "address")  # those of « Général » that open something, and what default.py calls it
RUNS = {"general.key": "key", "general.address": "address"}
# The rows there are only because of the one before them: a little further to the right
CHILDREN = ("ball_count", "speaker_count", "count", "seat", "screen_opacity", "values", "diagram", "wave_ink", "solid", "stands")


class Options:
    """The settings no window had before: Kodi's own dialog alone."""

    # name: (type, the first value)
    KEPT = {"language": ("Int", 0), "accent": ("Int", 0), "remember": ("Bool", False), "streamed": ("Bool", True), "read_twice": ("Bool", False), "prefer_truehd": ("Bool", True),
            "offset_ms": ("Int", 0), "web": ("Bool", True), "web_port": ("Int", 8765),
            "objects_original": ("Bool", False), "heat_original": ("Bool", False)}

    def __init__(self, **kept):
        for name, (_, first) in self.KEPT.items():
            setattr(self, name, kept.get(name, first))

    @classmethod
    def read(cls, addon):
        return cls(**{name: getattr(addon, "getSetting" + kind)(name) for name, (kind, _) in cls.KEPT.items()})

    def settings(self):
        return {name: (kind, getattr(self, name)) for name, (kind, _) in self.KEPT.items()}

    def step(self, row, way):
        if row == "language":
            self.language = _next(range(len(LANGUAGES)), self.language, way)
        elif row == "accent":
            self.accent = _next(range(len(colours.ACCENTS)), self.accent, way)
        elif row == "offset_ms":
            self.offset_ms = _slide(OFFSETS, self.offset_ms, way)
        elif row == "web_port":
            self.web_port = min(PORTS[1], max(PORTS[0], self.web_port + way))
        elif row not in OPEN:
            setattr(self, row, not getattr(self, row))

    def options(self, row):
        if row in ("language", "accent"):
            return tuple(range(len(LANGUAGES if row == "language" else colours.ACCENTS))), getattr(self, row)
        if row in OPEN + ("offset_ms", "web_port"):
            return None
        return (True, False), getattr(self, row)


class _OptionWords:
    LANGUAGE, ACCENT = (32434, 32435, 32900, 32901, 32902, 32556), (32428, 32429, 32430, 32431)
    YES = {"remember": (32887, 32851), "streamed": (32011, 32852), "read_twice": (32885, 32886), "prefer_truehd": (32010, 32853)}
    ON = {"web": (32053, 32855)}
    ORIGINAL = {"objects_original": (32856, 32857), "heat_original": (32858, 32859)}

    def __init__(self, say):
        self.say = say

    def row(self, c, row):
        """(its name, its value, what is said of it, its colour or None)."""
        say = self.say
        if row == "language":
            return say(32432), say(self.LANGUAGE[c.language]), say(32860), None
        if row == "accent":
            return say(32888), say(self.ACCENT[c.accent]), say(32861), colours.ACCENTS[c.accent][0]
        if row == "offset_ms":
            return say(32862), "%d ms" % c.offset_ms, say(32863), None
        if row == "web_port":
            return say(32055), str(c.web_port), say(32864), None
        if row in OPEN:
            name, under = {"key": (32061, 32865), "address": (32056, 32867)}[row]
            return say(name), say(32868 if row == "address" else 32869), say(under), None
        if row in self.YES:
            name, under = self.YES[row]
            return say(name), say(32438 if getattr(c, row) else 32546), say(under), None
        if row in self.ON:
            name, under = self.ON[row]
            return say(name), say(32870 if getattr(c, row) else 32708), say(under), None
        on = getattr(c, row)
        return say(32041), say(32438 if on else 32546), say(self.ORIGINAL[row][0 if on else 1]), None


class _LayoutWords:
    """The speakers' own, as the others tell theirs."""

    NAME = {"floor": 32362, "subwoofers": 32846, "heights": 32362}  # under the title of their layer

    def __init__(self, say):
        self._words, self.say = _Words(say), say

    def row(self, c, row):
        words = self._words
        return self.say(self.NAME[row]) if row in self.NAME else words.title(row), words.value(c, row), words.under(c, row), None


class All:
    """Every value, read from the settings, and what is done to them."""

    PARTS = ("speakers", "scene", "binaural", "heat", "window", "picture", "menu", "general")

    def __init__(self, **parts):
        for name in self.PARTS:
            setattr(self, name, parts[name])

    @classmethod
    def read(cls, addon):
        window = WindowChoice.read(addon)
        return cls(speakers=Choice.read(addon), scene=window.scene, binaural=BinauralChoice.read(addon), heat=HeatChoice.read(addon),
                   window=window, picture=PictureChoice.read(addon), menu=MenuChoice.read(addon), general=Options.read(addon))

    def copy(self):
        return copy.deepcopy(self)

    # ---- what is there
    def groups(self, tab):
        """[(the number of a title's text, its rows)] of a tab, those there are with the values as they are."""
        def of(part, *names):
            return ["%s.%s" % (part, name) for name in names]

        if tab == "speakers":
            there = self.speakers.rows()
            pairs = [name for name in there if name.startswith("pair")]
            return [(32206, of("speakers", *(name for name in ("floor", "behind") if name in there))),
                    (32207, of("speakers", *(name for name in ("subwoofers", "wave") if name in there))),
                    (32208, of("speakers", "heights", *pairs)), (32029, of("speakers", "style", "marks"))]
        if tab == "scene":
            c = self.scene
            balls = ["ball_count"] + ["ball%d" % n for n in range(1, len(c.balls) + 1)] if c.ball_custom else []
            lights = ["speaker_count"] + ["speaker%d" % n for n in range(1, len(c.speakers) + 1)] if c.speaker_custom else []
            return [(32363, of("scene", "room", *["stands"] * (c.room == "high"), "frame", "view")),
                    (32361, of("scene", "balls", *balls, "marks", "sizes", "alone") + of("general", "objects_original")),
                    (32362, of("scene", "speakers", *lights, "silent")),
                    (32847, of("scene", "seat_kind", *["seat"] * (c.seat_kind != "none"), "screen", *["screen_opacity"] * c.screen))]
        if tab == "binaural":
            c, found = self.binaural, [(32000, of("binaural", "look", "view", "listener", "preview"))]
            for name in colours.LAYERS:
                custom, chosen = c.own[name]
                rows = ["headphones"] * (name == "phones")
                if name != "phones" or c.headphones:
                    rows.append(name)
                    if custom:
                        rows += [name + "_count"] + ["%s%d" % (name, n) for n in range(1, len(chosen) + 1)]
                found.append((_BinauralWords.SECTION[name][0], of("binaural", *rows)))
            return found
        if tab == "heat":
            c = self.heat
            own = ["count"] + ["colour%d" % n for n in range(1, len(c.custom) + 1)] if c.palette == "custom" else []
            return [(32012, of("heat", "objects", "flat", "preview")), (32481, of("heat", "palette", *own)), (32669, of("general", "heat_original"))]
        if tab == "window":
            return [(32848, of("window", "corner", "size", "edge")), (32849, of("window", "opacity", "room_opacity", "grid_opacity", "infos_opacity")),
                    (32029, of("window", "rounded", "logo", "logo_opacity", "channels", "channels_opacity"))]
        if tab == "picture":
            shown, tools = self._picture_rows("display"), self._picture_rows("tools")
            frame = [name for name in ("black", "opacity", "edges", "names", "peak") if name in shown]
            return [(32000, of("picture", *(name for name in shown if name not in frame))), (32850, of("picture", *frame)), (32604, of("picture", *tools))]
        return [(32871, of("general", "language", "accent")),
                (32060, of("general", "key", "remember")),
                (32612, of("menu", *self.menu.rows())),
                (32669, of("general", "streamed", "read_twice", "prefer_truehd", "offset_ms")),
                (32882, of("general", "web", *["web_port", "address"] * self.general.web))]

    def _picture_rows(self, section):
        kept, self.picture.section = self.picture.section, section
        try:
            return [name for name in self.picture.rows() if name != "section"]
        finally:
            self.picture.section = kept

    def rows(self, tab):
        return [row for _, rows in self.groups(tab) for row in rows]

    def part(self, row):
        """(whose it is, its name there)."""
        part, _, name = row.partition(".")
        return getattr(self, part), name

    # ---- what is done
    def step(self, row, way):
        """The value before (-1) or after (1)."""
        part, name = self.part(row)
        part.step(name, way)
        if part in (self.heat, self.binaural):
            part.chosen(name)

    def on(self, row):
        """The remote is on that row: where a preview shows one of two sounds, it is that one's."""
        part, name = self.part(row)
        if part in (self.heat, self.binaural):
            part.chosen(name)
        self.picture.at = name if part is self.picture else None

    def options(self, row):
        """(the values of a row of a few, the one it has), None for a slider, a pair of speakers or what opens something."""
        part, name = self.part(row)
        if row.startswith("menu.") and name != "corners":
            return (False, True), name in self.menu.offered
        if part is self.picture and name == "size":
            return None
        values, now = part.options(name) or (None, None)
        if row == "picture.window":  # those where there is no other window
            taken = {at for each, at in self.picture.places().items() if each != "window"}
            values = tuple(at for at in values if at not in taken)
        if tuple(values or ()) == (True, False) and row not in LOOKS:
            values = False, True  # as a switch: on is on the right
        return values and (values, now)

    def slider(self, row):
        """How far along a slider it is, 0 to 1, None if it is not one."""
        part, name = self.part(row)
        steps, now = {
            "window.size": (SIZES, self.window.size), "binaural.listener": (OPACITIES, self.binaural.listener),
            "scene.seat": (SEAT_STEPS, self.scene.seat), "scene.screen_opacity": (SCREEN_STEPS, self.scene.screen_opacity),
            "picture.opacity": (PICTURE_OPACITIES, self.picture.opacity), "picture.size": (PICTURE_SIZES, self.picture.size),
            "general.offset_ms": (OFFSETS, self.general.offset_ms),
        }.get(row, (OPACITIES, getattr(part, name)) if row.startswith("window.") and name.endswith("opacity") else (None, None))
        return None if steps is None else steps.index(now) / (len(steps) - 1)

    def swatch(self, row):
        """The colours of what a row chooses the colours of, from the first to the last; None for the others."""
        part, name = self.part(row)
        if row == "scene.balls":
            return self.scene.ball_rgbs()
        if row == "scene.speakers":
            return [stop[2] for stop in self.scene.loudness()[1:]]
        if row == "heat.palette":
            return [stop[2] for stop in self.heat.stops()]
        if part is self.binaural and name in colours.LAYERS:
            return [stop[-1] for stop in self.layers()[name][-4:]]
        return None

    def layers(self):
        """The binaural view's colours, with the speakers' as they are now."""
        self.binaural.speakers = self.scene.loudness()
        return self.binaural.layers()

    def child(self, row):
        name = row.partition(".")[2]
        return name in CHILDREN or name.endswith("_count") or name.startswith("pair") or _chipped(name)

    def opens(self, row):
        return row.partition(".")[2] in OPEN

    # ---- what is kept
    def settings(self):
        """{setting: (type, value)} of all."""
        found = {}
        for part in self.PARTS:
            found.update(getattr(self, part).settings())
        return found


class Said:
    """What each row says, in one language."""

    def __init__(self, addon, language=None):
        self.say = say = sayer(addon, language)
        self._words = {"speakers": _LayoutWords(say), "scene": _SceneWords(say), "binaural": _BinauralWords(say), "heat": _HeatWords(say),
                       "window": _WindowWords(say), "picture": _PictureWords(say), "menu": _MenuWords(say), "general": _OptionWords(say)}
        # Shorter where the title over it says the rest, or the row it belongs to
        self._names = {"window.opacity": 32872, "window.room_opacity": 32363, "window.grid_opacity": 32627, "window.infos_opacity": 32667,
                       "scene.seat": 32849, "scene.screen_opacity": 32849, "binaural.headphones": 32000, "binaural.listener": 32884, "picture.opacity": 32849, "menu.corners": 32383}

    def row(self, c, row):
        """(its name, its value, a sentence about it, its colour or None)."""
        part, name = c.part(row)
        told = self._words[row.partition(".")[0]].row(part, name)
        if row == "binaural.look" and not c.menu.binaural:  # where one arrives, the view not there: what brings it
            return (*told[:2], self.say(32909), told[3])
        return (self.say(self._names[row]), *told[1:]) if row in self._names else told

    def whole(self, c, row):
        """« Paire 2 : Centre · Top »: the row in a few words, the one it belongs to too."""
        part, name = c.part(row)
        told = self._words[row.partition(".")[0]].row(part, name)
        return _fill(self.say(32874), told[:2])

    def values(self, c, row):
        """The words, and the colour, of each value of a row of a few, in its order; None for the others."""
        options = c.options(row)
        if options is None:
            return None
        other, found = c.copy(), {}
        for _ in options[0]:
            now = other.options(row)[1]
            found[now] = self.row(other, row)[1::2]
            other.step(row, 1)
        return [found.get(value, ("", None)) for value in options[0]]

    def number(self, c):
        return c.speakers.layout().text

    def percent(self, value):
        return percent(self.say, value)
