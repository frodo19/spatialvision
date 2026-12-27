"""What is drawn of the binaural view (dome.py) in one picture, and where, as stage.py for the room: the listener, and the
objects around. The channels and the bass are light, which domesheet.py draws over and under these.
"""

import collections
import math

import colours
import dome
import scene as s
import swell
from stage import AROUND, balls_of, larges, shown, together, way

EDGE = 11.5 * dome.FOCAL / dome.FOCAL_MADE  # panel pixels from a ball's middle to its edge, where it is as near as the head
LINE, LINE_LIGHT = 2.0, 0.38  # the line from an object to the disc: its width, and how opaque it is
SHADOW, SHADOW_LIGHT = 0.062, 0.56  # and what is under it there: how far around it, on the disc
CLOSE = 1.1  # times the ball's edge: nothing is drawn below one so close to the disc
GLOBES = {"centre": (9, 26), "side": (9, 26), "front": (9, 23), "top": (0, 0), "profile": (9, 17)}  # so much over and under all else a globe may go

# One picture: the listener under the disc; all that is on the disc, the globe of a sound that grows (globe.py), the objects
# beyond the head, then the listener; those before. Of each: [(picture, left, top, wide, high, red, green, blue, opacity)], and of a line, how much further to
# the right its foot is than its top: what is upright is seen a little aslant from up there. And what domesheet.py draws in between:
# the channels [(x, y, z on the sphere, dB)], the bass's dB, dome.sway().
Drawn = collections.namedtuple("Drawn", "under between over sounds bass sway")


