"""The appearance windows: "Apparence de la fenêtre" (where the 3D view is on the screen, how big, its
background, its corners, its header), "Apparence de la scène" (the colours of the objects and of the
speakers, the lines below the objects, the objects alone, the seat) and "Apparence de la heatmap" (its
style for each sound, its colours), chosen with the remote while the left shows them as the 3D view will.
RunScript(service.spatialvision,window), (...,scene) and (...,palette): run(addon, kind).

Made as the speaker layout window is (layoutwindow.py), with its geometry, its fonts and its pictures. Its
column has places for nine rows, each given the row that is there now: their words are set when they
change, a call each, and which row is chosen, and all that is seen, is one window property. Colours are
set on the pictures that have them, a call each, when they change. The heat map is live: a scene made up
for it, made as the film's is, in another process (showcase.py), its pictures shown as they come.

The values themselves (WindowChoice, SceneChoice, HeatChoice) need no Kodi, for the tests on a PC.
"""

import copy
import math
import os
import re
import struct
import time
import zlib

import colours
import heat
import layoutwindow  # its ACCENT and ON_DIM as « Couleur d'accentuation » has them, read when drawn
import scene
from heat import palette as heat_palette
from words import percent, sayer
from layoutwindow import (
    ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT, ACTION_SELECT, ACTION_UP, BACK, BACK_ACTIONS, BUTTON_EDGE,
    BUTTON_FILL, BUTTONS, CEILING, CENTRE, CHIP_MIDDLE, DIM, EDGE, GREY, HOME, KEEP, LEFT, PANEL,
    PANEL_FILL, RIGHT, ROOM_AREA, ROW_GAP, ROW_LIFT, ROW_LINE, ROW_MIDDLE, SEAT_UNDER, SEAT_WORD, SKIN, SOFT, TEXT, TEXT_X,
    TOP_PAD, UNDER_MIDDLE, WHITE, LAYOUT_ROW_H,
    _argb, _baseline, _corner_y, _Plan, _px, page_ends, page_tokens, room_box, wide,
)
from scene import (
    BALL, BALL_EDGE, CUBE_PICTURE, CUBES, DRIVER_PICTURE, EAR, FRAMES, LOUDNESS_MADE, PANEL_H, PANEL_W, SEAT_HIDES,
    ROOMS, SEAT_KINDS, SEATS, SHADOW_LIGHT, SILENT_DB, STAND_SHADOW, STAND_WIDTH, STANDS, STEM_LIGHT, Layout, lifted,
    project,
)

# ---- The values, and how they change -----------------------------------------------------------------

MARKS = ("none", "moving", "all")  # the setting object_marks
# In the order their rows go through them: the one the add-on starts with first, on the left.
MARKS_SHOWN = ("all", "moving", "none")
ROOMS_SHOWN = ("high", "listening", "classic")
SECTIONS = ("objects", "speakers", "seat")
SEAT_STEPS = (1,) + tuple(range(5, 101, 5))  # the seat's opacity, in %: never 0, the seat "none" hides it
SCREEN_STEPS = SEAT_STEPS  # the picture surface's, in %: never 0, "Masquée" hides it
PREVIEWS = ("objects", "flat")  # the heat map shown: of a sound with 3D objects, or without
OBJECT_HEAT, FLAT_HEAT = ("fog", "dots"), ("sheet", "balls")  # the settings heat_objects, heat_flat


def pick_room(addon):
    """The type of room the settings keep (scene.ROOMS), the first for a value past them."""
    number = addon.getSettingInt("room")
    return ROOMS[number] if 0 <= number < len(ROOMS) else ROOMS[0]


def pick_frame(addon):
    """The frame of the room the settings keep (scene.FRAMES, « Position »), the first for a value past them."""
    number = addon.getSettingInt("room_frame")
    return FRAMES[number] if 0 <= number < len(FRAMES) else FRAMES[0]


def pick_stands(addon):
    """« Pieds des enceintes » as the settings keep it (scene.STANDS), the first for a value past them."""
    number = addon.getSettingInt("speaker_stands")
    return STANDS[number] if 0 <= number < len(STANDS) else STANDS[0]


def _next(values, current, way):
    values = list(values)
    return values[(values.index(current) + way) % len(values)] if current in values else values[0]


def _count(chosen, wanted, first):
    """So many colours: those there are kept, the others are the first of `first` not chosen yet."""
    chosen = list(chosen[:wanted])
    for number in list(first) + list(range(len(colours.CHOICES))):
        if len(chosen) >= wanted:
            break
        if number not in chosen:
            chosen.append(number)
    return tuple(chosen)


def _turn(chosen, n, way):
    """The colour before or after the n-th one, among them all, round and round."""
    chosen = list(chosen)
    chosen[n] = (chosen[n] + way) % len(colours.CHOICES)
    return tuple(chosen)


class SceneChoice:
    """What "Apparence de la scène" shows and saves."""

    def __init__(self, ball_custom=False, balls=colours.BALL_FIRST, marks="moving", speaker_custom=False,
                 speakers=colours.SPEAKER_FIRST, alone=False, seat=100, seat_kind="armchair", screen=True,
                 screen_opacity=100, room="classic", frame=FRAMES[0], stands=STANDS[0]):
        self.room = room if room in ROOMS else ROOMS[0]  # how the room is drawn (scene.ROOMS)
        self.frame = frame if frame in FRAMES else FRAMES[0]  # and its walls (scene.FRAMES)
        self.stands = stands if stands in STANDS else STANDS[0]  # « Pieds des enceintes », in the high room
        self.section = "objects"
        self.ball_custom, self.balls = bool(ball_custom), tuple(balls)
        self.marks = marks if marks in MARKS else "moving"
        self.speaker_custom, self.speakers = bool(speaker_custom), tuple(speakers)
        self.alone = bool(alone)
        self.seat = min(SEAT_STEPS, key=lambda step: abs(step - seat))
        self.seat_kind = seat_kind if seat_kind in SEAT_KINDS else SEAT_KINDS[0]
        self.screen = bool(screen)  # the picture's rectangle on the front wall, and how opaque it is
        self.screen_opacity = min(SCREEN_STEPS, key=lambda step: abs(step - screen_opacity))
        self.demo = False  # the objects still, or moving to and fro (the button "Animation"): not kept

    @classmethod
    def read(cls, addon):
        marks, seat = addon.getSettingInt("object_marks"), addon.getSettingInt("seat")
        return cls(*colours.ball_setting(addon.getSettingString("ball_colours")),
                   marks=MARKS[marks] if 0 <= marks < len(MARKS) else "moving",
                   **dict(zip(("speaker_custom", "speakers"),
                              colours.speaker_setting(addon.getSettingString("speaker_colours")))),
                   alone=addon.getSettingBool("only_objects"), seat=addon.getSettingInt("seat_opacity"),
                   seat_kind=SEAT_KINDS[seat] if 0 <= seat < len(SEAT_KINDS) else SEAT_KINDS[0],
                   screen=addon.getSettingBool("screen"), screen_opacity=addon.getSettingInt("screen_opacity"),
                   room=pick_room(addon), frame=pick_frame(addon), stands=pick_stands(addon))

    def settings(self):
        """{setting: (type, value)} as the add-on keeps them."""
        return {
            "ball_colours": ("String", colours.ball_written(self.ball_custom, self.balls)),
            "object_marks": ("Int", MARKS.index(self.marks)),
            "speaker_colours": ("String", colours.speaker_written(self.speaker_custom, self.speakers)),
            "only_objects": ("Bool", self.alone), "seat_opacity": ("Int", self.seat),
            "seat": ("Int", SEAT_KINDS.index(self.seat_kind)),
            "screen": ("Bool", self.screen), "screen_opacity": ("Int", self.screen_opacity),
            "room": ("Int", ROOMS.index(self.room)), "room_frame": ("Int", FRAMES.index(self.frame)),
            "speaker_stands": ("Int", STANDS.index(self.stands)),
        }

    def rows(self):
        rows = ["room", "section"]  # the type of room first, whatever is customised below
        if self.section == "objects":
            rows.append("balls")
            if self.ball_custom:
                rows += ["ball_count"] + ["ball%d" % n for n in range(1, len(self.balls) + 1)]
            rows.append("marks")
        elif self.section == "speakers":
            rows.append("speakers")
            if self.speaker_custom:
                rows += ["speaker_count"] + ["speaker%d" % n for n in range(1, len(self.speakers) + 1)]
            rows.append("alone")
        else:  # "Pièce": its frame first (there is no place for it under the type of room: nine rows at most)
            rows.append("frame")
            if self.room == "high":  # the speakers at ear height up in the air: on stands, or not
                rows.append("stands")
            rows.append("seat_kind")
            if self.seat_kind != "none":  # "Aucun": no seat, nothing to be opaque
                rows.append("seat")
            rows.append("screen")
            if self.screen:
                rows.append("screen_opacity")
        return rows

    def step(self, row, way):
        if row == "room":
            self.room = _next(ROOMS_SHOWN, self.room, way)
        elif row == "frame":
            self.frame = _next(FRAMES, self.frame, way)
        elif row == "stands":
            self.stands = _next(STANDS, self.stands, way)
        elif row == "section":
            self.section = _next(SECTIONS, self.section, way)
        elif row == "balls":
            self.ball_custom = not self.ball_custom
        elif row == "ball_count":
            self.balls = _count(self.balls, _next(range(1, 5), len(self.balls), way), colours.BALL_FIRST)
        elif row.startswith("ball"):
            self.balls = _turn(self.balls, int(row[4:]) - 1, way)
        elif row == "marks":
            self.marks = _next(MARKS_SHOWN, self.marks, way)
        elif row == "speakers":
            self.speaker_custom = not self.speaker_custom
        elif row == "speaker_count":
            self.speakers = _count(self.speakers, _next(range(2, 5), len(self.speakers), way), colours.SPEAKER_FIRST)
        elif row.startswith("speaker"):
            self.speakers = _turn(self.speakers, int(row[7:]) - 1, way)
        elif row == "alone":
            self.alone = not self.alone
        elif row == "seat_kind":
            self.seat_kind = _next(SEAT_KINDS, self.seat_kind, way)
        elif row == "seat":  # a slider: it stops at both ends
            at = SEAT_STEPS.index(self.seat) + way
            self.seat = SEAT_STEPS[min(len(SEAT_STEPS) - 1, max(0, at))]
        elif row == "screen":
            self.screen = not self.screen
        elif row == "screen_opacity":
            self.screen_opacity = _slide(SCREEN_STEPS, self.screen_opacity, way)

    def options(self, row):
        """(the values of a row of a few, in order, the one it has now); None for the others (sliders, colours)."""
        return {"room": (ROOMS_SHOWN, self.room), "frame": (FRAMES, self.frame), "stands": (STANDS, self.stands),
                "section": (SECTIONS, self.section),
                "balls": ((False, True), self.ball_custom), "ball_count": (range(1, 5), len(self.balls)),
                "marks": (MARKS_SHOWN, self.marks), "speakers": ((False, True), self.speaker_custom),
                "speaker_count": (range(2, 5), len(self.speakers)), "alone": ((False, True), self.alone),
                "seat_kind": (SEAT_KINDS, self.seat_kind), "screen": ((True, False), self.screen)}.get(row)

    def ball_rgbs(self):
        return colours.ball_rgbs(self.ball_custom, self.balls)

    def loudness(self):
        return colours.loudness(self.speaker_custom, self.speakers, LOUDNESS_MADE)


