"""What is drawn of a heat map in one picture, and where, as stage.py for the balls and the speakers: the floor or the fog, warm
where a sound is heard, and the seat over it; or, in the binaural view, the same around the listener's head (dome.py). What is
heard, and from where, is heat.py's and fog.py's; heatsheet.py draws it.
"""

import collections
import math

import dome
import heat
import scene as s
from domestage import Dome
from fog import PLACES, Run
from stage import AROUND, camera

# One picture: what is under the map and over it, as stage.py's; what the map is made of; the film's time. That is, of the floor
# [(x, y, power)]; of the fog, the power at each of fog.PLACES; of the comets, their pieces beyond the head and those before it.
Heat = collections.namedtuple("Heat", "under told over when")
MOST = 32  # sounds on the floor at once: as many as heat.glsl takes
RUN_UP, STEP = 0.5, 0.05  # seconds of the film gone through before its first picture, to know what is dying away
LONG = 1.0  # seconds: after a longer gap it begins anew
SPARE = 0.6  # seconds the comets go back without beginning anew, as when the film is held: they are made ahead of it
CELL = 0.15  # the sphere's balls: how large a square each has on the disc, and how far out their circles are
CIRCLES = (0.92, 0.77, 0.62, 0.47, 0.32)
BALL_LINES = 12, 15  # the room's: across, and along (make_heat.py)


def stage(how):
    """The one for that: {"heat": "sheet", "balls", "fog" or "dots", "colours": heat.palette()'s, "scale": the skin's pixels for
    each of the panel's}, with "room", the listener's as the settings keep it (None for the original mix), and "seat": (kind,
    opacity); or with "dome", one of dome.VIEWS, "listener": how opaque they are, 0 to 1, and "headphones": whether they have them."""
    return DomeHeat(how) if how.get("dome") else RoomHeat(how)


class _Map:
    """What both have: the sounds, brought from one film time to the next."""

    def _begin(self, how, layout, listener):
        self.look, self.layout, self._theirs = how["heat"], layout, listener  # that one, if it is the listener's
        self.colours = how["colours"]
        self._scene = self._told = self._at = None

    def quads(self, scene, whens, *_):
        """[Heat] at each of those film times, a little apart and in order."""
        if scene is not self._scene:  # another film, or the same after a seek
            self._scene, self._told = scene, None
            scene.set_layout(self.layout)
            scene.mixed = False  # the map's own speakers say what is moved, whatever the balls are
        found = []
        for when in whens:
            scene.advance(when)
            found.append(self._picture(scene, when, getattr(self, "_" + self.look)(scene, when)))
        return found

    def _anew(self, when):
        """Whether it begins at that film time: at first, after a seek or a step back."""
        anew = self._told is None or not 0.0 <= when - self._at <= LONG
        self._at = when
        return anew

    # ---- the floor of a film without objects
    def _sheet(self, scene, when):
        anew = self._anew(when)
        if anew:
            self._told = heat.Sources(self._theirs, self._bass and self._bass[:2])
        for back in range(round(RUN_UP / STEP) if anew else 0, 0, -1):
            self._sources(scene, when - back * STEP)
        sounds = [(*self._on_floor(*place), power) for place, power in self._sources(scene, when)]
        return sorted(sounds, key=lambda each: -each[2])[:MOST]

    _balls = _sheet

    def _sources(self, scene, when):
        scene.weigh(when)
        looks = scene.looks(when, heat.MOMENTS)
        return self._told.at(when, looks) if looks else []

    # ---- the fog
    def _fog(self, scene, when):
        if self._told is None:
            self._told = Run(self._theirs, self._bass)
        return [10.0 ** (level / 10.0) if level > s.SILENT_DB else 0.0 for level in self._told.at(scene, when)]

    # ---- the comets
    def _dots(self, scene, when):
        if self._told is None:
            self._told = heat.Ways(SPARE)
        heads, _ = self._told.follow(scene, when)
        parts, body = ([], []), heat.Comets.BODY[0] / heat.Comets.HEAD
        for chain in heat.chains(self._told.kept, heads, when):
            seen = [(*self._see(x, y, z), wide, bright, level) for x, y, z, wide, bright, level, _ in chain]
            headed = chain[-1][6]
            for k, (one, other) in enumerate(zip(seen, seen[1:])):
                last = headed and k == len(seen) - 2  # there the tail is as wide, and as bright, as it begins
                (ax, ay, near, _, wide, bright, level), (bx, by, nearer, deep, wider, brighter, louder) = one, other
                parts[deep <= 0.0].append((ax, ay, bx, by, wide * near, (wider * body if last else wider) * nearer, bright,
                                           heat.Comets.BRIGHT if last else brighter, level, louder, 0.0, 0.0))
            if headed:
                x, y, near, deep, wide, bright, level = seen[-1]
                parts[deep <= 0.0].append((x, y, x, y, wide * near, wide * near, bright, bright, level, level, 1.0, 0.0))
        return parts