class Dome:
    """`how`: {"dome": one of dome.VIEWS, "look": one of dome.LOOKS, "listener": how opaque they are, 0 to 1, "object_lines",
    "scale": the skin's pixels for each of the panel's}, and "sizes": whether a sound that grows has its globe, "layers": the colours
    (colours.layers()), "headphones": whether the listener has them, "visible": stage.shown()'s."""

    def __init__(self, how):
        self.sizes = how.get("sizes", False)
        self.view, self.scale, self.object_lines = how["dome"], how["scale"], how["object_lines"]
        self.chosen(how["look"], how["listener"], how.get("layers"), how.get("headphones", True))
        self.camera = dome.Camera(self.view)
        over, under = GLOBES[self.view] if self.sizes else (0, 0)
        left, top, wide, high = dome.box(self.view)
        left, top, wide, high = (value * self.scale for value in (left, top - over, wide, over + high + under))
        x, y = int(left) - AROUND, int(top) - AROUND
        self.box = shown((x, y, int(math.ceil(left + wide)) + AROUND - x, int(math.ceil(top + high)) + AROUND - y), how.get("visible"))
        self.items = self.files()

    def chosen(self, look, listener, layers=None, headphones=True):
        self.look, self._listener, self._headphones = dome.LOOKS.index(look), listener, headphones
        self.layers = layers or dict(dict.fromkeys(colours.LAYERS, s.LOUDNESS_MADE), height=colours.HEIGHTS)

    def files(self, both=False):
        """`both`: those of the listener with headphones and without."""
        parts = ("low", "head", "left", "right", "lefts", "rights") * (both or self._headphones) + ("barelow", "bare") * (both or not self._headphones)
        parts = parts if self._listener > 0.0 else ()
        return ["ball.png", "shadow.png", "white.png"] + ["dome_%s_%s.png" % (part, self.view) for part in parts]

    def sheet(self, points, pictures):
        """What draws it, `points` of its own for each of the skin's pixels."""
        from domesheet import DomeSheet
        return DomeSheet(self, points, pictures)

    # ---- for each picture
    def quads(self, scene, whens, *_):
        """[Drawn] at each of those film times, a little apart and in order, from the box's corner."""
        large = larges(scene, whens) if self.sizes else ()
        _, balls = balls_of(scene, whens, self._ball, self.object_lines == "moving", large)
        told = []
        for k, (sounds, bass, both) in enumerate(dome.sounds(scene, whens)):
            shades, beyond, before, globe = [], [], [], []
            seen = [each[k] for each in balls.values()]
            if large and large[k]:
                mine, globe = self._large(scene, whens[k], large[k])
                seen.append(mine)
            for each in seen:
                for shade, parts in each or ():
                    shades += shade
                    for there, depth, quads in parts:
                        (beyond if there else before).append((-depth, quads))
            parts = [[quad for _, quads in sorted(group, key=lambda one: one[0]) for quad in quads] for group in (beyond, before)]
            told.append(Drawn(self._below(), shades + globe + parts[0] + self._lit(both), parts[1], sounds, bass, dome.sway(whens[k])))
        return told

    def _head(self, parts, lights, tints=()):
        """Those pictures of the listener, as opaque as that."""
        if self._listener <= 0.0:
            return []
        k, (x, y, wide, high), (left, top, _, _) = self.scale, dome.HEADS[self.view], self.box
        tints = tints or ((1.0, 1.0, 1.0),) * len(parts)
        return [("dome_%s_%s.png" % (part, self.view), x * k - left, y * k - top, wide * k, high * k, *tint, light * self._listener)
                for part, light, tint in zip(parts, lights, tints) if light > 0.0]

    def _below(self):
        """What of the listener is under the disc."""
        return self._head(("low" if self._headphones else "barelow",), (1.0,))

    def _heard(self, level):
        """The headphones' light at that loudness."""
        return dome.light(self.layers["phones"], level)

    def _lit(self, both):
        """The listener, the headphones lit by what each ear is given."""
        if not self._headphones:
            return self._head(("bare",), (1.0,))
        lights = [self._heard(level) for level in both]
        found = self._head(("lefts", "rights"), [0.8 * light[0] for light in lights], [light[1:] for light in lights])
        found += self._head(("head",), (1.0,))
        return found + self._head(("left", "right"), [0.25 + 0.75 * light[0] for light in lights],
                                  [[0.85 * each + 0.15 for each in light[1:]] for light in lights])

    def _ball(self, scene, index, when, light, stir, step):
        """[([its shadow], [(whether they are beyond the listener, how far beyond, [its line, itself])])] of an object then, as
        opaque as `light`; more than one if it goes fast (stage.way()). Its line ends in the middle of its shadow, but what the
        listener hides of it is drawn beyond them: from where it goes into them on, or all of it behind them."""
        path = scene.paths[index]

        def place(at):
            there = path.at(at)
            return there and dome.around(*there)

        there = path.at(when)
        if there is None:
            return None
        return self._drawn(way(scene, index, when, step, place, self.camera.project, 2.0 * EDGE * self.camera.size), there[2], light, stir)

    def _large(self, scene, when, large):
        """(what _ball() tells, of the one ball a sound that grows has; [its globe])."""
        found, light, stir = large
        middle, high, around, reach, strong = swell.on_dome(scene, found, when)
        high = swell.tone(high)
        tint = tuple(c / 255.0 for c in s.rgb(high))
        return self._drawn([middle], high, light, stir), [(swell.GLOBE, around, reach, tint, strong)]

    def _drawn(self, places, high, light, stir):
        """_ball()'s: what is at these places, one after the other, as high in the film's room as that."""
        project = self.camera.project
        tint, stir = tuple(c / 255.0 for c in s.rgb(high)), stir if self.object_lines != "none" else 0.0
        stir *= 1.0 - self.camera.lying  # from above, all is over its place on the disc
        zoom = self.camera.size
        ball, edge, thick = dome.BALL * zoom, EDGE * zoom, LINE * zoom
        k, (left, top, _, _), found = self.scale, self.box, []

        def share(opacity):
            return together(opacity, len(places))

        def line(start, end):
            return ("white.png", (start[0] - thick / 2) * k - left, start[1] * k - top, thick * k, (end[1] - start[1]) * k, *tint,
                    share(LINE_LIGHT * stir), (end[0] - start[0]) * k)

        for x, y, z in places:
            (across, up, near), (foot_x, foot, flat) = project(x, y, z), project(x, y, 0.0)
            size, depth, shade, parts = ball * near * k, self.camera.beyond(x, y, z), [], []
            mine = [("ball.png", across * k - left - size / 2, up * k - top - size / 2, size, size, *tint, share(light))]
            if stir > 0.0 and foot - up > CLOSE * edge * near:
                wide = 2.0 * SHADOW * self.camera.focal / dome.DISTANCE * flat
                high = wide * self.camera.slant(x, y)
                shade = [("shadow.png", (foot_x - wide / 2) * k - left, (foot - high / 2) * k - top, wide * k, high * k, *tint, share(SHADOW_LIGHT * stir))]
                hidden = edge * near / (foot - up)  # the part of the line that is behind the ball
                start, end = (across + hidden * (foot_x - across), up + edge * near), (foot_x, foot)
                there, crown = self.camera.beyond(x, y), dome.crown(x, y, self._headphones) if self._listener > 0.0 else 0.0
                enters = project(x, y, crown)[:2]
                if depth > 0.0 or there <= 0.0 and not crown:  # with its ball, beyond the listener or before
                    mine.insert(0, line(start, end))
                elif crown and enters[1] > start[1]:
                    mine.insert(0, line(start, enters))
                    parts.append((True, there, [line(enters, end)]))
                else:
                    parts.append((True, there, [line(start, end)]))
            found.append((shade, parts + [(depth > 0.0, depth, mine)]))
        return found