class HeatChoice:
    """What "Apparence de la heatmap" shows and saves: the style for each sound, the palette; and which of
    the heat maps is shown: that of the sound whose row was last chosen (`chosen`)."""

    def __init__(self, palette="weather", custom=colours.HEAT_FIRST, objects="fog", flat="sheet",
                 seat=100, seat_kind="armchair", room=None, screen=True, screen_opacity=100):
        self.palette = palette if palette in colours.PALETTES else "weather"
        self.custom = tuple(custom)
        self.objects, self.flat = objects, flat  # the styles, of a sound with 3D objects and without
        self.preview = "objects"
        self.seat, self.seat_kind = max(1, seat), seat_kind  # shown as the 3D view shows them
        self.room = room  # the heat map's speakers, as painter.Painter has them
        self.screen, self.screen_opacity = bool(screen), max(1, screen_opacity)  # as the 3D view shows it
        self.demo = False  # the preview still, or moving (the button "Animation"): not kept

    @classmethod
    def read(cls, addon):
        def pick(table, key, first=0):
            number = addon.getSettingInt(key)
            return table[number] if 0 <= number < len(table) else table[first]

        layout = Layout.of(addon)
        # As the film's (viewer.py): the listener's speakers, or the original mix.
        room = None if addon.getSettingBool("heat_original") else layout.kept()
        return cls(pick(colours.PALETTES, "heat_colours", 1),
                   colours.numbers(addon.getSettingString("heat_custom"), 2, 4, colours.HEAT_FIRST),
                   pick(OBJECT_HEAT, "heat_objects"), pick(FLAT_HEAT, "heat_flat"),
                   addon.getSettingInt("seat_opacity"), pick(SEAT_KINDS, "seat"), room,
                   addon.getSettingBool("screen"), addon.getSettingInt("screen_opacity"))

    def settings(self):
        return {"heat_objects": ("Int", OBJECT_HEAT.index(self.objects)),
                "heat_flat": ("Int", FLAT_HEAT.index(self.flat)),
                "heat_colours": ("Int", colours.PALETTES.index(self.palette)),
                "heat_custom": ("String", colours.written(self.custom))}

    def rows(self):
        rows = ["objects", "flat", "palette"]
        if self.palette == "custom":
            rows += ["count"] + ["colour%d" % n for n in range(1, len(self.custom) + 1)]
        return rows + ["preview"]

    def chosen(self, row):
        """The row the remote is on: on a sound's row the heat map shown is that of this sound, and the row
        « Aperçu » says so; on the others it stays the one « Aperçu » shows."""
        if row in PREVIEWS:
            self.preview = row

    def step(self, row, way):
        if row == "objects":
            self.objects, self.preview = _next(OBJECT_HEAT, self.objects, way), "objects"
        elif row == "flat":
            self.flat, self.preview = _next(FLAT_HEAT, self.flat, way), "flat"
        elif row == "palette":
            self.palette = _next(colours.SHOWN, self.palette, way)
        elif row == "count":
            self.custom = _count(self.custom, _next(range(2, 5), len(self.custom), way), colours.HEAT_FIRST)
        elif row.startswith("colour"):
            self.custom = _turn(self.custom, int(row[6:]) - 1, way)
        elif row == "preview":
            self.preview = _next(PREVIEWS, self.preview, way)

    def options(self, row):
        return {"objects": (OBJECT_HEAT, self.objects), "flat": (FLAT_HEAT, self.flat),
                "palette": (colours.SHOWN, self.palette), "count": (range(2, 5), len(self.custom)),
                "preview": (PREVIEWS, self.preview)}.get(row)

    def look(self):
        return self.objects if self.preview == "objects" else self.flat

    def colours(self):
        """The palette as heat.palette() takes it: a name, or ["custom", its colours]."""
        return ["custom", list(self.custom)] if self.palette == "custom" else self.palette

    def stops(self):
        return heat_palette(self.colours())


CORNERS = ("bottomright", "bottomleft", "topright", "topleft")  # the setting corner, as viewer.py reads it
SIZES = tuple(range(60, 201, 10))  # the setting size, in %
OPACITIES = tuple(range(0, 101, 5))  # the setting opacity, in %


# The words of each frame of the room (scene.FRAMES): its name and what is under it.
FRAME_WORDS = {"tight": (32414, 32419), "wide": (32415, 32420), "raised": (32416, 32421), "front": (32454, 32455)}


def _slide(steps, current, way):
    """A slider's step next to the one nearest `current`: it stops at both ends."""
    at = min(range(len(steps)), key=lambda k: abs(steps[k] - current)) + way
    return steps[min(len(steps) - 1, max(0, at))]