class RoomHeat(_Map):
    """The map in the room now drawn (scene.use_room())."""

    _bass = None

    def __init__(self, how):
        room = how.get("room")
        layout = s.Layout.read(*room).for_heat() if room else s.Mix()
        self._begin(how, layout, layout if room else None)
        self.scale, self.seat = how["scale"], how["seat"]
        self.eye, self.right, self.up, self.fore, self.seeing, self.shift = camera()
        self.lens = s._CENTRE_X, s._CENTRE_Y, s._FOCAL
        wide, deep, high = s.room_box()
        self.box3 = wide, deep * s._DEPTH, high * s._HEIGHT
        self.ground, self.ear = s.heat_floor(), (0.0, 0.0, s.fog_ear())
        self.homes = [(x, y * s._DEPTH, z * s._HEIGHT) for x, y, z in (s.lifted(*place, heat.Comets.CUBE) for place in PLACES)]
        # The sides of what is drawn: the floor's, or all the room's
        self.corners = s.floor_corners() if self.look != "fog" else _around([
            s.project(x, y, z)[:2] for x in (-wide, wide) for y in (-deep, deep) for z in (0.0, high)])
        if self.look == "balls":
            across, along = (2.0 * each / count for each, count in zip(self.box3, BALL_LINES))
            self.square = min(across, along)
            cells = [((i + 0.5) * across - self.box3[0], (j + 0.5) * along - self.box3[1]) for i in range(BALL_LINES[0]) for j in range(BALL_LINES[1])]
            cells = [(x, y) for x, y in cells if max(abs(x), abs(y)) > 0.2]  # not where the seat stands
            self.cells = sorted(cells, key=lambda cell: s.project(cell[0], cell[1] / s._DEPTH, 0.0)[2])  # the far ones first
        self.half = 0  # how many of them are beyond the head: all are under the seat
        self.box = self._reach()
        self.items = self.files()

    def _reach(self):
        """(left, top, wide, high) around all that may be drawn, in whole pixels of the skin."""
        found = [(x, y, 0.0) for x, y in self.corners]
        if self.look == "balls":
            found += [(x, y, self.square / 2.0 * s._FOCAL / s._DISTANCE * near) for x, y, near in
                      (s.project(x, y / s._DEPTH, self.square / 2.0 / s._HEIGHT) for x, y in self.cells)]
        if self.look == "dots":
            for x in (-1.0, 1.0):
                for y in (-1.0, 1.0):
                    for z in (0.0, 1.0):
                        across, down, near = s.project(*s.lifted(x, y, z, heat.Comets.CUBE))
                        found.append((across, down, 1.1 * heat.Comets.HEAD * s._FOCAL_MADE / s._DISTANCE * near + 2.0))
        kind, opacity = self.seat
        if kind in s.SEATS and opacity > 0.0:
            x, y, wide, high = s.SEATS[kind]
            found += [(x, y, 0.0), (x + wide, y + high, 0.0)]
        k = self.scale
        left, top = (max(0, math.floor(min(each[n] - each[2] for each in found) * k) - AROUND) for n in (0, 1))
        right, foot = (min(math.ceil(most * k), math.ceil(max(each[n] + each[2] for each in found) * k) + AROUND) for n, most in ((0, s.PANEL_W), (1, s.PANEL_H)))
        return left, top, right - left, foot - top

    def files(self):
        kind, opacity = self.seat
        return ["seat_%s.png" % kind] if kind in s.SEATS and opacity > 0.0 else []

    def sheet(self, points, pictures):
        from heatsheet import HeatSheet
        return HeatSheet(self, points, pictures)

    def _on_floor(self, x, y):
        """Where on the walls a sound of the floor is heard from: the fans begin there."""
        reach = max(abs(x), abs(y)) or 1.0
        return x / reach, y / reach * s._DEPTH

    def _see(self, x, y, z):
        """(x, y in the panel, its pixels for a size of the room's units, how far beyond the listener) of a place."""
        across, down, near = s.project(*s.lifted(x, y, z, heat.Comets.CUBE))
        return across, down, s._FOCAL_MADE / s._DISTANCE * near, 1.0

    def _picture(self, scene, when, told):
        over = []
        for name in self.items:
            x, y, wide, high = (value * self.scale for value in s.SEATS[self.seat[0]])
            over.append((name, x - self.box[0], y - self.box[1], wide, high, 1.0, 1.0, 1.0, self.seat[1]))
        return Heat([], told, over, when)


