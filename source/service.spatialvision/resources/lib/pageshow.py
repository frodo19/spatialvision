"""The live picture of the settings' large page (settingspage.py): the room, a heat map or the binaural view, drawn as the film's
are (stage.py, sheet.py), of a scene made up for them (showcase.py). In showcase.py's process, which asks PageShow for each picture;
asked() is the window's side: what it has to be told of the values as they are.

No Kodi here, for the tests on a PC.
"""

import collections
import json
import os

import scene as s
from showcase import KEEP_LARGE, POINTS, SOUNDS, STILL, WARM, _Told

LIT = -9.0  # dB: how loud the speakers of the chosen row are, on the tab « Enceintes »
STAGES, SHEETS = 6, 3  # kept, the last ones used
STILL_POINTS = 3.2e6  # of the display a still picture has at most
GROWS = 2.0  # seconds of the scene looked at before, for its sound that grows


class _Quiet:
    """The speakers alone: a scene where only some of them play, always the same."""

    mixed, weighed = False, 1e9

    def __init__(self, layout, names):
        self.layout, self.peak = layout, layout.peak
        self._volumes = [LIT if names is None or name in names else -100.0 for name in layout.things]

    def advance(self, when):
        pass

    def visible(self, when):
        return {s.MAX_OBJECTS + number for number in range(len(self.layout.things))}

    def looks(self, until, count):
        return [self._volumes]

    def lights(self, index, start, step, count):
        return [s.heard(self._volumes[index - s.MAX_OBJECTS])] * count

    def large(self, when):
        return None

    def jumps(self, index, start, end):
        return []


class PageShow(_Told):
    """What the window asks for, picture after picture: {"page": what it is to say with each, "kind": "speakers", "room", "heat" or
    "dome", "room": scene.use_room()'s, "how": stage.of()'s, its layout as Layout.kept() has it, "lit": the speakers that play,
    None for all, "balls", "loudness": the colours, "media", "points": the display's for each of the skin's}."""

    ends, kept = ".dds", KEEP_LARGE
    still = 6.2  # seconds into the scene shown still: the sound that grows is large then

    def __init__(self, options):
        import gpu

        gpu.FIRST = True  # Kodi draws the window meanwhile: too few pictures if not
        self._pictures, self._stages, self._sheets = {}, collections.OrderedDict(), collections.OrderedDict()
        self._drawn = None  # which stage made the last picture
        self.set(options, self.still)

    def _moment(self, when):
        """The heat maps' own time: still, one that shows all their colours (showcase.STILL)."""
        return when - self.still + STILL if self._asked["kind"] == "heat" else when

    def set(self, options, when=0.0):
        self._asked, self.where = options, options["page"]
        when = self._moment(when)
        if options["kind"] != "speakers":
            how = options["how"]
            sound = SOUNDS[how["heat"]] if how.get("heat") else options.get("sound") or "few"
            if sound != self._sound:
                self._begin(sound, when)
                self._drawn = None
                self._hear(when)
                for step in range(round(GROWS / 0.2), 0, -1):  # a sound is known to be large once it has been for a while (swell.py)
                    self._scene.large(when - step * 0.2)
            self._scene.whole = sound == "whole"
            self._scene.mixed = bool(options.get("mixed")) or sound == "whole"

    @staticmethod
    def _kept(store, key, make, most, gone=None):
        if key in store:
            store.move_to_end(key)
            return store[key]
        store[key] = made = make()
        while len(store) > most:
            _, old = store.popitem(last=False)
            if gone:
                gone(old)
        return made

    def _stage(self):
        """(its key, the stage as asked for), the room it is in being the one drawn from now on."""
        import stage

        asked = self._asked
        s.use_room(*asked["room"])
        s.set_ball_colours(asked["balls"])
        s.set_speaker_colours(asked["loudness"])
        # What is seen from a place around the listener is made once, its colours and its look are chosen after (domesheet.again())
        dome = asked["how"].get("dome")
        key = json.dumps([asked["room"], {name: asked["how"][name] for name in ("dome", "object_lines", "scale", "sizes")} if dome else asked["how"]], sort_keys=True)

        def make():
            how = dict(asked["how"], **{"listener": 1.0} if dome else {})
            if "layout" in how:
                how["layout"] = s.Layout.read(*how["layout"])
            if "seat" in how:
                how["seat"] = tuple(how["seat"])
            return stage.of(how)

        return key, self._kept(self._stages, key, make, STAGES)

    def _sheet(self, key, seen, moving):
        """(what draws it, its points for each of the skin's)."""
        import stage

        _, _, wide, high = seen.box
        points = min(self._asked["points"], ((POINTS if moving else STILL_POINTS) / (wide * high)) ** 0.5)

        dome = self._asked["how"].get("dome")
        names = seen.files(both=True) if dome else seen.files()

        def make():
            for name in names:
                if name not in self._pictures:
                    self._pictures[name] = {}
                path = os.path.join(self._asked["media"], s.room_file(self._asked["media"], name))
                if path not in self._pictures[name]:
                    self._pictures[name][path] = stage.read_png(path)
                pictures[name] = self._pictures[name][path]
            return seen.sheet(points, pictures)

        pictures = {}
        # what differs in the opacity of a seat alone is drawn by the same
        same = json.dumps([self._asked["room"], seen.box, round(points, 4), names, getattr(seen, "floor", None), dome,
                           self._asked["how"].get("heat"), self._asked["how"].get("colours"), self._asked["how"].get("room")], sort_keys=True)
        sheet = self._kept(self._sheets, same, make, SHEETS, lambda old: old._glass.leave())
        sheet._glass.use()
        if dome:
            how = self._asked["how"]
            sheet.again(how["look"], how["listener"], how["layers"], how["headphones"])
        return sheet, points

    def make(self, when, path, moving):
        """That picture in a file, and where it goes: (left, top, wide, high) in the skin's pixels from the panel's corner."""
        asked, when = self._asked, self._moment(when)
        key, seen = self._stage()
        sheet, points = self._sheet(key, seen, moving)
        if asked["kind"] == "speakers":
            scene = _Quiet(seen.layout, asked["lit"])
        else:
            scene = self._scene
            self._hear(when)
            if key != self._drawn:
                if asked["kind"] == "room":
                    scene.set_layout(seen.layout)
                elif asked["kind"] == "heat":
                    for step in range(round(WARM / 0.1), 0, -1):
                        seen.quads(scene, [when - step * 0.1])
                self._drawn = key
            scene.advance(when)
        sheet.draw(seen.quads(scene, [when], asked.get("alone", False), True)[0], points)
        sheet.write(path)
        self.more = {"box": list(seen.box)}
        return True