class WindowChoice:
    """What "Apparence de la fenêtre" shows and saves: in which corner of the screen the 3D view is, how
    big, how opaque its background and the room itself, its corners, whether its header has the logo, and
    the channels of a film without objects beside it ("5.1", « Disposition des canaux »). The room in it
    is as "Apparence de la scène" keeps it (`scene`). How many objects there are is shown on the web page
    alone, which has that setting."""

    def __init__(self, corner="bottomright", size=100, opacity=90, rounded=True, logo=True, scene=None,
                 room_opacity=0, channels=True, studio_opacity=100, edge=False, inside=False, logo_opacity=100,
                 channels_opacity=100):
        self.corner = corner if corner in CORNERS else CORNERS[0]
        self.size = _slide(SIZES, size, 0)
        self.opacity = _slide(OPACITIES, opacity, 0)
        self.room_opacity = _slide(OPACITIES, room_opacity, 0)
        self.studio_opacity = _slide(OPACITIES, studio_opacity, 0)  # the room's own lines (« Studio opacity »)
        self.logo_opacity = _slide(OPACITIES, logo_opacity, 0)  # the format's logo (« Logo opacity »)
        self.channels_opacity = _slide(OPACITIES, channels_opacity, 0)  # the channels beside it (« Channels opacity »)
        self.inside = bool(inside)  # the logo and the channels on the picture surface (« Sur l'écran »)
        self.edge = bool(edge)  # the room against the screen's side (« Against the screen's edge »)
        self.rounded, self.logo, self.channels = bool(rounded), bool(logo), bool(channels)
        self.scene = scene or SceneChoice()
        self.demo = False  # nothing moves here

    @classmethod
    def read(cls, addon):
        corner = addon.getSettingInt("corner")
        return cls(CORNERS[corner] if 0 <= corner < len(CORNERS) else CORNERS[0], addon.getSettingInt("size"),
                   addon.getSettingInt("opacity"), addon.getSettingBool("rounded"), addon.getSettingBool("logo"),
                   SceneChoice.read(addon), addon.getSettingInt("room_opacity"), addon.getSettingBool("channels"),
                   addon.getSettingInt("studio_opacity"), addon.getSettingBool("room_edge"),
                   addon.getSettingBool("logo_inside"), addon.getSettingInt("logo_opacity"),
                   addon.getSettingInt("channels_opacity"))

    def settings(self):
        return {"corner": ("Int", CORNERS.index(self.corner)), "size": ("Int", self.size),
                "opacity": ("Int", self.opacity), "room_opacity": ("Int", self.room_opacity),
                "studio_opacity": ("Int", self.studio_opacity), "room_edge": ("Bool", self.edge),
                "rounded": ("Bool", self.rounded), "logo": ("Bool", self.logo), "channels": ("Bool", self.channels),
                "logo_inside": ("Bool", self.inside), "logo_opacity": ("Int", self.logo_opacity),
                "channels_opacity": ("Int", self.channels_opacity)}

    def rows(self):
        return ["corner", "size", "opacity", "room_opacity", "studio_opacity", "edge", "rounded", "logo", "logo_opacity", "inside", "channels",
                "channels_opacity"]

    def step(self, row, way):
        if row == "corner":
            self.corner = _next(CORNERS, self.corner, way)
        elif row == "size":
            self.size = _slide(SIZES, self.size, way)
        elif row in ("opacity", "room_opacity", "studio_opacity", "logo_opacity", "channels_opacity"):
            setattr(self, row, _slide(OPACITIES, getattr(self, row), way))
        elif row in ("rounded", "logo", "channels", "edge", "inside"):
            setattr(self, row, not getattr(self, row))

    def options(self, row):
        return {"corner": (CORNERS, self.corner), "rounded": ((True, False), self.rounded),
                "edge": ((False, True), self.edge), "inside": ((False, True), self.inside),
                "logo": ((False, True), self.logo), "channels": ((False, True), self.channels)}.get(row)

    @property
    def seat_kind(self):
        return self.scene.seat_kind

    def placement(self):
        """Where the 3D view is on the screen drawn in the window: (its left, its top, window pixels for each
        of its own), as panel.py puts it on a 1080p screen."""
        x, y, wide_ = SCREEN
        f, s = wide_ / 1920.0, self.size / 100.0
        left = VIEW_MARGIN if "left" in self.corner else 1920 - PANEL_W * s - VIEW_MARGIN
        if self.edge and ("right" in self.corner or self.inside or scene.FRAME == "front"):  # as panel.py: the room's walls, not the panel's empty edge, are VIEW_MARGIN from the side
            bx, by, bz = scene.room_box()
            xs = [project(sx * bx, sy * by, z)[0] for sx in (-1, 1) for sy in (-1, 1) for z in (0.0, bz)]
            left += max(0.0, (PANEL_W - max(xs)) * s) if "right" in self.corner else -max(0.0, min(xs) * s)
        top = VIEW_MARGIN if "top" in self.corner else 1080 - PANEL_H * s - VIEW_MARGIN
        return x + left * f, y + top * f, s * f


def words_middle(top, k):
    """The middle of the header's words, in window pixels, the 3D view's top being there (panel._header)."""
    return top + (HEAD_LOGO[1] + HEAD_LINE) * k - HEAD_STAND * SCREEN[2] / 1920.0


# ---- The words ----------------------------------------------------------------------------------------

def _fill(text, value):
    """text % value, or the text as it is: Kodi has no new text before a restart (an empty one)."""
    try:
        return text % value
    except (TypeError, ValueError):
        return text


def _chipped(row):
    """Whether the row is one of the colours: its value has its colour's square before it."""
    return re.match(r"(ball|speaker|colour)\d$", row) is not None


def _which(k, n, first, last, between):
    return first if k == 1 else last if k == n else between


class _SceneWords:
    SECTION = {"objects": (32361, 32364), "speakers": (32362, 32365), "seat": (32363, 32377)}
    MARK = {"none": (32049, 32331), "moving": (32376, 32332), "all": (32051, 32333)}
    STAND = {"dark": (32446, 32442), "light": (32447, 32445), "none": (32049, 32443)}  # Sombres, Clairs, Masqués

    def __init__(self, say):
        self.say = say

    def row(self, c, row):
        """(its name, its value, its second line, its colour or None)."""
        say = self.say
        if row == "room":
            k = ROOMS.index(c.room)
            return say(32021), say(32401 + k), say(32404 + k), None
        if row == "frame":
            word, under = FRAME_WORDS[c.frame]
            return say(32413), say(word), say(under), None
        if row == "stands":
            word, under = self.STAND[c.stands]
            return say(32441), say(word), say(under), None
        if row == "section":
            word, under = self.SECTION[c.section]
            return say(32360), say(word), say(under), None
        if row == "balls":
            return say(32321), say(32018 if c.ball_custom else 32322), say(32324 if c.ball_custom else 32323), None
        if row == "ball_count":
            n = len(c.balls)
            return say(32302), str(n), say(32326 if n == 1 else 32325), None
        if row.startswith("ball"):
            k, n = int(row[4:]), len(c.balls)
            number = c.balls[k - 1]
            return (_fill(say(32303), k), say(colours.NAMES + number),
                    say(32330 if n == 1 else _which(k, n, 32327, 32328, 32329)), colours.CHOICES[number])
        if row == "marks":
            word, under = self.MARK[c.marks]
            return say(32212), say(word), say(under), None
        if row == "speakers":
            return say(32367), say(32018 if c.speaker_custom else 32322), say(32309 if c.speaker_custom else 32368), None
        if row == "speaker_count":
            return say(32302), str(len(c.speakers)), say(32310), None
        if row.startswith("speaker"):
            k, n = int(row[7:]), len(c.speakers)
            number = c.speakers[k - 1]
            return (_fill(say(32303), k), say(colours.NAMES + number), say(_which(k, n, 32311, 32312, 32313)),
                    colours.CHOICES[number])
        if row == "alone":
            return say(32305), say(32371 if c.alone else 32370), say(32373 if c.alone else 32372), None
        if row == "seat_kind":
            return say(32213), say(SEAT_WORD[c.seat_kind]), say(SEAT_UNDER[c.seat_kind]), None
        if row == "screen":
            return say(32019), say(32396 if c.screen else 32397), say(32398 if c.screen else 32399), None
        if row == "screen_opacity":
            return say(32020), percent(say, c.screen_opacity), say(32400), None
        return say(32027), percent(say, c.seat), say(32374), None

    def ends(self, c):
        """The words at both ends of the colours' bar under the room, None for no bar."""
        if c.section == "objects":
            return self.say(32327), self.say(32328)
        if c.section == "speakers":
            return self.say(32334), self.say(32335)
        return None


class _HeatWords:
    PALETTE = {"green": (32044, 32307), "weather": (32045, 32308), "custom": (32018, 32309), "neon": (32315, 32316)}
    STYLE = {"fog": (32034, 32378), "dots": (32035, 32379), "sheet": (32040, 32380), "balls": (32042, 32381)}

    def __init__(self, say):
        self.say = say

    def row(self, c, row):
        say = self.say
        if row == "palette":
            word, under = self.PALETTE[c.palette]
            return say(32301), say(word), say(under), None
        if row == "count":
            return say(32302), str(len(c.custom)), say(32310), None
        if row.startswith("colour"):
            k, n = int(row[6:]), len(c.custom)
            number = c.custom[k - 1]
            return (_fill(say(32303), k), say(colours.NAMES + number), say(_which(k, n, 32311, 32312, 32313)),
                    colours.CHOICES[number])
        if row == "preview":  # what the picture shows: one sound or the other, and its style
            return (say(32304), say(32305 if c.preview == "objects" else 32306),
                    _fill(say(32314), say(self.STYLE[c.look()][0])), None)
        word, under = self.STYLE[c.objects if row == "objects" else c.flat]  # "objects" or "flat"
        return say(32305 if row == "objects" else 32306), say(word), say(under), None

    def ends(self, c):
        return self.say(32334), self.say(32335)


class _WindowWords:
    CORNER = {"bottomright": 32003, "bottomleft": 32004, "topright": 32005, "topleft": 32006}

    def __init__(self, say):
        self.say = say

    def row(self, c, row):
        say = self.say
        if row == "corner":
            return say(32002), say(self.CORNER[c.corner]), say(32388), None
        if row == "size":
            return say(32007), percent(say, c.size), say(32389), None
        if row == "opacity":
            return say(32023), percent(say, c.opacity), say(32390), None
        if row == "room_opacity":
            return say(32410), percent(say, c.room_opacity), say(32412), None
        if row == "studio_opacity":
            return say(32456), percent(say, c.studio_opacity), say(32457), None
        if row == "logo_opacity":
            return say(32467), percent(say, c.logo_opacity), say(32468), None
        if row == "channels_opacity":
            return say(32469), percent(say, c.channels_opacity), say(32470), None
        if row == "edge":
            return say(32458), say(32462 if c.edge else 32461), say(32459), None
        if row == "inside":
            return say(32463), say(32466 if c.inside else 32465), say(32464), None
        if row == "rounded":
            return say(32383), say(32384 if c.rounded else 32385), say(32391 if c.rounded else 32392), None
        if row == "channels":
            return say(32048), say(32386 if c.channels else 32387), say(32440), None
        return say(32046), say(32386 if c.logo else 32387), say(32393), None  # "logo"

    def ends(self, c):
        return None


