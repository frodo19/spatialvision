"""The appearance windows: "Apparence de la fenêtre" (where the 3D view is on the screen, how big, its
background, its corners, its header), "Apparence de la scène" (the colours of the objects and of the
speakers, the lines below the objects, the objects alone, the seat), "Apparence de la heatmap" (its
style for each sound, its colours) and "Apparence de la vue binaurale" (what the channels look like, from
where the listener is seen, how opaque), chosen with the remote while the left shows them as the 3D view will.
RunScript(service.spatialvision,window), (...,scene), (...,palette) and (...,binaural): run(addon, kind).

Made as the speaker layout window is (layoutwindow.py), with its geometry, its fonts and its pictures. Its
column has places for ten rows, each given the row that is there now: their words are set when they
change, a call each, and which row is chosen, and all that is seen, is one window property. Colours are
set on the pictures that have them, a call each, when they change. The heat map and the binaural view are
live: a scene made up for them, made as the film's is, in another process (showcase.py), its pictures shown as they come.

The values themselves (WindowChoice, SceneChoice, HeatChoice, BinauralChoice) need no Kodi, for the tests on a PC.
"""

import copy
import math
import os
import re
import struct
import threading
import time
import zlib

import colours
import dome
import heat
import infosheet
import layoutwindow  # its ACCENT and ON_DIM as « Couleur d'accentuation » has them, read when drawn
import scene
import swell
from heat import palette as heat_palette
from words import LANGUAGES, chosen, percent, sayer
from layoutwindow import (
    ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT, ACTION_SELECT, ACTION_UP, BACK, BACK_ACTIONS, BUTTON_EDGE,
    BUTTON_FILL, BUTTONS, CEILING, CENTRE, CHIP_MIDDLE, DIM, EDGE, GREY, HOME, KEEP, LEFT, PANEL,
    PANEL_FILL, RIGHT, ROOM_AREA, ROW_GAP, ROW_H, ROW_LINE, ROW_MIDDLE, SEAT_UNDER, SEAT_WORD, SKIN, SOFT, TEXT, TEXT_X,
    TOP_PAD, UNDER_MIDDLE, WHITE,
    _argb, _baseline, _Plan, _px, page_ends, page_tokens, room_box, wide,
)
from scene import (
    BALL, BALL_EDGE, CUBE_PICTURE, CUBES, DRIVER_PICTURE, EAR, FRAMES, LOUDNESS_MADE, PANEL_H, PANEL_W, ROOMS, SEAT_KINDS, REST, REST_EDGES, SEATS, SHADOW_LIGHT, SILENT_DB, STAND_WIDTH, STANDS, STEM_LIGHT, VIEWS, Layout,
    behind_seat, corner_at, edge_of, lifted, logo_inside, near_foot, project, surface,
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


def pick_view(addon):
    """« Vue » as the settings keep it (scene.VIEWS), the default one for a value past them."""
    number = addon.getSettingInt("room_view")
    return VIEWS[number] if 0 <= number < len(VIEWS) else VIEWS[0]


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
                 screen_opacity=100, room="classic", frame=FRAMES[0], stands=STANDS[0], view=VIEWS[0], always=False,
                 sizes=True):
        self.room = room if room in ROOMS else ROOMS[0]  # how the room is drawn (scene.ROOMS)
        self.frame = frame if frame in FRAMES else FRAMES[0]  # and its walls (scene.FRAMES)
        self.stands = stands if stands in STANDS else STANDS[0]  # « Pieds des enceintes », in the high room
        self.view = view if view in VIEWS else VIEWS[0]  # « Vue »: from where the room is seen
        self.section = "objects"
        self.ball_custom, self.balls = bool(ball_custom), tuple(balls)
        self.marks = marks if marks in MARKS else "moving"
        self.sizes = bool(sizes)  # « Taille des objets »: a globe around a sound that grows
        self.speaker_custom, self.speakers = bool(speaker_custom), tuple(speakers)
        self.alone = bool(alone)
        self.always = bool(always)  # « Enceintes au repos »: the speakers seen with nothing to play too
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
                   room=pick_room(addon), frame=pick_frame(addon), stands=pick_stands(addon), view=pick_view(addon),
                   always=addon.getSettingBool("speakers_always"), sizes=addon.getSettingBool("object_sizes"))

    def settings(self):
        """{setting: (type, value)} as the add-on keeps them."""
        return {
            "ball_colours": ("String", colours.ball_written(self.ball_custom, self.balls)),
            "object_marks": ("Int", MARKS.index(self.marks)), "object_sizes": ("Bool", self.sizes),
            "speaker_colours": ("String", colours.speaker_written(self.speaker_custom, self.speakers)),
            "only_objects": ("Bool", self.alone), "speakers_always": ("Bool", self.always), "seat_opacity": ("Int", self.seat),
            "seat": ("Int", SEAT_KINDS.index(self.seat_kind)),
            "screen": ("Bool", self.screen), "screen_opacity": ("Int", self.screen_opacity),
            "room": ("Int", ROOMS.index(self.room)), "room_frame": ("Int", FRAMES.index(self.frame)),
            "speaker_stands": ("Int", STANDS.index(self.stands)), "room_view": ("Int", VIEWS.index(self.view)),
        }

    def rows(self):
        rows = ["room", "section"]  # the type of room first, whatever is customised below
        if self.section == "objects":
            rows.append("balls")
            if self.ball_custom:
                rows += ["ball_count"] + ["ball%d" % n for n in range(1, len(self.balls) + 1)]
            rows += ["marks", "sizes"]
        elif self.section == "speakers":
            rows.append("speakers")
            if self.speaker_custom:
                rows += ["speaker_count"] + ["speaker%d" % n for n in range(1, len(self.speakers) + 1)]
            rows += ["silent", "alone"]
        else:  # "Pièce": from where it is seen, then its frame (nine rows at most, all there)
            rows += ["view", "frame"]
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
        elif row == "view":
            self.view = _next(VIEWS, self.view, way)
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
        elif row == "sizes":
            self.sizes = not self.sizes
        elif row == "speakers":
            self.speaker_custom = not self.speaker_custom
        elif row == "speaker_count":
            self.speakers = _count(self.speakers, _next(range(2, 5), len(self.speakers), way), colours.SPEAKER_FIRST)
        elif row.startswith("speaker"):
            self.speakers = _turn(self.speakers, int(row[7:]) - 1, way)
        elif row == "silent":
            self.always = not self.always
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
        return {"room": (ROOMS_SHOWN, self.room), "view": (VIEWS, self.view), "frame": (FRAMES, self.frame), "stands": (STANDS, self.stands),
                "section": (SECTIONS, self.section),
                "balls": ((False, True), self.ball_custom), "ball_count": (range(1, 5), len(self.balls)),
                "marks": (MARKS_SHOWN, self.marks), "sizes": ((True, False), self.sizes), "speakers": ((False, True), self.speaker_custom),
                "speaker_count": (range(2, 5), len(self.speakers)), "alone": ((False, True), self.alone),
                "silent": ((False, True), self.always),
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

    def live(self):
        """What its live picture is told (showcase.Show)."""
        return {"look": self.look(), "colours": self.colours(), "moving": self.demo}

    def colours(self):
        """The palette as heat.palette() takes it: a name, or ["custom", its colours]."""
        return ["custom", list(self.custom)] if self.palette == "custom" else self.palette

    def stops(self):
        return heat_palette(self.colours())


CORNERS = ("bottomright", "bottomleft", "topright", "topleft")  # the setting corner, as viewer.py reads it
SIZES = tuple(range(60, 201, 10))  # the setting size, in %
OPACITIES = tuple(range(0, 101, 5))  # the setting opacity, in %


def _slide(steps, current, way):
    """A slider's step next to the one nearest `current`: it stops at both ends."""
    at = min(range(len(steps)), key=lambda k: abs(steps[k] - current)) + way
    return steps[min(len(steps) - 1, max(0, at))]


# The sections of the binaural view's window: the view, then what has colours of its own (colours.LAYERS), the headphones last
LAYERS = ("view",) + tuple(colours.LAYERS)


def _layer(row):
    """Which of colours.LAYERS that row chooses the colours of, or None."""
    return next((name for name in colours.LAYERS if row.startswith(name)), None)


class BinauralChoice:
    """What "Apparence de la vue binaurale" shows and saves: what the channels look like (dome.LOOKS), from where the
    listener is seen (dome.VIEWS) and how opaque, with headphones or not; the colours of each layer (`own`: colours.LAYERS), which are
    the speakers' (`speakers`: their stops), but up high, unless one's own are wanted; and with which sound it is shown (`preview`)."""

    seat_kind = "none"  # there is no seat

    def __init__(self, look=dome.LOOKS_SHOWN[0], view=dome.VIEWS[0], listener=100, headphones=True, own=None, speakers=LOUDNESS_MADE):
        self.section = "view"
        self.look = look if look in dome.LOOKS else dome.LOOKS_SHOWN[0]
        self.view = view if view in dome.VIEWS else dome.VIEWS[0]
        self.listener = _slide(OPACITIES, listener, 0)
        self.headphones, self.speakers = bool(headphones), speakers
        self.own = own or {name: (False, first) for name, (_, first, _) in colours.LAYERS.items()}  # layer_setting() of each
        self.preview = "flat"
        self.demo = False  # the preview still, or moving (the button "Animation"): not kept
        self.drawn = set()  # the views whose live picture has come, the listener in it

    @classmethod
    def read(cls, addon):
        look, view = addon.getSettingInt("binaural_look"), addon.getSettingInt("binaural_view")
        return cls(dome.LOOKS[look] if 0 <= look < len(dome.LOOKS) else dome.LOOKS_SHOWN[0],
                   dome.VIEWS[view] if 0 <= view < len(dome.VIEWS) else dome.VIEWS[0], addon.getSettingInt("binaural_listener"),
                   addon.getSettingBool("binaural_headphones"), {name: colours.layer_setting(addon, name) for name in colours.LAYERS},
                   colours.loudness(*colours.speaker_setting(addon.getSettingString("speaker_colours")), stops=LOUDNESS_MADE))

    def settings(self):
        return {"binaural_look": ("Int", dome.LOOKS.index(self.look)), "binaural_view": ("Int", dome.VIEWS.index(self.view)),
                "binaural_listener": ("Int", self.listener), "binaural_headphones": ("Bool", self.headphones),
                **{key: ("String", colours.speaker_written(*self.own[name])) for name, (key, _, _) in colours.LAYERS.items()}}

    def rows(self):
        if self.section == "view":
            return ["section", "look", "view", "listener", "preview"]
        name, (custom, chosen) = self.section, self.own[self.section]
        rows = ["section"] + ["headphones"] * (name == "phones")
        if name == "phones" and not self.headphones:  # « Masqué »: nothing to light
            return rows
        rows.append(name)
        if custom:
            rows += [name + "_count"] + ["%s%d" % (name, n) for n in range(1, len(chosen) + 1)]
        return rows

    def chosen(self, row):
        """The row the remote is on: that of the channels shows a sound that has some, and « Aperçu » says so."""
        if row == "look":
            self.preview = "flat"

    def step(self, row, way):
        if row == "section":
            self.section = _next(LAYERS, self.section, way)
        elif row == "headphones":
            self.headphones = not self.headphones
        elif _layer(row):
            name = _layer(row)
            (custom, chosen), (_, first, least) = self.own[name], colours.LAYERS[name]
            self.own[name] = (not custom, chosen) if row == name else (custom, _turn(chosen, int(row[-1]) - 1, way) if _chipped(row)
                                                                      else _count(chosen, _next(range(least, 5), len(chosen), way), first))
        elif row == "look":
            self.look, self.preview = _next(dome.LOOKS_SHOWN, self.look, way), "flat"
        elif row == "view":
            self.view = _next(dome.VIEWS, self.view, way)
        elif row == "listener":
            self.listener = _slide(OPACITIES, self.listener, way)
        elif row == "preview":
            self.preview = _next(PREVIEWS, self.preview, way)

    def options(self, row):
        found = {"section": (LAYERS, self.section), "look": (dome.LOOKS_SHOWN, self.look), "view": (dome.VIEWS, self.view),
                 "headphones": ((True, False), self.headphones), "preview": (PREVIEWS, self.preview)}
        for name, (_, _, least) in colours.LAYERS.items():
            found[name], found[name + "_count"] = ((False, True), self.own[name][0]), (range(least, 5), len(self.own[name][1]))
        return found.get(row)

    def coloured(self):
        """Whether its section is one of colours, seen under the room."""
        return self.section in colours.LAYERS and self.section in self.rows()

    def layers(self):
        """The colours of all, as colours.layers() has them."""
        return colours.layers(self.own, self.speakers, LOUDNESS_MADE)

    def bar(self):
        """The colours under the room, from the quietest sound to the loudest: those of the layer whose section it is."""
        return [stop[-1] for stop in self.layers()[self.section if self.coloured() else LAYERS[1]][-4:]]

    def live(self):
        """What its live picture is told (showcase.DomeShow): while a layer's colours are chosen, a sound that has it."""
        return {"dome": self.view, "look": self.look, "listener": self.listener / 100.0, "headphones": self.headphones, "layers": self.layers(),
                "sound": "whole" if self.preview == "objects" and self.section == "view" else "tall", "moving": self.demo}


LOGOS = ("top", "inside", "none")  # « Logo du format »: at the top, on the picture surface, or not there


class WindowChoice:
    """What "Apparence de la fenêtre" shows and saves: in which corner of the screen the 3D view is, how
    big, its room against the picture's side or not (« Contre le bord »), how opaque its background, the room itself
    and its lines are, its corners, where the logo is, and the channels of a film without objects beside it
    ("5.1", « Disposition des canaux »). The room in it is as "Apparence de la scène" keeps it (`scene`). How
    many objects there are is shown on the web page alone, which has that setting. And how opaque the ground of
    « Infos de lecture » is, shown in place of the 3D view while its row is chosen."""

    def __init__(self, corner="bottomright", size=100, opacity=90, rounded=False, logo="top", scene=None,
                 room_opacity=0, channels=True, edge=False, grid_opacity=100, infos_opacity=90,
                 logo_opacity=100, channels_opacity=100):
        self.corner = corner if corner in CORNERS else CORNERS[0]
        self.size = _slide(SIZES, size, 0)
        self.edge = bool(edge)
        self.opacity = _slide(OPACITIES, opacity, 0)
        self.room_opacity = _slide(OPACITIES, room_opacity, 0)
        self.grid_opacity = _slide(OPACITIES, grid_opacity, 0)
        self.infos_opacity = _slide(OPACITIES, infos_opacity, 0)
        self.logo_opacity = _slide(OPACITIES, logo_opacity, 0)  # the format's logo (« Logo opacity »)
        self.channels_opacity = _slide(OPACITIES, channels_opacity, 0)  # the channels beside it (« Channels opacity »)
        self.rounded, self.channels = bool(rounded), bool(channels)
        self.logo = logo if logo in LOGOS else LOGOS[0]
        self.scene = scene or SceneChoice()
        self.demo = False  # nothing moves here

    @classmethod
    def read(cls, addon):
        corner = addon.getSettingInt("corner")
        logo = "none" if not addon.getSettingBool("logo") else "inside" if addon.getSettingBool("logo_inside") else "top"
        return cls(CORNERS[corner] if 0 <= corner < len(CORNERS) else CORNERS[0], addon.getSettingInt("size"),
                   addon.getSettingInt("opacity"), addon.getSettingBool("rounded"), logo,
                   SceneChoice.read(addon), addon.getSettingInt("room_opacity"), addon.getSettingBool("channels"),
                   addon.getSettingBool("room_edge"), addon.getSettingInt("grid_opacity"), addon.getSettingInt("infos_opacity"),
                   addon.getSettingInt("logo_opacity"), addon.getSettingInt("channels_opacity"))

    def settings(self):
        kept = {"corner": ("Int", CORNERS.index(self.corner)), "size": ("Int", self.size), "room_edge": ("Bool", self.edge),
                "opacity": ("Int", self.opacity), "room_opacity": ("Int", self.room_opacity),
                "grid_opacity": ("Int", self.grid_opacity), "rounded": ("Bool", self.rounded),
                "logo": ("Bool", self.logo != "none"), "channels": ("Bool", self.channels), "infos_opacity": ("Int", self.infos_opacity),
                "logo_opacity": ("Int", self.logo_opacity), "channels_opacity": ("Int", self.channels_opacity)}
        if self.logo != "none":  # without it, where it was stays
            kept["logo_inside"] = ("Bool", self.logo == "inside")
        return kept

    def rows(self):
        return ["corner", "size", "edge", "opacity", "room_opacity", "grid_opacity", "rounded", "logo", "logo_opacity", "channels", "channels_opacity", "infos_opacity"]

    def step(self, row, way):
        if row == "corner":
            self.corner = _next(CORNERS, self.corner, way)
        elif row == "size":
            self.size = _slide(SIZES, self.size, way)
        elif row in ("opacity", "room_opacity", "grid_opacity", "infos_opacity", "logo_opacity", "channels_opacity"):
            setattr(self, row, _slide(OPACITIES, getattr(self, row), way))
        elif row == "logo":
            self.logo = _next(LOGOS, self.logo, way)
        elif row in ("rounded", "channels", "edge"):
            setattr(self, row, not getattr(self, row))

    def options(self, row):
        return {"corner": (CORNERS, self.corner), "rounded": ((False, True), self.rounded), "edge": ((False, True), self.edge),
                "logo": (LOGOS, self.logo), "channels": ((False, True), self.channels)}.get(row)

    @property
    def seat_kind(self):
        return self.scene.seat_kind

    def placement(self):
        """Where the 3D view is on the screen drawn in the window: (its left, its top, window pixels for each
        of its own), as panel.py puts it on a 1080p screen."""
        x, y, wide_ = SCREEN
        f, s = wide_ / 1920.0, self.size / 100.0
        blank = self.blank()[0]
        left = VIEW_MARGIN - blank if "left" in self.corner else 1920 - PANEL_W * s - VIEW_MARGIN + blank
        top = VIEW_MARGIN if "top" in self.corner else 1080 - PANEL_H * s - VIEW_MARGIN
        return x + left * f, y + top * f, s * f

    def blank(self):
        """« Contre le bord »: how far the 3D view goes past its margin, and how much of its background is left
        out there, in 1080p pixels (scene.edge_of())."""
        return edge_of(self.corner, self.size / 100.0, 1.0) if self.edge else (0, 0)

    def ground(self):
        """Where its background is in it: (left, top, width, height) in its own pixels."""
        cut = self.blank()[1] / (self.size / 100.0)
        return (cut if "left" in self.corner else 0.0, 0.0, PANEL_W - cut, PANEL_H)

    def logo_at(self):
        """Where the logo is: "top", "inside", or None. Seen from its side or from above, the picture surface has none."""
        return None if self.logo == "none" else "inside" if self.logo == "inside" and surface() else "top"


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
    return re.match(r"(ball|speaker|colour|base|height|bass|phones)\d$", row) is not None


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
        if row == "view":
            k = VIEWS.index(c.view)
            return say(32535), say(32535 + k if k else 32322), say(32539 + k), None
        if row == "frame":
            k = FRAMES.index(c.frame)
            return say(32413), say(32414 + k), say(32419 + k), None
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
        if row == "sizes":  # Fixe, Dynamique
            return say(32598), say(32601 if c.sizes else 32600), say(32603 if c.sizes else 32602), None
        if row == "speakers":
            return say(32367), say(32018 if c.speaker_custom else 32322), say(32309 if c.speaker_custom else 32368), None
        if row == "speaker_count":
            return say(32302), str(len(c.speakers)), say(32310), None
        if row.startswith("speaker"):
            k, n = int(row[7:]), len(c.speakers)
            number = c.speakers[k - 1]
            return (_fill(say(32303), k), say(colours.NAMES + number), say(_which(k, n, 32311, 32312, 32313)),
                    colours.CHOICES[number])
        if row == "silent":  # Masquées, Affichées
            return say(32558), say(32561 if c.always else 32560), say(32563 if c.always else 32562), None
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


class _BinauralWords:
    SECTION = {"view": (32535, 32789), "base": (32787, 32790), "height": (32788, 32791), "bass": (32797, 32798), "phones": (32796, 32799)}
    VIEW = {"centre": (32580, 32582), "side": (32581, 32583), "front": (32536, 32781), "top": (32537, 32782), "profile": (32538, 32783)}

    def __init__(self, say):
        self.say = say

    def row(self, c, row):
        say = self.say
        if row == "section":
            return say(32360), *map(say, self.SECTION[c.section]), None
        if row == "headphones":
            return say(32796), say(32386 if c.headphones else 32387), say(32800 if c.headphones else 32801), None
        layer = _layer(row)
        if layer:  # as the speakers' colours, in "Apparence de la scène"
            custom, chosen = c.own[layer]
            n = len(chosen)
            if row == layer:
                return say(32367), say(32018 if custom else 32322), say(32309 if custom else 32793 if row == "height" else 32792), None
            if not _chipped(row):
                return say(32302), str(n), say(32803 if n == 1 else 32310), None
            k = int(row[-1])
            return (_fill(say(32303), k), say(colours.NAMES + chosen[k - 1]), say(32802 if n == 1 else _which(k, n, 32311, 32312, 32313)),
                    colours.CHOICES[chosen[k - 1]])
        if row == "look":
            k = dome.LOOKS.index(c.look)
            return say(32570), say(32572 + k), say(32575 + k), None
        if row == "view":
            return say(32578), *map(say, self.VIEW[c.view]), None
        if row == "listener":
            return say(32584), percent(say, c.listener), say(32588), None
        if c.preview == "objects":
            return say(32304), say(32305), say(32589), None
        return say(32304), say(32306), _fill(say(32314), say(32572 + dome.LOOKS.index(c.look))), None

    def ends(self, c):
        return (self.say(32334), self.say(32335)) if c.coloured() else None


class _WindowWords:
    CORNER = {"bottomright": 32003, "bottomleft": 32004, "topright": 32005, "topleft": 32006}
    LOGO = {"top": (32549, 32393), "inside": (32550, 32551), "none": (32387, 32393)}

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
        if row == "edge":
            return say(32544), say(32438 if c.edge else 32546), say(32548 if c.edge else 32547), None
        if row == "grid_opacity":
            return say(32553), percent(say, c.grid_opacity), say(32555), None
        if row == "logo_opacity":
            return say(32963), percent(say, c.logo_opacity), say(32964), None
        if row == "channels_opacity":
            return say(32965), percent(say, c.channels_opacity), say(32966), None
        if row == "infos_opacity":
            return say(32804), percent(say, c.infos_opacity), say(32805), None
        if row == "rounded":
            return say(32383), say(32384 if c.rounded else 32385), say(32391 if c.rounded else 32392), None
        if row == "channels":
            return say(32048), say(32386 if c.channels else 32387), say(32440), None
        word, under = self.LOGO[c.logo]
        return say(32046), say(word), say(under), None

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
        return self.keep(key, png(*make())) if path is None else path

    def keep(self, key, data):
        """The PNG `data`, under a name of its own."""
        self.number += 1
        path = os.path.join(self.folder, "colours-%x-%d.png" % (self.opened, self.number))
        try:
            with open(path, "wb") as file:
                file.write(data)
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
SLOTS = 10  # rows at the most
BAR = (330, 880, 1000, 14)  # the colours' bar under the room: from, to, its middle, how high
# The objects of the scene's room: where, and those that move (they have a line with "moving").
OBJECTS = ((-0.62, 0.55, 0.0), (0.5, 0.62, 0.3), (-0.2, 0.2, 0.55), (0.6, -0.1, 0.8), (-0.58, -0.45, 1.0),
           (0.18, -0.6, 0.4))
MOVING = (2, 3, 4)
SWAY = 26  # window pixels a moving object goes to and fro
GLOBE, GLOBE_WIDE = 0, 0.8  # the one a globe is around (« Taille des objets »), and how far its sound is spread
SHRUNK = 0.45  # how large that is at the least, moving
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
        """A live picture (showcase.py), given each one as it comes."""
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
        for k in range(SLOTS):
            y = py + TOP_PAD + k * ROW_H
            middle = y + ROW_MIDDLE
            self.rounded((px + 14, y, pw - 28, ROW_H - ROW_GAP), 14, layoutwindow.ACCENT, 0.95, "hl%d" % k)
            if k:
                self.thin(px + 30, px + pw - 30, y - 3, ROW_LINE, "sp%d" % k)
            self.label(TEXT_X, middle, 420, "row", TEXT, LEFT, lambda c, k=k: self.part(c, k, 0), "slot%d" % k)
            for colour, token in ((DIM, "off%d" % k), (layoutwindow.ON_DIM, "on%d" % k)):
                self.label(TEXT_X, y + UNDER_MIDDLE, px + pw - 14 - TEXT_X, "under", colour, LEFT,
                           lambda c, k=k: self.part(c, k, 2), token)
            # A value right-aligned; a colour's, after its square.
            self.label(KEEP, middle, 360, "row", SOFT, RIGHT, lambda c, k=k: self.part(c, k, 1), "roff%d" % k)
            self.label(KEEP, middle, 380, "row", WHITE, RIGHT, lambda c, k=k: "[B]‹[/B]  " + self.part(c, k, 1),
                       "ron%d" % k)
            x = self.colour_x
            self.tinted("lw_chip.png", (x - 34, y + CHIP_MIDDLE - 11, 22, 22),
                        lambda c, k=k: _argb(self.part(c, k, 3) or WHITE), "chip%d" % k)
            for colour, token in ((SOFT, "loff%d" % k), (WHITE, "lon%d" % k)):
                self.label(x, middle, EDGE - 14 - x, "row", colour, LEFT, lambda c, k=k: self.part(c, k, 1), token)
            self.label(x - 48, middle, 40, "row", WHITE, RIGHT, "[B]‹[/B]", "lon%d" % k)
            self.label(EDGE, middle, 40, "row", WHITE, RIGHT, "[B]›[/B]", "on%d" % k)
            # The squares of each row of a few values that may be there, where each has them
            for row in sorted(places.get(k, ())):
                if row in ends:
                    self.paged[k, row] = len(self.said(choice, row)[1])
                    self.pages(ends[row], y, self.paged[k, row], _page_token(k, row))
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


_BOXES = {}  # _box(), once worked out for a view


def _box():
    """Where the room is drawn in the view shown (scene.VIEW), as layoutwindow.room_box() has it for the default one:
    as big as fits in ROOM_AREA with what is in its corners, in every type of room and every frame."""
    if scene.VIEW == "default":
        return room_box()
    if scene.VIEW not in _BOXES:
        drawn = scene.ROOM, scene.FRAME, scene.TALL
        across, up = [], []
        half = CUBES["glass"][0]
        for name in ROOMS:
            for frame in FRAMES:
                scene.use_room(name, frame, False)
                across += scene.room_sides()
                wide_, deep, high = scene.room_box()
                up += [project(x * wide_, y * deep, z)[1] for x in (-1, 1) for y in (-1, 1) for z in (0.0, high)]
                up += [project(x * (1 + half), y * (1 + half), 0.0)[1] for x in (-1, 1) for y in (-1, 1)]
        scene.use_room(*drawn)
        x0, x1, y0, y1 = min(across), max(across), min(up), max(up)
        ax, ay, aw, ah = ROOM_AREA
        k = min(aw / (x1 - x0), ah / (y1 - y0))
        _BOXES[scene.VIEW] = (ax + (aw - (x1 - x0) * k) / 2.0 - x0 * k, ay + (ah - (y1 - y0) * k) / 2.0 - y0 * k, k)
    return _BOXES[scene.VIEW]


def _studio(plan):
    left, top, k = _box()
    box = (left, top, PANEL_W * k, PANEL_H * k)
    plan.image("studio.png", box)
    plan.tinted("screen.png", box, lambda c: _argb(WHITE, c.screen_opacity / 100.0), "scr")
    plan.image("lw_ceiling.png", box, WHITE, CEILING)
    return left, top, k


def _rgb(rgbs, part):
    return tuple(int(round(c)) for c in colours.blend(rgbs, part))


def globe_shown(cube, ball):
    """(its middle, how far it reaches) of the globe the window shows, as those of the 3D view are, in the room now drawn."""
    return swell.room_globe(OBJECTS[GLOBE], (0.0, 0.0, GLOBE_WIDE), cube, ball)


def globe_box(middle, reach):
    """(across, down, how wide) its picture is in the panel."""
    x, y, near = project(middle[0], middle[1] / scene._DEPTH, middle[2] / scene._HEIGHT)
    return x, y, near * 2.12 * reach * scene._FOCAL_MADE / scene._DISTANCE


AWAY = (-400, -400, 2, 2)  # where a picture not in this view is: off the screen
SIDE_SHADOW = 4.5  # a shadow on the floor, seen from the side: so many times as wide as high (else twice)
BASE = "base"  # in place of how opaque it is: a stand's base, that is all there


def scene_room(layout, look, lines, wave=True, seat="none"):
    """The room of "Apparence de la scène": the listener's speakers and subwoofers, the seat, objects up
    high and low; drawn in the order the 3D view draws them (overlay.py). `wave`: the subwoofers' rings on
    the floor (« Onde des caissons »), as the settings have it. `seat`: the one that is there, behind which some
    things are. In every view and with every seat the same pictures in the same order, those not
    seen AWAY: so that the window changes them in place (_Rooms)."""
    def room(plan):
        left, top, k = _studio(plan)
        side, above = scene.VIEW == "side", scene.VIEW == "top"
        half, ball = CUBES[look][0], CUBES[look][1]
        fit = half / CUBES["glass"][0]  # the subwoofers are drawn for the glass cubes' size

        def at(place, cube, grounded=False):
            across, up, near = project(*lifted(*place, cube, grounded))
            _, floor, _ = project(place[0], place[1], 0.0)
            return left + across * k, top + up * k, near, top + floor * k

        def centred(file, cx, cy, size, tint, token=None, sway=0, there=True):
            plan.tinted(file, (cx - size / 2, cy - size / 2, size, size) if there else AWAY, tint, token)
            plan.specs[-1].sway = sway

        bases = scene.bases_of(layout.places, STANDS[0])

        def marks(place, edge, tint, token, sway=0, stand=None, there=True, name=None):
            """What is on the floor below what is there, and the line up to it, that ends `edge` below its middle: two
            pictures. `stand`: which (STANDS), on its base; none, a line with a light on the floor. `name`: the speaker it
            is, whose light and base may have a picture of their own (in_room())."""
            _, up, near = project(*lifted(*place, half))
            fx, fy = scene.stand_foot(*place[:2], stand) if stand else scene.foot(*place[:2], bases)
            line, zoom = fy - up - near * edge, near * ball / BALL
            there = there and line > 1.0 and not above  # from above, a line is a dot: none
            if stand:
                file, (x, y, *size), light = "base_%s.png" % name if there else "white.png", scene.base_box(*place[:2]), BASE
            else:
                flat, (x, y, _) = 28 / SIDE_SHADOW if side else 14, project(*place[:2], 0.0)
                file, light = "shadow_%s.png" % name if name else "shadow.png", SHADOW_LIGHT
                x, y, size = x - 14 * zoom, y - flat / 2 * zoom, (28 * zoom, flat * zoom)
            laid = (left + x * k, top + y * k, size[0] * k, size[1] * k)
            wide = STAND_WIDTH * 28 * zoom * k if stand == "dark" else 2 * k
            stem = (left + fx * k - wide / 2, top + (fy - line) * k, wide, line * k)
            return ((file, laid if there else AWAY, tint(light), token, sway),
                    ("stand.png" if stand == "dark" else "white.png", stem if there else AWAY, tint(STEM_LIGHT), token, sway))

        def drawn(pieces):
            for file, box, tint, token, sway in pieces:
                plan.tinted(file, box, tint, token)
                plan.specs[-1].sway = sway

        # The lines and lights below the speakers up high, in grey, if the layout window wants them, and, in the high
        # room, the stands of those at ear height, up in the air there (« Pieds des enceintes »), on their bases:
        # light, as those above, token "stl"; dark, a thin bar, "std". Each is there twice: before the
        # seat, and after it; seen in one of the two (scene.behind_seat()).
        names = [name for name in layout.things if not name.startswith("S")]
        where = {name: layout.places[layout.things.index(name)] for name in names}
        # (marks() asks for the line's light, STEM_LIGHT, and for that of what is on the floor: SHADOW_LIGHT, or BASE)
        light = lambda alpha: (lambda c: _argb(*(scene.BASE_RIM["light"], 1.0) if alpha is BASE else (GREY, alpha)))  # noqa: E731
        dark = lambda alpha: (lambda c: _argb(scene.BASE_RIM["dark"] if alpha is BASE else WHITE, 1.0))  # noqa: E731
        # On the row « Enceintes au repos », two around the seat and the subwoofers have nothing to play: these are
        # lit ("spl") on any other row only, and in grey ("spr") or not there on that one, as it is chosen; nor are
        # their stands then ("stlq", "stdq").
        around = [name for name in names if where[name][2] <= EAR]
        quiet = sorted(around[-2:] if len(around) > 2 else around[-1:], key=lambda name: where[name][0])
        under, over = [], []
        # those up high first: a stand and its base are over the line and the light of one right above
        for name in sorted(names, key=lambda name: where[name][2] <= EAR):
            place = where[name]
            kinds = (((light, "spk", None),) * bool(lines) if place[2] > EAR
                     else ((light, "stl", "light"), (dark, "std", "dark")) * scene.FLOATING)
            for tint, token, stand in kinds:
                token += "q" * (name in quiet)
                for pieces, there in ((under, behind_seat(place, seat)), (over, not behind_seat(place, seat))):
                    pieces.append(marks(place, corner_at(place, half, *near_foot())[1], tint, token, stand=stand, there=there,
                                        name=name))
        # Those below the objects up high, in their colour.
        for n, place in enumerate(OBJECTS):
            if place[2] <= EAR and not scene.FLOATING:  # in the high room, each has its line
                continue
            tint = lambda alpha, z=place[2]: (lambda c: _argb(_rgb(c.ball_rgbs(), z), alpha))  # noqa: E731
            over.append(marks(place, BALL_EDGE * ball, tint, "mk%d" % n, SWAY if n in MOVING else 0))

        # The speakers, from the side the far ones first; what one shows of its back, of glass, behind the objects.
        level = {name: LEVELS[i % len(LEVELS)] for i, name in enumerate(names)}
        lit = lambda name: (lambda c, db=level[name]: _light(heard(c.loudness(), db)))  # noqa: E731
        back, front = "behind_%s.png", "glass_%s.png" if look == "glass" else "solid_%s.png"
        rest = lambda c: _argb(*REST[look])  # noqa: E731

        def cube(file, name, there=True):
            cx, cy, near, _ = at(where[name], half)
            if name in quiet and file is front:
                centred(file % name, cx, cy, near * CUBE_PICTURE * k, rest, "spr", there=there)
            centred(file % name, cx, cy, near * CUBE_PICTURE * k, lit(name), "spl" if name in quiet else "spk", there=there)

        # The quiet ones last, whatever the view: their pictures keep their place, and with it their token.
        order = [name for name in (sorted(names, key=lambda name: where[name][0]) if side else names)
                 if name not in quiet] + quiet
        # From the side, those beside the seat, beyond it, are behind it: drawn before it then.
        hidden = [name for name in names if where[name][0] < 0.0 and abs(where[name][1]) < 0.75 and where[name][2] <= EAR]
        beyond = set(hidden) if side and behind_seat((-1.0, 0.0, 0.0), seat) else set()

        drawn([shadow for shadow, _ in under] + [stem for _, stem in under])
        for file in ((back, front) if look == "glass" else (front,)):
            for name in hidden:
                cube(file, name, name in beyond)
        x, y, wide_ = globe_box(*globe_shown(half, ball))
        centred("globe_%s.png" % scene.VIEW if side or above else "globe.png", left + x * k, top + y * k, wide_ * k,
                lambda c: _argb(_rgb(c.ball_rgbs(), OBJECTS[GLOBE][2])), "glb")
        plan.specs[-1].grows = True
        _seats(plan, left, top, k)
        drawn([shadow for shadow, _ in over])
        # The subwoofers, of glass with glass cubes, their drivers (and glass edges) lit by the bass; on the
        # floor in every room.
        for number in layout.subs:
            name = layout.things[number]
            cx, cy, near, _ = at(layout.places[number], half, True)
            centred(("subglass_%s.png" if look == "glass" else "sub_%s.png") % name, cx, cy,
                    near * CUBE_PICTURE * fit * k, lambda c: "0xFFFFFFFF", "spb")
            centred(("bass_%s.png" if wave else "bass_nowave_%s.png") % name, cx, cy, near * DRIVER_PICTURE * fit * k,
                    lambda c: _light(heard(c.loudness(), BASS)), "spl")
            if look == "glass":  # its edges in grey, on the row « Enceintes au repos »
                centred("subedge_%s.png" % name, cx, cy, near * CUBE_PICTURE * fit * k,
                        lambda c: _argb(REST[look][0], REST_EDGES), "spr")
            # its edges lit as its driver, in the colour of how loud the bass is (of the solid box, those in front)
            centred(("subedge_%s.png" if look == "glass" else "subrim_%s.png") % name, cx, cy,
                    near * CUBE_PICTURE * fit * k, lambda c: _light(heard(c.loudness(), BASS)), "spl")
        drawn([stem for _, stem in over])
        for name in order if look == "glass" else ():
            cube(back, name, name not in beyond)
        for n, place in enumerate(OBJECTS):
            cx, cy, near, _ = at(place, half)
            centred("ball.png", cx, cy, near * ball * k, lambda c, z=place[2]: _argb(_rgb(c.ball_rgbs(), z)),
                    sway=SWAY if n in MOVING else 0)
        for name in order:
            cube(front, name, name not in beyond)
    return room


def in_room(draw, name, folder, suffix="", frame=None, view=None):
    """`draw` (a room's drawing) in the room `name` (scene.ROOMS), in the frame `frame` (scene.FRAMES) seen in
    `view` (scene.VIEWS; None: those drawn now): its pictures that room's own where it has them
    (scene.room_file()); `suffix` after each token of what it draws, so that it is seen in that room only
    (tokens())."""
    def room(plan):
        scene.use_room(name, frame, view=view)
        start = len(plan.specs)
        draw(plan)
        for spec in plan.specs[start:]:
            if spec.kind == "image" and spec.file:
                if spec.file.startswith("shadow_"):  # it ends where the floor does
                    spec.file = scene.shadow_file(folder, spec.file[7:-4])
                spec.file = scene.room_file(folder, spec.file)
            if suffix:
                spec.token = (spec.token or "") + suffix
    return room


class _Rooms:
    """The room of "Apparence de la scène" (`draw`: a seat -> its drawing) in each type of room (scene.ROOMS), the
    one seen that of the choice (SceneChoice.room), each in the frame, in the view and with the seat of the choice: another
    of them, and each picture goes where it is then, its file and its colour with it (Window.reframe())."""

    def __init__(self, draw, folder, choice):
        self.draw, self.folder = draw, folder
        self.plan, self.specs, self.shown = None, {}, {}  # each room's pictures, and as what they are drawn
        self.known = {}
        self.first = self.wanted(choice)

    @staticmethod
    def wanted(choice):
        return choice.frame, choice.view, choice.seat_kind

    def _one(self, name, wanted):
        frame, view, seat = wanted
        in_room(self.draw(seat), name, self.folder, "_in" + name, frame, view)(self.plan)

    def room(self, plan):
        """All of them, one after the other, as _ColourPlan.build() draws a room."""
        self.plan = plan
        for name in ROOMS:  # as Kodi's conditions take them
            start = len(plan.specs)
            self._one(name, self.first)
            self.specs[name], self.shown[name] = plan.specs[start:], self.first

    def moved(self, choice):
        """[(a picture of the room chosen, as it now is)], none when it is drawn so already."""
        name, wanted = choice.room, self.wanted(choice)
        if self.shown[name] == wanted:
            return []
        self.shown[name] = wanted
        if (name, wanted) not in self.known:  # drawn to see where all goes, then taken away
            start = len(self.plan.specs)
            self._one(name, wanted)
            self.known[name, wanted] = self.plan.specs[start:]
            del self.plan.specs[start:]
        return list(zip(self.specs[name], self.known[name, wanted]))


def heat_room(media):
    """The room of "Apparence de la heatmap": empty but for the seat, with the heat map of the style shown
    live, where the 3D view shows it (painter.layers())."""
    def room(plan):
        left, top, k = _studio(plan)
        for look in OBJECT_HEAT + FLAT_HEAT:
            x, y, w, h = heat.where(look, os.path.join(media, scene.room_file(media, "heat_%s.bin" % look)))
            plan.live((left + x * k, top + y * k, w * k, h * k), look, "pv_%s" % look)
        _seats(plan, left, top, k)
    return room


LIVE_LINES = 720  # the window's own: with the display's, how many of its points each of the window's pixels has


def dome_place():
    """Where the binaural view is drawn: its panel's left and top, and the window's pixels for each of the panel's: as big as
    fits in ROOM_AREA from everywhere it is seen, in whole pixels of the window, its live picture's too."""
    boxes = [dome.box(view) for view in dome.VIEWS]
    left, top = (min(box[k] for box in boxes) for k in (0, 1))
    wide_, high = (max(box[k] + box[k + 2] for box in boxes) - start for k, start in ((0, left), (1, top)))
    ax, ay, aw, ah = ROOM_AREA
    across = int(min(aw / wide_, ah / high) * PANEL_W / SKIN) // 8 * 8  # the panel is 640 x 400: its height is whole then
    k = across * SKIN / PANEL_W
    x, y = _px(ax + (aw - wide_ * k) / 2.0 - left * k), _px(ay + (ah - high * k) / 2.0 - top * k)
    return x * SKIN, y * SKIN, across / PANEL_W


def dome_room(plan, media):
    """The left of "Apparence de la vue binaurale": it, as panel.py has it, seen from each place in turn: what is behind, its
    live picture, the listener until there is one, with headphones or not, the glass before."""
    from stage import of

    left, top, scale = dome_place()
    k = scale * SKIN
    panel = (left, top, PANEL_W * k, PANEL_H * k)
    for view in dome.VIEWS:
        token = "vw_%s" % view
        plan.image("dome_back_%s.png" % view, panel, WHITE, 1.0, token)
        x, y, w, h = of({"dome": view, "look": dome.LOOKS[0], "listener": 1.0, "object_lines": "none", "scale": scale}).box
        plan.live((left + x * SKIN, top + y * SKIN, w * SKIN, h * SKIN), view, token)
        x, y, w, h = dome.HEADS[view]
        plan.sourced((left + x * k, top + y * k, w * k, h * k), lambda c, view=view: os.path.join(
            media, "dome_%s_%s.png" % ("listener" if c.headphones else "barelistener", view)), token)
        plan.specs[-1].tint = lambda c, view=view: _argb(WHITE, 0.0 if view in c.drawn else c.listener / 100.0)
        plan.specs[-1].until = view
        plan.image("dome_front_%s.png" % view, panel, WHITE, 1.0, token)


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
VIEW_PIECES = ("studio.png", "screen.png", "seat_", "sub", "bass_", "ball.png", "globe", "glass_", "solid_", "shadow",
               "base_", "stand.png", "white.png")
VIEW_STEMS = ("stand.png", "white.png")  # of those, the stands and the lines below things: see _pixels()


class _Taken:
    """A picture a room's drawing asked for."""

    def __init__(self, file, box, tint, token):
        self.file, self.box, self.tint, self.token = file, box, tint, token


class _Taker:
    """Takes what a room's drawing (scene_room) asks for, where it would be drawn (_box()), to draw it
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
        scene_room(layout, look, lines, wave, choice.scene.seat_kind)(taken)
        r_left, r_top, r_k = _box()
        seen = tokens(choice.scene, ("row", 0))
        left, top, k = choice.placement()

        def placed(file, rel, tint, token=None, stem=False, turn=0.0):
            """`rel`: where it is in the 3D view, or a function of the choice that says it."""
            each = rel(choice) if callable(rel) else rel
            box = (left + each[0] * k, top + each[1] * k, each[2] * k, each[3] * k)
            plan.image(file, box, WHITE, 1.0, token or "view")
            spec = plan.specs[-1]
            spec.tint, spec.rel, spec.stem, spec.turn, spec.box = tint, rel, stem, turn, _pixels(*box, stem)

        back = lambda c: _argb(VIEW_BACK, c.opacity / 100.0)  # noqa: E731
        ground = lambda c: c.ground()  # noqa: E731
        placed("panel.png", ground, back, "rnd")
        placed("white.png", ground, back, "sq")
        # The room itself, as opaque as chosen, under its lines (panel.py)
        placed("studio_fill.png", (0, 0, PANEL_W, PANEL_H), lambda c: _argb(VIEW_BACK, c.room_opacity / 100.0))
        for each in taken.specs:
            if (not each.file.startswith(VIEW_PIECES) or each.token is not None and each.token not in seen
                    or each.box == AWAY):
                continue
            bx, by, bw, bh = each.box
            tint = lambda c, tint=each.tint: tint(c.scene)  # noqa: E731
            if each.file == "studio.png":  # its lines, as opaque as chosen
                tint = lambda c: _argb(WHITE, c.grid_opacity / 100.0)  # noqa: E731
            placed(each.file, ((bx - r_left) / r_k, (by - r_top) / r_k, bw / r_k, bh / r_k), tint,
                   stem=each.file in VIEW_STEMS)
            if each.file == "screen.png" and surface():  # the logo on it, behind all the rest
                box, turn = logo_inside("dolby_atmos", logo_wide / HEAD_LOGO[3])
                placed("logo_dolby_atmos.png", box, lambda c: _argb(WHITE, c.logo_opacity / 100.0), "logoin", turn=turn)
        placed("logo_dolby_atmos.png", HEAD_LOGO[:2] + (logo_wide, HEAD_LOGO[3]), lambda c: _argb(WHITE, c.logo_opacity / 100.0), "logo")

        # On the row « Opacité des infos », that panel in its place, as infos.py has it over the video
        def told(file, rel, tint, part=None):
            f = wide_ / 1920.0
            plan.tinted(file, (x + (infosheet.LEFT + rel[0]) * f, y + (infosheet.TOP + rel[1]) * f, rel[2] * f, rel[3] * f), tint, "infos")
            plan.specs[-1].part = part  # what is written, once drawn (_Infos)

        whole = (0, 0, infosheet.WIDE, infosheet.HIGH)
        told("infos_ground.png", whole, lambda c: _argb(WHITE, c.infos_opacity / 100.0))
        told("infos_small.png", whole, lambda c: _argb(WHITE, 1.0))
        for name, rel in infosheet.boxes().items():
            told("", rel, lambda c: _argb(WHITE, 1.0), ("words", name))
            told("", rel, lambda c: _argb(WHITE, infosheet.shade(c.infos_opacity) / infosheet.DARKEST), ("shaded", name))
        plan.label(x + wide_ / 2, _baseline(1008.7, "small"), wide_, "small", SOFT, CENTRE, say(32395))
    return room


class _Infos:
    """What is written in « Infos de lecture » as "Apparence de la fenêtre" shows it, of a video that is not there: drawn once, by
    a thread, when its row is near."""

    def __init__(self, media, say, language, paints, put):
        self._made = media, say, language, paints, put
        self._thread, self._leave = None, False

    def near(self):
        if not self._thread:
            self._thread = threading.Thread(target=self._draw, name="spatialvision-infos-example", daemon=True)
            self._thread.start()

    def _draw(self):
        import infofacts

        media, say, language, paints, put = self._made
        for name, words, shaded in infosheet.Panel(media).layers(infofacts.Text(say, language), infofacts.example()):
            for kind, data in (("words", words), ("shaded", shaded)):
                if self._leave:
                    return
                put((kind, name), paints.keep((kind, name), data))

    def close(self):
        self._leave = True
        if self._thread:
            self._thread.join(2)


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


def layer_bar(paints):
    def source(c):
        rgbs = tuple(tuple(int(v) for v in each) for each in c.bar())
        return paints.get(("bar", rgbs), lambda: (256, 1, painted(bytes(range(256)), b"\xff" * 256, ramp(rgbs))))
    return source


def _places(choice):
    """{place in the column: the rows of a few values that may be there}, the keys making each list of rows
    (choice.rows()) from `choice` on."""
    places, seen, left = {}, set(), [copy.deepcopy(choice)]
    while left:
        each = left.pop()
        rows = tuple(each.rows())
        kind = rows, getattr(each, "grid", None)  # on the grid or not (picturewindow.py), others will follow
        if kind in seen:
            continue
        seen.add(kind)
        for k, row in enumerate(rows):
            options = each.options(row)
            if options is not None:
                places.setdefault(k, set()).add(row)
            other = each
            for _ in range(len(options[0]) - 1 if options else 1):  # all its values, one after the other
                other = copy.deepcopy(other)
                other.step(row, 1)
                left.append(other)
            if options is None:
                other = copy.deepcopy(each)
                other.step(row, -1)
                left.append(other)
    return places


def _page_token(k, row):
    return "pg%d%s%%d%%s" % (k, row.replace("_", ""))


def column_tokens(choice, focus, paged=None):
    """The tokens of what is seen of the column: `focus` is ("row", index in choice.rows()) or ("button", its
    name); `paged` the rows with squares (_ColourPlan.paged)."""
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
    return found


def tokens(choice, focus, paged=None):
    """The tokens of all that is seen: the column's, and the room's."""
    found = column_tokens(choice, focus, paged)
    if isinstance(choice, SceneChoice):
        if not choice.alone:
            found.add("spk")
            on_it = focus[0] == "row" and choice.rows()[focus[1]] == "silent"  # that row shows what it changes
            if on_it:
                found |= {"spr", "spb"} if choice.always else set()
            else:
                found |= {"spl", "spb"}
            if choice.stands != "none":
                stand = "std" if choice.stands == "dark" else "stl"
                found |= {stand} if on_it and not choice.always else {stand, stand + "q"}
        for n in range(len(OBJECTS)):
            if choice.marks == "all" or choice.marks == "moving" and n in MOVING:
                found.add("mk%d" % n)
        if choice.sizes:
            found.add("glb")
        if choice.section != "seat":
            found.add("bar")
    elif isinstance(choice, WindowChoice):
        infos = focus[0] == "row" and choice.rows()[focus[1]] == "infos_opacity"  # that row shows what it changes
        found |= {"film", "infos"} if infos else {"film", "view", "rnd" if choice.rounded else "sq"}
        if choice.logo_at() and not infos:
            found.add("logo" if choice.logo_at() == "top" else "logoin")
    elif isinstance(choice, BinauralChoice):
        found.add("vw_%s" % choice.view)
        if choice.coloured():
            found.add("bar")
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


ROOM_TOKENS = ("spk", "spl", "spr", "spb", "std", "stl", "stdq", "stlq", "scr", "glb")  # with the objects' marks and the seats, those of scene_room()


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


def grow_moves(start, condition):
    """The same of the globe, `start` times as large as it is at the most: from there to that, then smaller and larger."""
    moves = [("conditional", "effect=zoom start=100 end=%d center=auto time=%d tween=sine easing=inout condition=%s "
              "pulse=true reversible=false" % (100 * SHRUNK, SWAY_MS, condition))]
    if start < 1.0:
        moves.append(("conditional", "effect=zoom start=%.2f end=100 center=auto time=%d tween=sine easing=inout "
                      "condition=%s reversible=false" % (100 * start, SWAY_MS, condition)))
    return moves


def grow_size(seconds, start):
    """How large it is `seconds` after that began."""
    p = max(0.0, seconds) * 1000.0 / SWAY_MS
    return (1.0 - (1.0 - SHRUNK) * sway_part(seconds, 0.0)) * (start + (1.0 - start) * _eased(min(p, 1.0)))


def grow_held(size):
    return [("conditional", "effect=zoom start=%.2f end=%.2f center=auto time=1 condition=true" % (100 * size, 100 * size))]


def sway_held(sway, part):
    """A moving object kept `part` along its way: "Animation" turned off."""
    return [("conditional", "effect=slide start=%.2f,0 end=%.2f,0 time=1 condition=true"
             % (part * sway, part * sway))]


# ---- Kodi's part ------------------------------------------------------------------------------------

def window(addon, kind, media=None, profile=None):
    """The window ("window", "scene", "palette" or "binaural"), made and set to the settings, not shown yet: run() shows it."""
    import skinfile
    import xbmc
    import xbmcgui
    import xbmcvfs

    layoutwindow.use_accent(addon)
    folder = media or os.path.join(addon.getAddonInfo("path"), "resources", "media")
    profile = profile or xbmcvfs.translatePath(addon.getAddonInfo("profile"))
    drawn = pick_room(addon)  # the room drawn, as the settings keep it; "Apparence de la scène" shows each
    framed = pick_frame(addon)  # and its frame; "Apparence de la scène" shows both
    # "tall" in "wide" with « Height alignée » (scene.room_tall()), as the speakers' settings have it
    scene.use_room(drawn, framed, scene.room_tall(Layout.of(addon).pairs), pick_view(addon))
    say = sayer(addon)  # the add-on's language (« Language »)

    def log(text):
        xbmc.log("[%s] %s" % (addon.getAddonInfo("id"), text), xbmc.LOGINFO)

    class Window(skinfile.Window):
        def __init__(self):
            super().__init__()  # drawn on 1280 x 720, whatever the screen
            self.paints = _Paints(profile)
            self.rooms = None  # of "Apparence de la scène"
            self.infos = None  # of "Apparence de la fenêtre"
            if kind == "scene":
                self.choice = SceneChoice.read(addon)
                layout = Layout.of(addon)
                look = "solid" if addon.getSettingInt("cubes") == 1 else "glass"
                plan = _ColourPlan(say, _SceneWords(say))
                self.buttons = ("demo", "cancel", "save")
                lines, wave = addon.getSettingBool("speaker_lines"), addon.getSettingBool("sub_wave")
                self.rooms = _Rooms(lambda seat: scene_room(layout, look, lines, wave, seat), folder, self.choice)
                self.specs = plan.build(32320, self.rooms.room, scene_bar(self.paints), self.buttons, self.choice)
            elif kind == "window":
                self.choice = WindowChoice.read(addon)
                layout = Layout.of(addon)
                look = "solid" if addon.getSettingInt("cubes") == 1 else "glass"
                plan = _ColourPlan(say, _WindowWords(say))
                self.buttons = ("cancel", "save")
                room = window_room(self.choice, layout, look, addon.getSettingBool("speaker_lines"), say, addon.getSettingBool("sub_wave"),
                                   scene.logo_width(os.path.join(folder, "logo_dolby_atmos.png"), HEAD_LOGO[3]))
                self.specs = plan.build(32089, in_room(room, drawn, folder), None, self.buttons, self.choice)
            elif kind == "binaural":
                self.choice = BinauralChoice.read(addon)
                plan = _ColourPlan(say, _BinauralWords(say))
                self.buttons = ("demo", "cancel", "save")
                self.specs = plan.build(32586, lambda plan: dome_room(plan, folder), layer_bar(self.paints), self.buttons, self.choice)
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
                    spec.control = skinfile.Image(*spec.box, path, colorDiffuse=spec.colour)
                else:
                    spec.said = spec.say(self.choice) if callable(spec.say) else spec.say
                    spec.control = skinfile.Label(*spec.box, spec.said, font=spec.font,
                                                  textColor=spec.colour, alignment=spec.align)
                controls.append(spec.control)
            self.addControls(controls)
            self.will_change(spec for spec in self.specs if callable(spec.say) or self.rooms and spec.kind == "image" and spec.token or any(
                getattr(spec, name, None) is not None for name in ("tint", "source", "live", "rel", "words")))
            # The objects that move, to and fro, once "Animation" is on; where they are when it is off.
            self.swaying = [spec for spec in self.specs if getattr(spec, "sway", 0)]
            self.sway_at = self.sway_from = 0.0  # how far along their way they are, then were
            self.swaying_since = None  # since when they move
            self.growing, self.grown = [spec for spec in self.specs if getattr(spec, "grows", False)], 1.0  # the globe, and its size
            for spec in self.specs:
                if spec.token:
                    spec.control.setVisibleCondition(CONDITION % spec.token)
            for spec in self.swaying:
                spec.control.setAnimations(sway_moves(spec.sway, 0.0, CONDITION % "dmon"))
            for spec in self.growing:
                spec.control.setAnimations(grow_moves(1.0, CONDITION % "dmon"))
            for spec in self.specs:
                if getattr(spec, "turn", 0.0):  # the logo on the picture surface, turned as it is
                    spec.control.setAnimations([("conditional", "effect=rotate start=%.2f end=%.2f center=auto time=0 "
                                                 "condition=true" % (-spec.turn, -spec.turn))])
            written = {spec.part: spec.control for spec in self.specs if getattr(spec, "part", None)}
            if written:
                self.infos = _Infos(folder, say, chosen(addon) or LANGUAGES[0], self.paints, lambda part, path: written[part].setImage(path, False))
            self.live = None
            pictures = {spec.live: spec.control for spec in self.specs if getattr(spec, "live", None)}
            if pictures:
                from showcase import LivePreview

                until = {spec.until: spec for spec in self.specs if getattr(spec, "until", None)}

                def put(which, name):
                    pictures[which].setImage(name, False)
                    spec = until.pop(which, None)
                    if spec:  # the first: what was there until it goes, once Kodi has read it and update() knows
                        self.choice.drawn.add(which)
                        time.sleep(0.1)
                        spec.control.setColorDiffuse(spec.tint(self.choice))

                self.live = LivePreview(self.live_options(), put, log)
            self.update()

        def live_options(self):
            """What the live picture is made of, whatever is chosen."""
            if kind != "binaural":  # the listener's speakers, and the room drawn
                return {"media": folder, "room": self.choice.room, "shape": scene.ROOM, "frame": scene.FRAME, "tall": scene.TALL,
                        "view": scene.VIEW}
            as_kept = SceneChoice.read(addon)
            try:
                points = max(1.0, xbmcgui.getScreenHeight() / LIVE_LINES)
            except (AttributeError, RuntimeError, TypeError, ValueError):
                points = SKIN
            return {"media": folder, "object_lines": as_kept.marks, "balls": as_kept.ball_rgbs(), "scale": dome_place()[2], "points": points}

        def update(self):
            """Show what goes with the values and the row chosen: the texts and colours that changed, then
            all at once."""
            self.gather()
            if isinstance(self.choice, WindowChoice):
                self.place()
            if self.rooms:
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
            self.give()
            if shown != self.shown:
                self.home.setProperty(PROPERTY, shown)
                self.shown = shown
            if self.live:
                self.live.show(**self.choice.live())

        def hold(self):
            """"Animation" turned off, before Kodi is told: each moving object stays where it is."""
            if self.swaying_since is None:
                return
            gone = time.monotonic() - self.swaying_since
            self.sway_at, self.grown = sway_part(gone, self.sway_from), grow_size(gone, self.grown)
            self.swaying_since = None
            for spec in self.swaying:  # in place of its moves, at once: never a picture without either
                spec.control.setAnimations(sway_held(spec.sway, self.sway_at))
            for spec in self.growing:
                spec.control.setAnimations(grow_held(self.grown))

        def swing(self):
            """"Animation" turned on, once Kodi is told: each moving object goes on from where it is."""
            self.sway_from = self.sway_at
            for spec in self.swaying:
                spec.control.setAnimations(sway_moves(spec.sway, self.sway_from, CONDITION % "dmon"))
            for spec in self.growing:
                spec.control.setAnimations(grow_moves(self.grown, CONDITION % "dmon"))
            self.swaying_since = time.monotonic()

        def reframe(self):
            """The room of "Apparence de la scène" as now chosen, in its frame, its view, with its seat: each picture
            where it goes in it, and as it is drawn there (_Rooms)."""
            for spec, new in self.rooms.moved(self.choice):
                if new.box != spec.box:
                    spec.control.setPosition(new.box[0], new.box[1])
                    spec.control.setWidth(new.box[2])
                    spec.control.setHeight(new.box[3])
                    spec.box = new.box
                if new.file != spec.file:
                    spec.control.setImage(os.path.join(folder, new.file), False)
                    spec.file = new.file
                if hasattr(new, "tint"):
                    spec.tint = new.tint

        def place(self):
            """The 3D view of "Apparence de la fenêtre" where it now goes, as big as it now is: what moved."""
            left, top, k = self.choice.placement()
            for spec in self.specs:
                rel = getattr(spec, "rel", None)
                if rel is not None:
                    rel = rel(self.choice) if callable(rel) else rel
                    box = _pixels(left + rel[0] * k, top + rel[1] * k, rel[2] * k, rel[3] * k, spec.stem)
                    if box != spec.box:
                        spec.control.setPosition(box[0], box[1])
                        spec.control.setWidth(box[2])
                        spec.control.setHeight(box[3])
                        spec.box = box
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
            if self.infos and (where == "button" or at >= len(rows) - 5):
                self.infos.near()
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
    import skinfile
    import xbmcgui

    shown = window(addon, kind)
    before = shown.choice.settings()
    try:
        shown.doModal()
        if shown.saved:
            save(layoutwindow.fresh(), before, shown.choice.settings())
    finally:
        if shown.live:
            shown.live.close()
        if shown.infos:
            shown.infos.close()
        xbmcgui.Window(HOME).clearProperty(PROPERTY)
        shown.paints.clear()
        skinfile.keep(shown)