# ---- The window's side ------------------------------------------------------------------------------

def lit(c, row):
    """The names of the speakers a row of « Enceintes » is about, None for all of them."""
    layout, name = c.layout(), row.partition(".")[2]
    of = lambda *kinds: [each for each, kind in zip(layout.things, layout.kinds) if kind in kinds]  # noqa: E731
    if name == "floor":
        return of("floor")
    if name == "behind":
        return [each for each in layout.things if each in s.BEHIND or each in s.BEHIND.values()]
    if name in ("subwoofers", "wave"):
        return of("sub")
    if name == "heights":
        return [each for each in layout.things if each not in of("floor", "sub")]
    if name.startswith("pair") and int(name[4:]) <= len(c.pairs):
        return list(s.PAIRS[c.pairs[int(name[4:]) - 1]])
    return None


def room_of(c):
    """scene.use_room()'s for the room as chosen."""
    room = c.scene
    return [room.room, room.frame, s.room_tall(c.speakers.layout().pairs), room.view]


def asked(c, tab, row, scale, visible=None, accent=(110, 106, 214)):
    """What PageShow is told of the values `c` (allsettings.All) for a tab, but for "page", "media" and "points"; `scale`: the
    skin's pixels for each of the panel's; `accent`: the colour of the speakers a row of « Enceintes » is about."""
    room, view = room_of(c), c.scene
    base = {"room": room, "balls": view.ball_rgbs(), "loudness": view.loudness(), "lit": None}
    seat = [view.seat_kind, view.seat / 100.0 if view.seat_kind != "none" else 0.0]
    if tab == "binaural":
        live = dict(c.binaural.live())
        layers = c.layers()
        how = {"dome": live["dome"], "look": live["look"], "listener": live["listener"], "headphones": live["headphones"], "layers": layers,
               "object_lines": view.marks, "sizes": view.sizes, "scale": scale}
        return dict(base, kind="dome", how=how, sound=live["sound"])
    if tab == "heat":
        live = c.heat.live()
        how = {"heat": live["look"], "colours": live["colours"], "scale": scale, "seat": seat,
               "room": None if c.general.heat_original else c.speakers.layout().kept()}
        return dict(base, kind="heat", how=how)
    alone = tab == "speakers"
    how = {"layout": c.speakers.layout().kept(), "cubes": c.speakers.look(), "lines": c.speakers.marks,
           "object_lines": "none" if alone else view.marks, "wave": c.speakers.wave, "stands": view.stands, "always": alone or view.always,
           "seat": seat, "sizes": not alone and view.sizes, "scale": scale}
    if visible:
        how["visible"] = visible
    if alone:
        base["loudness"] = [[level, light, list(accent)] for level, light, _ in base["loudness"]]
        return dict(base, kind="speakers", how=how, lit=lit(c.speakers, row))
    return dict(base, kind="room", how=how, alone=view.alone, mixed=c.general.objects_original)