# ---- The pictures painted here ------------------------------------------------------------------------

def png(width, height, rgba):
    """A PNG of these red, green, blue and opacity bytes, row after row."""
    line = 4 * width
    rows = b"".join(b"\0" + bytes(rgba[y * line:(y + 1) * line]) for y in range(height))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 1)) + chunk(b"IEND", b""))


def ramp(rgbs):
    """256 colours from the first to the last of these, each blended into the next."""
    return [tuple(int(round(c)) for c in colours.blend(rgbs, step / 255.0)) for step in range(256)]


def painted(places, alphas, colours_of):
    """Red, green, blue and opacity bytes: each place (0 to 255) given its colour of `colours_of`."""
    rgba = bytearray(4 * len(places))
    for channel in range(3):
        rgba[channel::4] = places.translate(bytes(colour[channel] for colour in colours_of))
    rgba[3::4] = alphas
    return rgba


class _Paints:
    """The pictures painted for a window, in the add-on's own folder, each made once."""

    def __init__(self, folder):
        self.folder, self.made, self.number = folder, {}, 0
        # Names no window had before: Kodi shows again the picture it remembers under a name, not the new file.
        self.opened = time.time_ns()
        try:
            os.makedirs(folder, exist_ok=True)
            for name in os.listdir(folder):  # those of a window before
                if name.startswith("colours-") and name.endswith(".png"):
                    os.remove(os.path.join(folder, name))
        except OSError:
            pass

    def get(self, key, make):
        """The picture `key` stands for, made by make() -> (width, height, rgba) the first time."""
        path = self.made.get(key)
        if path is None:
            self.number += 1
            path = os.path.join(self.folder, "colours-%x-%d.png" % (self.opened, self.number))
            try:
                with open(path, "wb") as file:
                    file.write(png(*make()))
            except OSError:
                path = ""
            self.made[key] = path
        return path

    def clear(self):
        for path in self.made.values():
            try:
                os.remove(path)
            except OSError:
                pass


def heard(stops, level):
    """(opacity, red, green, blue), 0 to 1, of a speaker that loud with these stops (scene.heard)."""
    if level <= SILENT_DB:
        return (0.0,) + tuple(c / 255.0 for c in stops[0][2])
    for (low, faint, dull), (high, strong, bright) in zip(stops, stops[1:]):
        if level <= high:
            break
    part = min(1.0, (level - low) / (high - low))
    return (faint + (strong - faint) * part,) + tuple((a + (b - a) * part) / 255.0 for a, b in zip(dull, bright))


def _light(light):
    return "0x%02X%02X%02X%02X" % tuple(int(round(255 * min(1.0, max(0.0, each)))) for each in light)


# ---- Where things are -------------------------------------------------------------------------------

PROPERTY = "spatialvision.colours"
CONDITION = "String.Contains(Window(Home).Property(%s),_%%s_)" % PROPERTY
SLOTS = 12  # rows at the most (LAYOUT_ROW_H apart, as in the layout window; ROW_STEP, closer, for the window's twelve)
ROW_STEP = 73
BAR = (330, 880, 1000, 14)  # the colours' bar under the room: from, to, its middle, how high
# The objects of the scene's room: where, and those that move (they have a line with "moving").
OBJECTS = ((-0.62, 0.55, 0.0), (0.5, 0.62, 0.3), (-0.2, 0.2, 0.55), (0.6, -0.1, 0.8), (-0.58, -0.45, 1.0),
           (0.18, -0.6, 0.4))
MOVING = (2, 3, 4)
SWAY = 26  # window pixels a moving object goes to and fro
LEVELS = (-8.0, -26.0, -40.0, -16.0, -34.0, -12.0, -22.0, -46.0, -30.0)  # how loud each speaker is shown
BASS = -12.0


BUTTON_WORDS = {"demo": 32382, "cancel": 32255, "save": 32256}
LIGHT = 14  # the light before "Animation": how wide; its glow, twice that, when it is on
LIGHT_AT = 40  # its middle from the button's left
DEMO_WIDE = 256  # its button: wider than the others, for its light and its word
LIGHT_OFF, LIGHT_ON, GLOW = (112, 120, 134), (60, 214, 110), 0.22  # still: grey; moving: green, glowing


class _ColourPlan(_Plan):
    """All the controls of a window, in the order Kodi draws them."""

    def __init__(self, words, rows):
        super().__init__(words)
        self.rows = rows  # _SceneWords or _HeatWords
        widest = max(wide(words(colours.NAMES + n), 33) for n in range(len(colours.CHOICES)))
        self.colour_x = max(KEEP - widest, TEXT_X + wide(_fill(words(32303), 4), 33) + 90)
        self.paged = {}  # (place, row) -> how many squares it has there (pages())

    def tinted(self, file, box, tint, token=None):
        """A picture whose colour follows the choice: tint(choice) -> its colour as Kodi has it."""
        self.image(file, box, WHITE, 1.0, token)
        self.specs[-1].tint = tint

    def sourced(self, box, source, token=None):
        """A picture painted for the choice: source(choice) -> its file."""
        self.image("white.png", box, WHITE, 1.0, token)
        self.specs[-1].source = source

    def live(self, box, look, token=None):
        """A heat map's live picture (showcase.py), given each one as it comes."""
        self.image("", box, WHITE, 1.0, token)
        self.specs[-1].live = look

    def part(self, choice, k, which):
        rows = choice.rows()
        if k >= len(rows):
            return None if which == 3 else ""
        return self.rows.row(choice, rows[k])[which]

    def build(self, title, room, bar, buttons=("cancel", "save"), choice=None):
        """`choice`: the values, whose rows of a few have their squares (none without)."""
        self.image("white.png", (0, 0, 1920, 1080), BACK, 0.96)  # over what was there
        room(self)
        self.label(60, _baseline(90, "title"), 1000, "title", TEXT, LEFT, "[B]%s[/B]" % self.words(title))
        if bar:
            self.bar(bar)
        self.column(buttons, choice)
        return self.specs

    def bar(self, source):
        """Under the room, the colours from one end to the other, and what they stand for."""
        x0, x1, middle, high = BAR
        self.sourced((x0, middle - high / 2, x1 - x0, high), source, "bar")
        ends = lambda c, which: (self.rows.ends(c) or ("", ""))[which]  # noqa: E731
        self.label(x0 - 18, _baseline(1008.7, "small"), 300, "small", SOFT, RIGHT, lambda c: ends(c, 0), "bar")
        self.label(x1 + 18, _baseline(1008.7, "small"), 300, "small", SOFT, LEFT, lambda c: ends(c, 1), "bar")

    def column(self, buttons, choice=None):
        px, py, pw, ph = PANEL
        self.rounded(PANEL, 22, PANEL_FILL, 0.97)
        places = _places(choice) if choice is not None else {}
        ends = page_ends({row: self.said(choice, row) for row in set().union(*places.values())}) if places else {}
        step = ROW_STEP if isinstance(choice, WindowChoice) else LAYOUT_ROW_H
        closer = (LAYOUT_ROW_H - step) * 0.35  # the second line nearer the first, in rows that are closer
        for k in range(SLOTS):
            y = py + TOP_PAD + k * step
            middle = y + ROW_MIDDLE - ROW_LIFT
            self.rounded((px + 14, y, pw - 28, step - ROW_GAP), 14, layoutwindow.ACCENT, 0.95, "hl%d" % k)
            if k:
                self.thin(px + 30, px + pw - 30, y - 3, ROW_LINE, "sp%d" % k)
            self.label(TEXT_X, middle, 420, "row", TEXT, LEFT, lambda c, k=k: self.part(c, k, 0), "slot%d" % k)
            for colour, token in ((DIM, "off%d" % k), (layoutwindow.ON_DIM, "on%d" % k)):
                self.label(TEXT_X, y + UNDER_MIDDLE - ROW_LIFT - closer, px + pw - 14 - TEXT_X, "under", colour, LEFT,
                           lambda c, k=k: self.part(c, k, 2), token)
            # A value right-aligned; a colour's, after its square.
            self.label(KEEP, middle, 360, "row", SOFT, RIGHT, lambda c, k=k: self.part(c, k, 1), "roff%d" % k)
            self.label(KEEP, middle, 360, "row", WHITE, RIGHT, lambda c, k=k: "[B]‹[/B]  " + self.part(c, k, 1),
                       "ron%d" % k)
            x = self.colour_x
            self.tinted("lw_chip.png", (x - 34, y + CHIP_MIDDLE - ROW_LIFT - 11, 22, 22),
                        lambda c, k=k: _argb(self.part(c, k, 3) or WHITE), "chip%d" % k)
            for colour, token in ((SOFT, "loff%d" % k), (WHITE, "lon%d" % k)):
                self.label(x, middle, EDGE - 14 - x, "row", colour, LEFT, lambda c, k=k: self.part(c, k, 1), token)
            self.label(x - 48, middle, 40, "row", WHITE, RIGHT, "[B]‹[/B]", "lon%d" % k)
            self.label(EDGE, middle, 40, "row", WHITE, RIGHT, "[B]›[/B]", "on%d" % k)
            # The squares of each row of a few values that may be there, where each has them
            for row in sorted(places.get(k, ())):
                if row in ends:
                    self.paged[k, row] = len(self.said(choice, row)[1])
                    self.pages(ends[row], y - ROW_LIFT, self.paged[k, row], _page_token(k, row))
        y, high, width, gap = BUTTONS
        room = 2 * width + gap - (len(buttons) - 1) * gap  # as wide as the two together
        others = (room - DEMO_WIDE) / (len(buttons) - 1) if "demo" in buttons else room / len(buttons)
        x = px + 24
        for name in buttons:
            width = DEMO_WIDE if name == "demo" else others
            self.rounded((x, y, width, high), high / 2, BUTTON_EDGE, 1.0)
            self.rounded((x, y, width, high), high / 2, BUTTON_FILL, 1.0, inset=1)
            self.rounded((x, y, width, high), high / 2, layoutwindow.ACCENT, 0.95, "b" + name)
            if name == "demo":
                self.light(x, y, width, high)
            else:
                self.label(x + width / 2, _baseline(y + 42.45, "button"), width - 20, "button", TEXT, CENTRE,
                           self.words(BUTTON_WORDS[name]))
            x += width + gap

    def said(self, choice, row):
        """(the name of a row of a few values, the words of each of them), as page_ends() takes them."""
        other, said = copy.deepcopy(choice), []
        for _ in choice.options(row)[0]:  # each value's words, one after the other
            said.append(self.rows.row(other, row)[1])
            other.step(row, 1)
        return self.rows.row(other, row)[0], said

    def light(self, x, y, width, high):
        """A light, then "Animation": grey while the objects stand still, green and glowing while they move."""
        d, cx, cy = LIGHT, x + LIGHT_AT, y + high / 2
        self.rounded((cx - d / 2, cy - d / 2, d, d), d / 2, LIGHT_OFF, 1.0, "dmoff")
        self.rounded((cx - d, cy - d, 2 * d, 2 * d), d, LIGHT_ON, GLOW, "dmon")
        self.rounded((cx - d / 2, cy - d / 2, d, d), d / 2, LIGHT_ON, 1.0, "dmon")
        start = cx + d / 2 + 18
        self.label(start, _baseline(y + 42.45, "button"), x + width - 18 - start, "button", TEXT, LEFT,
                   self.words(BUTTON_WORDS["demo"]))