class DomeHeat(_Map, Dome):
    """The map in the binaural view: each sound where headphones give it (dome.heard()), the bass all around the head."""

    _bass = (0.0, 0.0, 0.0)

    def __init__(self, how):
        self._begin(how, s.Mix(), None)  # no speakers: the film's own channels
        look = self.look
        Dome.__init__(self, dict(how, look=dome.LOOKS[0], object_lines="none"))
        self.look = look
        eye = self.camera
        self.eye, self.right, self.up, self.fore = eye.eye, eye.right, eye.up, eye.fore
        self.seeing = *eye.right, *eye.up, *eye.fore
        self.shift = tuple(-sum(a * b for a, b in zip(way, eye.eye)) for way in (eye.right, eye.up, eye.fore))
        self.lens = dome.CENTRE_X, eye.centre_y, eye.focal
        self.box3, self.ground, self.ear, self.corners = (1.0, 1.0, 1.0), 0.0, (0.0, 0.0, 0.0), ()
        self.homes = [dome.around(*place) for place in PLACES]
        self.square = CELL
        cells = [(r * math.sin(turn), r * math.cos(turn)) for r in CIRCLES for count in (round(2.0 * math.pi * r / CELL),)
                 for turn in (2.0 * math.pi * k / count for k in range(count))]
        self.cells = sorted(cells, key=lambda cell: -eye.beyond(*cell))
        self.half = sum(eye.beyond(*cell) > 0.0 for cell in self.cells)
        stops = heat.shown(self.colours)  # the headphones' light: of the map's own colours
        self._stops = [(level, max(opacity, 0.3 * (level > s.SILENT_DB)), colour) for level, opacity, colour in stops]
        self._turns = dome.USUAL

    def files(self):
        return [name for name in Dome.files(self) if name.startswith("dome_")]

    sheet = RoomHeat.sheet

    def _on_floor(self, x, y):
        if (x, y) == self._bass[:2]:
            return 0.0, 0.0
        x, y, _ = dome.heard(x, y, 0.0, self._turns)
        size = math.hypot(x, y) or 1.0
        return x / size, y / size

    def _see(self, x, y, z):
        x, y, z = dome.around(x, y, z)
        across, down, near = self.camera.project(x, y, z)
        return across, down, self.camera.focal / dome.DISTANCE * near, self.camera.beyond(x, y, z)

    def quads(self, scene, whens, *_):
        self._turns = dome.turns(scene.ways())
        self._ears = {when: both for when, (_, _, both) in zip(whens, dome.sounds(scene, whens))}
        return _Map.quads(self, scene, whens)

    def _picture(self, scene, when, told):
        return Heat(self._below(), told, self._lit(self._ears[when]), when)

    def _heard(self, level):
        """(opacity, red, green, blue), 0 to 1, of the headphones' light at that loudness."""
        opacity, colour = heat.seen(self._stops, level)
        return (opacity if level > s.SILENT_DB else 0.0, *(each / 255.0 for each in colour))


def _around(points):
    """The outline of these points, one corner after the other around it."""
    points, sides = sorted(set(points)), []
    for row in (points, points[::-1]):
        side = []
        for x, y in row:
            while len(side) > 1 and (side[-1][0] - side[-2][0]) * (y - side[-2][1]) - (side[-1][1] - side[-2][1]) * (x - side[-2][0]) <= 1e-9:
                side.pop()
            side.append((x, y))
        sides += side[:-1]
    return sides