def _studio(plan):
    left, top, k = room_box()
    box = (left, top, PANEL_W * k, PANEL_H * k)
    plan.image("studio.png", box)
    plan.tinted("screen.png", box, lambda c: _argb(WHITE, c.screen_opacity / 100.0), "scr")
    plan.image("lw_ceiling.png", box, WHITE, CEILING)
    return left, top, k


def _rgb(rgbs, part):
    return tuple(int(round(c)) for c in colours.blend(rgbs, part))


def scene_room(layout, look, lines, wave=True):
    """The room of "Apparence de la scène": the listener's speakers and subwoofers, the seat, objects up
    high and low; drawn in the order the 3D view draws them (overlay.py). `wave`: the subwoofers' rings on
    the floor (« Onde des caissons »), as the settings have it."""
    def room(plan):
        left, top, k = _studio(plan)
        half, ball = CUBES[look][0], CUBES[look][1]
        fit = half / CUBES["glass"][0]  # the subwoofers are drawn for the glass cubes' size

        def at(place, cube, grounded=False):
            across, up, near = project(*lifted(*place, cube, grounded))
            _, floor, _ = project(place[0], place[1], 0.0)
            return left + across * k, top + up * k, near, top + floor * k

        def centred(file, cx, cy, size, tint, token=None, sway=0):
            plan.tinted(file, (cx - size / 2, cy - size / 2, size, size), tint, token)
            plan.specs[-1].sway = sway

        def marks(cx, fy, line, near, tint, token, sway, bar=False):
            """Its shadow on the floor and its line up to it: two pictures. `bar`: a dark stand, a thin bar."""
            zoom = near * ball / BALL
            shadow = ("shadow.png", (cx - 14 * zoom * k, fy - 7 * zoom * k, 28 * zoom * k, 14 * zoom * k),
                      tint(SHADOW_LIGHT), token, sway)
            wide = STAND_WIDTH * 28 * zoom * k if bar else 2 * k
            stem = ("stand.png" if bar else "white.png", (cx - wide / 2, fy - line * k, wide, line * k),
                    tint(STEM_LIGHT), token, sway)
            return shadow, stem

        def drawn(pieces):
            for file, box, tint, token, sway in pieces:
                plan.tinted(file, box, tint, token)
                plan.specs[-1].sway = sway

        # The lines and shadows below the speakers up high, in grey, if the layout window wants them; a
        # seat as wide as a sofa hides those before the listener.
        # Those of a speaker in front of the listener are drawn twice: before the seat for a sofa (token
        # "spku"), after it for the others ("spko").
        hides = min(SEAT_HIDES.values()) if SEAT_HIDES else 2.0
        names = [name for name in layout.things if not name.startswith("S")]
        under, over = [], []
        for name in names if lines else ():
            place = layout.places[layout.things.index(name)]
            cx, cy, near, fy = at(place, half)
            line = (fy - cy) / k - near * _corner_y(place, half)
            if place[2] <= EAR or line <= 1.0:
                continue
            grey = lambda alpha: (lambda c: _argb(GREY, alpha))  # noqa: E731
            if place[1] > hides:
                under.append(marks(cx, fy, line, near, grey, "spku", 0))
                over.append(marks(cx, fy, line, near, grey, "spko", 0))
            else:
                over.append(marks(cx, fy, line, near, grey, "spk", 0))
        # In the high room, the stands of those at ear height, up in the air there (« Pieds des enceintes »):
        # light, as those above, tokens "stl", "stlu" and "stlo"; dark, a thin bar, its shadow black, "std"...
        light = lambda alpha: (lambda c: _argb(GREY, alpha))  # noqa: E731
        # (marks() asks for the line's light, STEM_LIGHT, and for the shadow's)
        dark = lambda alpha: (  # noqa: E731
            lambda c: _argb(WHITE, 1.0) if alpha == STEM_LIGHT else _argb((0, 0, 0), STAND_SHADOW))
        for name in names if scene.FLOATING else ():
            place = layout.places[layout.things.index(name)]
            cx, cy, near, fy = at(place, half)
            line = (fy - cy) / k - near * _corner_y(place, half)
            if place[2] > EAR or line <= 1.0:
                continue
            for tint, token in ((light, "stl"), (dark, "std")):
                if place[1] > hides:
                    under.append(marks(cx, fy, line, near, tint, token + "u", 0, tint is dark))
                    over.append(marks(cx, fy, line, near, tint, token + "o", 0, tint is dark))
                else:
                    over.append(marks(cx, fy, line, near, tint, token, 0, tint is dark))
        # Those below the objects up high, in their colour.
        for n, place in enumerate(OBJECTS):
            cx, cy, near, fy = at(place, half)
            line = (fy - cy) / k - near * BALL_EDGE * ball
            if place[2] <= EAR and not scene.FLOATING or line <= 1.0:  # in the high room, each has its line
                continue
            tint = lambda alpha, z=place[2]: (lambda c: _argb(_rgb(c.ball_rgbs(), z), alpha))  # noqa: E731
            over.append(marks(cx, fy, line, near, tint, "mk%d" % n, SWAY if n in MOVING else 0))
        drawn([shadow for shadow, _ in under] + [stem for _, stem in under])
        _seats(plan, left, top, k)
        drawn([shadow for shadow, _ in over])
        # The subwoofers, of glass with glass cubes, their drivers (and glass edges) lit by the bass; on the
        # floor in every room.
        for number in layout.subs:
            name = layout.things[number]
            cx, cy, near, _ = at(layout.places[number], half, True)
            centred(("subglass_%s.png" if look == "glass" else "sub_%s.png") % name, cx, cy,
                    near * CUBE_PICTURE * fit * k, lambda c: "0xFFFFFFFF", "spk")
            centred(("bass_%s.png" if wave else "bass_nowave_%s.png") % name, cx, cy, near * DRIVER_PICTURE * fit * k,
                    lambda c: _light(heard(c.loudness(), BASS)), "spk")
            # its edges lit as its driver, in the colour of how loud the bass is (of the solid box, those in front)
            centred(("subedge_%s.png" if look == "glass" else "subrim_%s.png") % name, cx, cy,
                    near * CUBE_PICTURE * fit * k, lambda c: _light(heard(c.loudness(), BASS)), "spk")
        drawn([stem for _, stem in over])
        cubes = []
        for i, name in enumerate(names):
            cx, cy, near, _ = at(layout.places[layout.things.index(name)], half)
            level = LEVELS[i % len(LEVELS)]
            cubes.append((name, cx, cy, near * CUBE_PICTURE * k,
                          lambda c, level=level: _light(heard(c.loudness(), level))))
        if look == "glass":  # what a glass cube shows of its back, behind the objects
            for name, cx, cy, size, tint in cubes:
                centred("behind_%s.png" % name, cx, cy, size, tint, "spk")
        for n, place in enumerate(OBJECTS):
            cx, cy, near, _ = at(place, half)
            centred("ball.png", cx, cy, near * ball * k, lambda c, z=place[2]: _argb(_rgb(c.ball_rgbs(), z)),
                    sway=SWAY if n in MOVING else 0)
        for name, cx, cy, size, tint in cubes:
            centred(("glass_%s.png" if look == "glass" else "solid_%s.png") % name, cx, cy, size, tint, "spk")
    return room

def in_room(draw, name, folder, suffix="", frame=None):
    """`draw` (a room's drawing) in the room `name` (scene.ROOMS), in the frame `frame` (scene.FRAMES; None:
    the one drawn now): its pictures that room's own where it has them (scene.room_file()); `suffix` after
    each token of what it draws, so that it is seen in that room only (tokens())."""
    def room(plan):
        scene.use_room(name, frame)
        start = len(plan.specs)
        draw(plan)
        for spec in plan.specs[start:]:
            if spec.kind == "image" and spec.file:
                spec.base = spec.file
                spec.file = scene.room_file(folder, spec.file)
            if suffix:
                spec.token = (spec.token or "") + suffix
    return room


def in_frames(tight, others):
    """Each picture of a room drawn in "tight" (`tight`), with where it goes and which file it shows in each
    frame (scene.FRAMES), as the same drawing in each other frame (`others`: frame -> its drawing) has them:
    spec.framed[frame] = (box, file). Each frame sees the room from its own camera: all may move. A drawing
    not alike, piece by piece, is "tight"'s in that frame."""
    def alike(other):
        return len(tight) == len(other) and all(
            one.kind == each.kind and getattr(one, "base", None) == getattr(each, "base", None) for one, each in zip(tight, other))
    drawn = {frame: (other if alike(other) else tight) for frame, other in others.items()}
    for n, one in enumerate(tight):
        if one.kind == "image" and getattr(one, "base", None):
            one.framed = dict({"tight": (one.box, one.file)}, **{frame: (other[n].box, other[n].file) for frame, other in drawn.items()})


def all_rooms(draw, folder, now, frame):
    """`draw` in each room, the one seen that of the choice (SceneChoice.room), each in every frame, the one
    chosen shown (SceneChoice.frame, Window.update()); then the room `now` drawn, in `frame`."""
    def room(plan):
        for name in ROOMS:  # as Kodi's conditions take them
            start = len(plan.specs)
            in_room(draw, name, folder, "_in" + name, "tight")(plan)
            others = {}
            for other in FRAMES:
                if other != "tight":  # drawn to see where all goes, then taken away
                    middle = len(plan.specs)
                    in_room(draw, name, folder, "_in" + name, other)(plan)
                    others[other] = plan.specs[middle:]
                    del plan.specs[middle:]
            in_frames(plan.specs[start:], others)
        scene.use_room(now, frame)
    return room

def heat_room(media):
    """The room of "Apparence de la heatmap": empty but for the seat, with the heat map of the style shown
    live, where the 3D view shows it (painter.layers())."""
    def room(plan):
        left, top, k = _studio(plan)
        for look in OBJECT_HEAT + FLAT_HEAT:
            x, y, w, h = (0, 0, PANEL_W, PANEL_H) if look == "fog" else heat.box(
                os.path.join(media, scene.room_file(media, "heat_%s.bin" % look)))
            plan.live((left + x * k, top + y * k, w * k, h * k), look, "pv_%s" % look)
        _seats(plan, left, top, k)
    return room


# "Apparence de la fenêtre": a screen, 16:9, in the room's place, and the 3D view on it as panel.py puts it.
SCREEN = (40, 243, 1110)  # its left, top and width, in window pixels
SCREEN_FRAME = (34, 37, 44)
VIEW_MARGIN = 40  # panel.MARGIN, in 1080p pixels
VIEW_BACK = (17, 19, 22)  # panel.BACK
# panel.LOGO, LOGO_LINE, (WORDS_AT, WORDS_AFTER_LOGO), STAND: the header, in the 3D view's own pixels
# (the logo as wide as its picture: scene.logo_width)
HEAD_LOGO, HEAD_LINE, HEAD_WORDS, HEAD_STAND = (22, 10, 128, 54), 32, (22, 168), 11
# What the small 3D view keeps of the scene's room: not what is too fine to be seen so small (the backs of
# the glass cubes), nor the windows' lighter ceiling.
VIEW_PIECES = ("studio.png", "screen.png", "seat_", "sub", "bass_", "ball.png", "glass_", "solid_", "shadow.png",
               "stand.png", "white.png")
VIEW_STEMS = ("stand.png", "white.png")  # of those, the stands and the lines below things: see _pixels()


class _Taken:
    """A picture a room's drawing asked for."""

    def __init__(self, file, box, tint, token):
        self.file, self.box, self.tint, self.token = file, box, tint, token


class _Taker:
    """Takes what a room's drawing (scene_room) asks for, where it would be drawn (room_box()), to draw it
    elsewhere."""

    def __init__(self):
        self.specs = []

    def image(self, file, box, colour=WHITE, alpha=1.0, token=None):
        self.specs.append(_Taken(file, box, lambda c, v=_argb(colour, alpha): v, token))

    def tinted(self, file, box, tint, token=None):
        self.specs.append(_Taken(file, box, tint, token))


def _pixels(x, y, w, h, stem=False):
    """A box in 1080p pixels, as the window has it (_Plan.image). `stem`: one as thin as a line, as wide
    wherever it is, its middle kept."""
    x0, y0, x1, y1 = _px(x), _px(y), _px(x + w), _px(y + h)
    if stem:
        wide_ = max(1, _px(w))
        return int(round((x + w / 2) / SKIN - wide_ / 2)), y0, wide_, max(1, y1 - y0)
    return x0, y0, max(1, x1 - x0), max(1, y1 - y0)


def window_room(choice, layout, look, lines, say, wave=True, logo_wide=HEAD_LOGO[2]):
    """The left of "Apparence de la fenêtre": a screen with a film on it, and the 3D view where it goes, as
    big as it is, with its background, its corners and its header; in it the room of "Apparence de la
    scène". What is in the 3D view has its place in it (`rel`, in its own pixels), the header's words
    where they start (`words`): Window.update() moves them."""
    def room(plan):
        x, y, wide_ = SCREEN
        high = wide_ * 9 / 16.0
        plan.rounded((x - 10, y - 10, wide_ + 20, high + 20), 16, SCREEN_FRAME, 1.0)
        plan.image("film.png", (x, y, wide_, high), WHITE, 1.0, "film")  # made-up, make_media.film
        taken = _Taker()
        scene_room(layout, look, lines, wave)(taken)
        r_left, r_top, r_k = room_box()
        seen = tokens(choice.scene, ("row", 0))
        left, top, k = choice.placement()

        def placed(file, rel, tint, token=None, stem=False):
            box = (left + rel[0] * k, top + rel[1] * k, rel[2] * k, rel[3] * k)
            plan.image(file, box, WHITE, 1.0, token)
            spec = plan.specs[-1]
            spec.tint, spec.rel, spec.stem, spec.box = tint, rel, stem, _pixels(*box, stem)

        back = lambda c: _argb(VIEW_BACK, c.opacity / 100.0)  # noqa: E731
        placed("panel.png", (0, 0, PANEL_W, PANEL_H), back, "rnd")
        placed("white.png", (0, 0, PANEL_W, PANEL_H), back, "sq")
        # The room itself, as opaque as chosen, under its lines (panel.py)
        placed("studio_fill.png", (0, 0, PANEL_W, PANEL_H), lambda c: _argb(VIEW_BACK, c.room_opacity / 100.0))
        for each in taken.specs:
            if not each.file.startswith(VIEW_PIECES) or each.token is not None and each.token not in seen:
                continue
            bx, by, bw, bh = each.box
            if each.file == "studio.png":  # the room's own lines, as opaque as « Studio opacity » has them
                tinted = lambda c, tint=each.tint: _argb(WHITE, c.studio_opacity / 100.0)  # noqa: E731
            else:
                tinted = lambda c, tint=each.tint: tint(c.scene)  # noqa: E731
            placed(each.file, ((bx - r_left) / r_k, (by - r_top) / r_k, bw / r_k, bh / r_k), tinted,
                   stem=each.file in VIEW_STEMS)
        from panel import FRONT_LEFT, FRONT_LOGO, FRONT_RIGHT
        from screenbox import BOX as SCREEN_BOX
        if scene.FRAME != "front":  # in the corner (« Dans le coin »)
            placed("logo_dolby_atmos.png", HEAD_LOGO[:2] + (logo_wide, HEAD_LOGO[3]), lambda c: _argb(WHITE, getattr(c, "logo_opacity", 100) / 100.0), "logo")
        # On the picture surface (« Sur l'écran »; « Vue de face » has it always): the logo alone in its middle, as wide
        # as panel.py has it there, and tilted as its top edge is.
        screen_at = SCREEN_BOX.get((scene.ROOM, scene.FRAME, scene.TALL and scene.FRAME in scene.WIDE_FRAMES))
        if scene.FRAME == "front":
            screen_at = (FRONT_LEFT, FRONT_RIGHT, 82, 0)
        if screen_at:
            left_, right_, top_, degrees = screen_at
            k = (right_ - left_) / float(FRONT_RIGHT - FRONT_LEFT)
            narrow = logo_wide * FRONT_LOGO[3] * k / float(HEAD_LOGO[3])
            placed("logo_dolby_atmos.png", ((left_ + right_ - narrow) / 2, top_ + (FRONT_LOGO[1] - 82) * k, narrow,
                                            FRONT_LOGO[3] * k), lambda c: _argb(WHITE, getattr(c, "logo_opacity", 100) / 100.0), "logoin")
            plan.specs[-1].turn = degrees
        plan.label(x + wide_ / 2, _baseline(1008.7, "small"), wide_, "small", SOFT, CENTRE, say(32395))
    return room


def _seats(plan, left, top, k):
    """Each seat, as opaque as chosen; "none" has no picture."""
    for kind in SEAT_KINDS:
        if SEATS.get(kind):
            x, y, w, h = SEATS[kind]
            plan.tinted("seat_%s.png" % kind, (left + x * k, top + y * k, w * k, h * k),
                        lambda c: _argb(WHITE, c.seat / 100.0), "seat_%s" % kind)


def heat_bar(paints):
    def source(c):
        rgbs = tuple(tuple(int(v) for v in stop[2]) for stop in c.stops())
        return paints.get(("bar", rgbs), lambda: (256, 1, painted(bytes(range(256)), b"\xff" * 256, ramp(rgbs))))
    return source


def scene_bar(paints):
    def source(c):
        rgbs = c.ball_rgbs() if c.section == "objects" else [stop[2] for stop in c.loudness()[1:]]
        rgbs = tuple(tuple(int(v) for v in each) for each in rgbs)
        return paints.get(("bar", rgbs), lambda: (256, 1, painted(bytes(range(256)), b"\xff" * 256, ramp(rgbs))))
    return source


def _places(choice):
    """{place in the column: the rows of a few values that may be there}, the keys making each list of rows
    (choice.rows()) from `choice` on."""
    places, seen, left = {}, set(), [copy.deepcopy(choice)]
    while left:
        each = left.pop()
        rows = tuple(each.rows())
        if rows in seen:
            continue
        seen.add(rows)
        for k, row in enumerate(rows):
            if each.options(row) is not None:
                places.setdefault(k, set()).add(row)
            for way in (-1, 1):
                other = copy.deepcopy(each)
                other.step(row, way)
                left.append(other)
    return places


def _page_token(k, row):
    return "pg%d%s%%d%%s" % (k, row.replace("_", ""))


def tokens(choice, focus, paged=None):
    """The tokens of all that is seen: `focus` is ("row", index in choice.rows()) or ("button", its name);
    `paged` the rows with squares (_ColourPlan.paged)."""
    found = set()
    rows = choice.rows()
    for k, row in enumerate(rows):
        on = focus == ("row", k)
        found.add("slot%d" % k)
        if paged and (k, row) in paged:  # its squares, the value shown filled
            found |= page_tokens(_page_token(k, row), choice.options(row), on)
        if _chipped(row):
            found |= {"chip%d" % k, ("lon%d" if on else "loff%d") % k}
        else:
            found.add(("ron%d" if on else "roff%d") % k)
        if on:
            found |= {"hl%d" % k, "on%d" % k}
        else:
            found.add("off%d" % k)
            if k:
                found.add("sp%d" % k)
    if focus[0] == "button":
        found.add("b" + focus[1])
    if isinstance(choice, SceneChoice):
        if not choice.alone:
            found |= {"spk", "spku" if choice.seat_kind in SEAT_HIDES else "spko"}
            if choice.stands != "none":
                token = "std" if choice.stands == "dark" else "stl"
                found |= {token, token + ("u" if choice.seat_kind in SEAT_HIDES else "o")}
        for n in range(len(OBJECTS)):
            if choice.marks == "all" or choice.marks == "moving" and n in MOVING:
                found.add("mk%d" % n)
        if choice.section != "seat":
            found.add("bar")
    elif isinstance(choice, WindowChoice):
        found |= {"film", "rnd" if choice.rounded else "sq"}
        if choice.logo:
            found.add("logoin" if choice.inside or scene.FRAME == "front" else "logo")
    else:
        found |= {"pv_%s" % choice.look(), "bar"}
    found.add("dmon" if choice.demo else "dmoff")
    if getattr(choice.scene if isinstance(choice, WindowChoice) else choice, "screen", True):
        found.add("scr")
    if choice.seat_kind in SEATS:
        found.add("seat_%s" % choice.seat_kind)
    if isinstance(choice, SceneChoice):  # its room drawn in each room (all_rooms()): those of the one chosen
        room = "_in" + choice.room
        found |= {each + room for each in found if each in ROOM_TOKENS or each.startswith(("mk", "seat_"))}
        found.add(room)
    return found


ROOM_TOKENS = ("spk", "spku", "spko", "std", "stdu", "stdo", "stl", "stlu", "stlo", "scr")  # with the objects' marks and the seats, those of scene_room()


# ---- "Animation": the objects that move ------------------------------------------------------------

SWAY_MS = 1700  # a moving object's way, one way


def _eased(part):
    return 0.5 - 0.5 * math.cos(math.pi * part)  # as Kodi's tween=sine easing=inout


def sway_part(seconds, start):
    """How far along its way (0 to 1) a moving object is `seconds` after "Animation" was turned on with it
    at `start` of it: as Kodi moves it (sway_moves), from there to the end, then to and fro."""
    p = max(0.0, seconds) * 1000.0 / SWAY_MS
    n = int(p)
    r = p - n
    return start * (1.0 - _eased(min(p, 1.0))) + _eased(r if n % 2 == 0 else 1.0 - r)


def sway_moves(sway, start, condition):
    """Kodi's animations of a moving object `start` along its way: to and fro, and, added to it, from where
    it was to the way's start, at the same pace: it so goes on from where it stood."""
    moves = [("conditional", "effect=slide start=0,0 end=%d,0 time=%d tween=sine easing=inout condition=%s "
              "pulse=true reversible=false" % (sway, SWAY_MS, condition))]
    if start > 0.0:
        moves.append(("conditional", "effect=slide start=%.2f,0 end=0,0 time=%d tween=sine easing=inout "
                      "condition=%s reversible=false" % (start * sway, SWAY_MS, condition)))
    return moves


def sway_held(sway, part):
    """A moving object kept `part` along its way: "Animation" turned off."""
    return [("conditional", "effect=slide start=%.2f,0 end=%.2f,0 time=1 condition=true"
             % (part * sway, part * sway))]


# ---- Kodi's part ------------------------------------------------------------------------------------

def window(addon, kind, media=None, profile=None):
    """The window ("window", "scene" or "palette"), made and set to the settings, not shown yet: run() shows it."""
    import xbmc
    import xbmcgui
    import xbmcvfs

    layoutwindow.use_accent(addon)
    folder = media or os.path.join(addon.getAddonInfo("path"), "resources", "media")
    profile = profile or xbmcvfs.translatePath(addon.getAddonInfo("profile"))
    drawn = pick_room(addon)  # the room drawn, as the settings keep it; "Apparence de la scène" shows each
    framed = pick_frame(addon)  # and its frame; "Apparence de la scène" shows both
    # "tall" in "wide" with « Height alignée » (scene.room_tall()), as the speakers' settings have it
    scene.use_room(drawn, framed, scene.room_tall(Layout.of(addon).pairs))
    say = sayer(addon)  # the add-on's language (« Language »)

    def log(text):
        xbmc.log("[%s] %s" % (addon.getAddonInfo("id"), text), xbmc.LOGINFO)

    class Window(xbmcgui.WindowDialog):
        def __init__(self):
            super().__init__()  # drawn on 1280 x 720, whatever the screen
            self.paints = _Paints(profile)
            if kind == "scene":
                self.choice = SceneChoice.read(addon)
                layout = Layout.of(addon)
                look = "solid" if addon.getSettingInt("cubes") == 1 else "glass"
                plan = _ColourPlan(say, _SceneWords(say))
                self.buttons = ("demo", "cancel", "save")
                room = all_rooms(scene_room(layout, look, addon.getSettingBool("speaker_lines"), addon.getSettingBool("sub_wave")), folder, drawn,
                                 framed)
                self.specs = plan.build(32320, room, scene_bar(self.paints), self.buttons, self.choice)
            elif kind == "window":
                self.choice = WindowChoice.read(addon)
                layout = Layout.of(addon)
                look = "solid" if addon.getSettingInt("cubes") == 1 else "glass"
                plan = _ColourPlan(say, _WindowWords(say))
                self.buttons = ("cancel", "save")
                room = window_room(self.choice, layout, look, addon.getSettingBool("speaker_lines"), say, addon.getSettingBool("sub_wave"),
                                   scene.logo_width(os.path.join(folder, "logo_dolby_atmos.png"), HEAD_LOGO[3]))
                self.specs = plan.build(32089, in_room(room, drawn, folder), None, self.buttons, self.choice)
            else:
                self.choice = HeatChoice.read(addon)
                plan = _ColourPlan(say, _HeatWords(say))
                self.buttons = ("demo", "cancel", "save")
                self.specs = plan.build(32300, in_room(heat_room(folder), drawn, folder), heat_bar(self.paints),
                                        self.buttons, self.choice)
            self.paged = plan.paged
            self.focus = ("row", 0)
            self.button = "save"  # the button last on: the remote comes back to it from the rows
            self.saved = False
            self.home = xbmcgui.Window(HOME)
            self.shown = None
            # The rooms of "Apparence de la scène" in the frame chosen; another moves them (update())
            self.framed = [spec for spec in self.specs if getattr(spec, "framed", None)]
            self.frame = getattr(self.choice, "frame", None)
            for spec in self.framed:
                spec.box, spec.file = spec.framed[self.frame]
            seen = tokens(self.choice, self.focus, self.paged)
            controls = []
            for spec in self.specs:
                if spec.kind == "image":
                    if hasattr(spec, "tint"):
                        spec.colour = spec.tint(self.choice)
                    path = os.path.join(folder, spec.file) if spec.file else ""
                    if hasattr(spec, "source"):
                        spec.file = spec.source(self.choice) if spec.token in seen else ""
                        path = spec.file
                    spec.control = xbmcgui.ControlImage(*spec.box, path, colorDiffuse=spec.colour)
                else:
                    spec.said = spec.say(self.choice) if callable(spec.say) else spec.say
                    spec.control = xbmcgui.ControlLabel(*spec.box, spec.said, font=spec.font,
                                                        textColor=spec.colour, alignment=spec.align)
                controls.append(spec.control)
            self.addControls(controls)  # all at once: one call
            # The objects that move, to and fro, once "Animation" is on; where they are when it is off.
            self.swaying = [spec for spec in self.specs if getattr(spec, "sway", 0)]
            self.sway_at = self.sway_from = 0.0  # how far along their way they are, then were
            self.swaying_since = None  # since when they move
            for spec in self.specs:
                if spec.token:  # only once it is in the window: Kodi forgets it before
                    spec.control.setVisibleCondition(CONDITION % spec.token)
            for spec in self.swaying:
                spec.control.setAnimations(sway_moves(spec.sway, 0.0, CONDITION % "dmon"))
            for spec in self.specs:
                self.tilt(spec)
            self.live = None
            pictures = {spec.live: spec.control for spec in self.specs if getattr(spec, "live", None)}
            if pictures:
                from showcase import LivePreview

                self.live = LivePreview(folder, self.choice.room,
                                        lambda look, name: pictures[look].setImage(name, False), log)
            self.update()

        def update(self):
            """Show what goes with the values and the row chosen: the texts and colours that changed, then
            all at once."""
            if isinstance(self.choice, WindowChoice):
                self.place()
            if self.framed and self.choice.frame != self.frame:
                self.reframe()
            seen = tokens(self.choice, self.focus, self.paged)
            for spec in self.specs:
                if spec.token is not None and spec.token not in seen:
                    continue
                if spec.kind == "label":
                    if callable(spec.say):
                        text = spec.say(self.choice)
                        if text != spec.said:
                            spec.control.setLabel(text)
                            spec.said = text
                    continue
                if hasattr(spec, "tint"):
                    colour = spec.tint(self.choice)
                    if colour != spec.colour:
                        spec.control.setColorDiffuse(colour)
                        spec.colour = colour
                if hasattr(spec, "source"):
                    path = spec.source(self.choice)
                    if path != spec.file:
                        spec.control.setImage(path, False)
                        spec.file = path
            shown = "".join("_%s_" % token for token in sorted(seen))
            if shown != self.shown:
                self.home.setProperty(PROPERTY, shown)
                self.shown = shown
            if self.live:
                self.live.show(self.choice.look(), self.choice.colours(), self.choice.demo)

        def hold(self):
            """"Animation" turned off, before Kodi is told: each moving object stays where it is."""
            if self.swaying_since is None:
                return
            self.sway_at = sway_part(time.monotonic() - self.swaying_since, self.sway_from)
            self.swaying_since = None
            for spec in self.swaying:  # in place of its moves, at once: never a picture without either
                spec.control.setAnimations(sway_held(spec.sway, self.sway_at))

        def swing(self):
            """"Animation" turned on, once Kodi is told: each moving object goes on from where it is."""
            self.sway_from = self.sway_at
            for spec in self.swaying:
                spec.control.setAnimations(sway_moves(spec.sway, self.sway_from, CONDITION % "dmon"))
            self.swaying_since = time.monotonic()

        def reframe(self):
            """The rooms of "Apparence de la scène" in the frame now chosen: each picture where it goes in
            it and as it is drawn there, seen from the frame's own camera (in_frames())."""
            self.frame = self.choice.frame
            for spec in self.framed:
                box, file = spec.framed[self.frame]
                if box != spec.box:
                    spec.control.setPosition(box[0], box[1])
                    spec.control.setWidth(box[2])
                    spec.control.setHeight(box[3])
                    spec.box = box
                if file != spec.file:
                    spec.control.setImage(os.path.join(folder, file), False)
                    spec.file = file

        @staticmethod
        def tilt(spec):
            """The logo on the picture surface, tilted with its top edge (on the TV a negative angle goes down toward the right), about its own
            middle as it is now: Kodi keeps the middle "auto" had when it was given, so it is given again whenever
            the logo moves."""
            if getattr(spec, "turn", 0):
                x, y, wide_, high = spec.box
                spec.control.setAnimations([("conditional", "effect=rotate start=%g end=%g center=%d,%d time=0 "
                                             "condition=true" % (-spec.turn, -spec.turn, x + wide_ // 2, y + high // 2))])

        def place(self):
            """The 3D view of "Apparence de la fenêtre" where it now goes, as big as it now is: what moved."""
            left, top, k = self.choice.placement()
            for spec in self.specs:
                rel = getattr(spec, "rel", None)
                if rel is not None:
                    box = _pixels(left + rel[0] * k, top + rel[1] * k, rel[2] * k, rel[3] * k, spec.stem)
                    if box != spec.box:
                        spec.control.setPosition(box[0], box[1])
                        spec.control.setWidth(box[2])
                        spec.control.setHeight(box[3])
                        spec.box = box
                        self.tilt(spec)
                elif getattr(spec, "words", None) is not None:
                    x0 = _px(left + spec.words * k)
                    y0 = int(round(words_middle(top, k) / SKIN - spec.box[3] / 2.0))
                    if (x0, y0) != tuple(spec.box[:2]):
                        spec.control.setPosition(x0, y0)
                        spec.box = (x0, y0) + tuple(spec.box[2:])

        def onAction(self, action):
            code = action.getId()
            if code in BACK_ACTIONS:
                self.close()
                return
            rows = self.choice.rows()
            where, at = self.focus
            turned = None  # "Animation" turned on (True) or off
            if where == "row":
                if code == ACTION_UP:  # from the first row, round to the button last on
                    where, at = ("row", at - 1) if at > 0 else ("button", self.button)
                elif code == ACTION_DOWN:
                    where, at = ("row", at + 1) if at + 1 < len(rows) else ("button", self.button)
                elif code in (ACTION_LEFT, ACTION_RIGHT, ACTION_SELECT):
                    self.choice.step(rows[at], -1 if code == ACTION_LEFT else 1)
                    at = min(at, len(self.choice.rows()) - 1)
                else:
                    return
            else:
                if code == ACTION_UP:
                    where, at = "row", len(rows) - 1
                elif code == ACTION_DOWN:
                    where, at = "row", 0
                elif code in (ACTION_LEFT, ACTION_RIGHT):
                    k = self.buttons.index(at) + (-1 if code == ACTION_LEFT else 1)
                    at = self.buttons[min(len(self.buttons) - 1, max(0, k))]
                elif code == ACTION_SELECT and at == "demo":
                    self.choice.demo = turned = not self.choice.demo
                    if not turned:
                        self.hold()
                elif code == ACTION_SELECT:
                    self.saved = at == "save"
                    self.close()
                    return
                else:
                    return
            self.focus = (where, at)
            if where == "button":
                self.button = at
            if where == "row" and hasattr(self.choice, "chosen"):
                self.choice.chosen(self.choice.rows()[at])
            self.update()
            if turned and self.swaying:
                self.swing()

        def onControl(self, control):
            pass

    return Window()


def save(addon, before, after):
    """Write the settings that changed: the service then makes its room again by itself."""
    for name, (kind, value) in after.items():
        if before.get(name, (None, None))[1] != value:
            getattr(addon, "setSetting" + kind)(name, value)


def run(addon, kind):
    """A settings' button: the window, then the settings written if Enregistrer was pressed."""
    import xbmcgui

    shown = window(addon, kind)
    before = shown.choice.settings()
    try:
        shown.doModal()
        if shown.saved:
            save(addon, before, shown.choice.settings())
    finally:
        if shown.live:
            shown.live.close()
        xbmcgui.Window(HOME).clearProperty(PROPERTY)
        shown.paints.clear()
        del shown
