"""What is drawn of the scene in one picture, and where: the balls, the speakers' cubes, what is below them, and the
seat, in the order overlay.py puts its controls. Nothing here draws: sheet.py does, stagepainter.py says when.

A speaker stays where it is: all of it but its light is worked out once. A ball is worked out for each picture.
"""

import itertools
import math
import os
import struct
import zlib

import scene as s
import swell
from scene import (
    BALL, BALL_EDGE, CUBE_PICTURE, CUBES, DRIVER_PICTURE, EAR, MAX_OBJECTS, REST, REST_EDGES, SHADOW_LIGHT, STAND_WIDTH,
    STEM_LIGHT,
)

STEM = 200  # panel pixels: the line to the floor is worked out from one that high, as overlay.py's
WHITE, GREY = (255, 255, 255), (214, 222, 235)  # the second: what is below a speaker
BALL_PARTS = ("shadow", "shadow.png"), ("stem", "white.png"), ("ball", "ball.png")  # an object's, in the order they are drawn
SEAT = "seat"  # in place of a number: what goes with no speaker
# A ball that goes far from one picture to the next is drawn all along its way, as a film camera sees what moves fast: seen
# sharp, it would hop. OPEN: the part of the time between two pictures it is seen for, as a film camera's shutter has it.
OPEN, CLOSE, MOST = 0.5, 0.1, 12  # CLOSE: of a ball's width between two of those drawn, at most MOST of them
AROUND = 2  # of the display's pixels kept free around all that is drawn
WAVE = 0.36  # how far a subwoofer's wave goes, in widths of its picture


class Item:
    """One picture at one place: `index` is the object's or speaker's number (MAX_OBJECTS on), or SEAT."""

    __slots__ = ("index", "name", "box", "rule", "opacity", "tint", "high")

    def __init__(self, index, name, box, rule, opacity=1.0, tint=WHITE, high=False):
        self.index, self.name, self.box = index, name, box  # box: (left, top, wide, high), None for what moves
        # "always": it is part of the room; "lit": as light and in the colour the speaker has; "there": it is seen while
        # the speaker is lit, always the same; "ball", "stem", "shadow": an object's
        self.rule, self.opacity, self.tint = rule, opacity, tuple(c / 255.0 for c in tint)
        self.high = high  # whether it goes with a speaker up high


class Stage:
    """All there may be in the room now drawn (scene.use_room()), in pixels of the skin from the panel's corner.

    `how`: {"layout", "cubes", "lines", "object_lines", "wave", "stands", "always", "seat": (kind, opacity), "scale": the
    skin's pixels for each of the panel's}, as Overlay takes them, and "sizes": whether a sound that grows has its globe, "visible":
    shown()'s."""

    def __init__(self, how):
        self.layout, self.scale = how["layout"], how["scale"]
        self.cubes, self._always, self.sizes = how["cubes"], how["always"], how.get("sizes", False)
        lines, self.object_lines, stands = how["lines"], how["object_lines"], how["stands"]
        if s.VIEW == "top":  # seen from above, a line down to the floor is hidden by what it is below
            lines, self.object_lines, stands = False, "none", "none"
        self._lines, self._stood, self._wave = lines, stands if s.FLOATING else "none", how["wave"]
        self._bases = s.bases_of(self.layout.places, self._stood)
        self.cube, self.ball, self._names = CUBES[self.cubes]
        self._subs = [MAX_OBJECTS + number for number in self.layout.subs]
        self.edge = BALL_EDGE * self.ball  # how far the line to the floor stays from a ball's middle
        self._edges = {MAX_OBJECTS + number: s.corner_at(place, self.cube, *s.near_foot(), number in self.layout.subs)[1]
                       for number, place in enumerate(self.layout.places)}
        px = self._px
        self.ball_px = 2 * px(BALL / 2)
        self.line, wide = 2 * max(1, px(1)), 2 * px(BALL * 0.4)
        flat = wide // 2 if s.VIEW != "side" else 2 * max(1, wide // 9)  # as the floor is seen
        self.shade, self.stem = (wide, flat), px(STEM)
        self._low = flat % 2 / 2.0  # so much below the foot of the line its shadow's middle is, as overlay.py's
        self._x, self._y = px(s.PANEL_W) // 2, px(s.PANEL_H) // 2
        self.items = self._ordered(how["seat"])
        self.box = shown(self._around(), how.get("visible"))
        left, top, _, _ = self.box  # the sides of the floor, from the box's corner: no shadow goes beyond
        self.floor = s.sides_of([(x * self.scale - left, y * self.scale - top) for x, y in s.floor_corners()])

    def _px(self, value):
        return int(round(value * self.scale))

    # ---- the speakers, as overlay.py places them: in whole pixels of the skin
    def _after(self, size, zoom, middle):
        """A picture of that size, zoomed (parts of 1) and put there: `middle` is where its own middle goes, but for a
        line, whose foot does."""
        wide, high = max(1, int(round(size[0] * zoom[0]))), max(1, int(round(size[1] * zoom[1])))
        # The panel's middle is a whole pixel: so rounded, it is where a control created there would be.
        across, down = middle[0] - self._x, middle[1] - self._y
        return self._x + int(round(across - wide / 2.0)), self._y + int(round(down - high / 2.0)), wide, high

    def _spot(self, index):
        x, y, z = self.layout.places[index - MAX_OBJECTS]
        return s.project(*s.lifted(x, y, z, self.cube, index in self._subs))

    def _fixed(self, index, picture):
        across, up, near = self._spot(index)
        fit = self.cube / CUBES["glass"][0] if index in self._subs else 1.0
        size = near * picture * fit / BALL
        return self._after((self.ball_px, self.ball_px), (size, size), (across * self.scale, up * self.scale))

    def _pictures(self, index, name):
        """{part: (its picture, its box, rule, opacity, tint)} of a speaker, its rest first."""
        cube, found = self._fixed(index, CUBE_PICTURE), []
        glass, sub = self.cubes == "glass", index in self._subs
        if self._always:
            grey, opaque = REST[self.cubes]
            if not sub:
                look = self._names[-1]
                found.append((look, "%s_%s.png" % (look, name), cube, "always", opaque, grey))
            elif glass:
                found += [("box", "subglass_%s.png" % name, cube, "always", 1.0, WHITE),
                          ("edges", "subedge_%s.png" % name, cube, "always", REST_EDGES, grey)]
            else:
                found.append(("box", "sub_%s.png" % name, cube, "always", 1.0, WHITE))
        if sub:
            if not self._always:
                found.append(("box", ("subglass_%s.png" if glass else "sub_%s.png") % name, cube, "there", 1.0, WHITE))
            found += [("driver", ("bass_%s.png" if self._wave else "bass_nowave_%s.png") % name, self._fixed(index, DRIVER_PICTURE), "lit", 1.0, WHITE),
                      ("edges", ("subedge_%s.png" if glass else "subrim_%s.png") % name, cube, "lit", 1.0, WHITE)]
        else:
            found += [(look, "%s_%s.png" % (look, name), cube, "lit", 1.0, WHITE) for look in self._names]
        return found

    def _below(self, index):
        """What is below a speaker: (its line and the light below it, or its stand and that one's base), each as (picture, box,
        opacity, tint), or None."""
        x, y, z = self.layout.places[index - MAX_OBJECTS]
        _, up, near = self._spot(index)
        kind = None if z > EAR else self._stood
        across, floor = s.stand_foot(x, y, kind) if kind else s.foot(x, y, self._bases)
        line = floor - up - near * self._edges[index]
        if line <= 1.0 or not (kind in ("dark", "light") if kind else self._lines):
            return None
        dark = kind == "dark"
        foot = across * self.scale, floor * self.scale
        flat = near * self.ball / BALL
        thick = flat * STAND_WIDTH * self.shade[0] / self.line if dark else 1.0
        tall = max(0.002, line / STEM)
        bar = self._after((self.line, self.stem), (thick, tall), (foot[0], foot[1] - self.stem * tall / 2.0))
        stem = ("stand.png", bar, 1.0, WHITE) if dark else ("white.png", bar, STEM_LIGHT, GREY)
        if kind:  # between the skin's pixels too: a base ends where the wall does
            base = "base_%s.png" % self.layout.things[index - MAX_OBJECTS]
            return stem, (base, tuple(each * self.scale for each in s.base_box(x, y)), 1.0, s.BASE_RIM[kind])
        across, floor, _ = s.project(x, y, 0.0)
        disc = self._after(self.shade, (flat, flat), (across * self.scale, floor * self.scale + self._low * flat))
        return stem, ("shadow.png", disc, SHADOW_LIGHT, GREY)

    def _ordered(self, seat):
        """All of it in the order it is drawn: an object at a speaker's place is inside its glass, the lines to the floor
        go over the subwoofers, and the seat hides what is below the speakers beyond it."""
        things, places = self.layout.things, self.layout.places
        kind, opacity = seat
        self._seated = shown = kind in s.SEATS and opacity > 0.0
        order = [None] * MAX_OBJECTS + list(range(len(things)))
        if s.VIEW == "side":  # the far speakers first: they are named from the front on
            order = [None] * MAX_OBJECTS + sorted(range(len(things)), key=lambda number: self.layout.places[number][0])
        rows = []  # (index, [its pictures], what is below it, whether the seat hides that)
        for at, number in enumerate(order):
            if number is None:
                rows.append((at, [("ball", "ball.png", None, "ball", 1.0, WHITE)], None, False))
                continue
            index = MAX_OBJECTS + number
            hidden = shown and s.behind_seat(self.layout.places[number], kind)
            below = None if index in self._subs else self._below(index)
            rows.append((index, self._pictures(index, things[number]), below, hidden))
        beyond = [row for row in rows if row[3]] if s.VIEW == "side" else []  # these themselves are behind the seat
        rest = [row for row in rows if row not in beyond]
        by_number = sorted(rows, key=lambda row: row[0])

        def item(index, name, box, rule, light, tint):
            up = index >= MAX_OBJECTS and self.layout.places[index - MAX_OBJECTS][2] > EAR
            return Item(index, name, box, rule, light, tint, up)

        def pictured(group, *parts):
            return [item(index, *more) for part in parts for index, pictures, _, _ in group
                    for named, *more in pictures if named == part]

        def below(hidden, part):
            """The speakers' lines (0), or what is on the floor below them (1), that the seat hides, or not."""
            rule = "always" if self._always else "there"
            # those up high first: a stand and its base are over the line and the light of one right above
            group = sorted(by_number if self._always else rows, key=lambda row: row[0] >= MAX_OBJECTS and places[row[0] - MAX_OBJECTS][2] <= EAR)
            return [item(row[0], row[2][part][0], row[2][part][1], rule, *row[2][part][2:]) for row in group
                    if row[2] and row[3] == hidden]

        def objects(rule, name):
            return [item(index, name, None, rule, 1.0, WHITE) for index in range(MAX_OBJECTS)] * (self.object_lines != "none")

        found = below(True, 1) + pictured(beyond, "box", "driver", "edges") + below(True, 0) + pictured(beyond, "solid", "behind", "glass")
        self._globe = len(found)  # after so many of them comes the globe: around all, so beyond what is in it
        if shown:
            x, y, wide, high = map(self._px, s.SEATS[kind])
            found.append(Item(SEAT, "seat_%s.png" % kind, (x, y, wide, high), "always", opacity))
        found += below(False, 1) * self._always + objects("shadow", "shadow.png") + below(False, 1) * (not self._always)
        found += pictured(rest, "box", "driver", "edges")
        found += below(False, 0) * self._always + objects("stem", "white.png") + below(False, 0) * (not self._always)
        return found + pictured(rest, "solid", "behind", "ball", "glass")

    def _around(self):
        """(left, top, wide, high) around all that is ever drawn, in whole pixels of the skin."""
        boxes = [each.box for each in self.items if each.box]
        reach = self.ball_px * self.ball / BALL
        for x in (-1.0, 1.0):
            for y in (-1.0, 1.0):
                for z in (0.0, 1.0):
                    for at in (s.project(*s.lifted(x, y, z, self.cube)), s.project(x, y, 0.0)):
                        half = reach * at[2]
                        boxes.append((at[0] * self.scale - half, at[1] * self.scale - half, 2 * half, 2 * half))
        if self.sizes:
            boxes += [[each * self.scale for each in (x, y, right - x, foot - y)] for x, y, right, foot in globes(self.cube, self.ball)]
        left, top = (int(min(box[k] for box in boxes)) - AROUND for k in (0, 1))
        return left, top, *(int(max(box[k] + box[k + 2] for box in boxes)) + AROUND + 1 - start for k, start in ((0, left), (1, top)))

    def files(self):
        return sorted({each.name for each in self.items})

    def sheet(self, points, pictures):
        """What draws it, `points` of its own for each of the skin's pixels."""
        from sheet import Sheet
        floor = [(a, b, c * points) for a, b, c in self.floor]
        sheet = Sheet(round(self.box[2] * points), round(self.box[3] * points), pictures, floor)
        if self.sizes:
            (left, top, _, _), k = self.box, self.scale
            sheet.globes(camera()[:4], ((s._CENTRE_X * k - left) * points, (s._CENTRE_Y * k - top) * points, s._FOCAL * k * points), k * points)
        return sheet

    # ---- for each picture
    def quads(self, scene, whens, alone=False, high=True):
        """What is seen at each of those film times, a little apart and in order: [(picture, left, top, wide, high, red,
        green, blue, opacity)] of each, from the box's corner, in the order it is drawn. `alone`: the objects without the
        speakers; `high`: whether the film has anything for the speakers up high."""
        large = larges(scene, whens) if self.sizes else ()
        seen, balls = balls_of(scene, whens, self._ball, self.object_lines == "moving", large)
        if scene.weighed < whens[-1]:
            scene.weigh(whens[-1])
        told, (left, top, _, _) = [], self.box
        for k, when in enumerate(whens):
            looks = scene.looks(when, 1)
            volumes = looks[0] if looks else None
            lit, quads = {}, []
            whole = self._large(scene, when, large[k]) if large and large[k] else None
            for number, each in enumerate(self.items):
                index, rule = each.index, each.rule
                if whole and number == self._globe:
                    quads.append(whole.pop("globe"))
                    if whole.pop("beyond"):  # the seat hides its ball too, and what is below it
                        quads.extend((name, *whole.pop(rule)) for rule, name in BALL_PARTS if rule in whole)
                if whole and rule in whole:  # with the first there is of its kind
                    quads.append((each.name, *whole.pop(rule)))
                if index is not SEAT and index < MAX_OBJECTS:
                    ball = balls.get(index)
                    part = ball and ball[k] and ball[k].get(rule)
                    for one in part or ():
                        quads.append((each.name, *one))
                    continue
                if index is not SEAT and (alone or each.high and not high and self._always):
                    continue
                opacity, tint = each.opacity, each.tint
                if rule != "always":
                    if index not in seen or volumes is None:
                        continue
                    light = lit.get(index)
                    if light is None:
                        light = lit[index] = s.heard(volumes[index - MAX_OBJECTS])
                    if light[0] <= 0.0:
                        continue
                    if rule == "lit":
                        opacity, tint = light[0], light[1:]
                x, y, wide, tall = each.box
                quads.append((each.name, x - left, y - top, wide, tall, *tint, opacity))
            told.append(quads)
        return told

    def _ball(self, scene, index, when, light, stir, step):
        """{rule: [(left, top, wide, high, red, green, blue, opacity)]} of an object then, `step` seconds before the next
        picture: once, or all along its way if it goes fast (OPEN)."""
        places = way(scene, index, when, step, lambda at: scene.place(index, at),
                     lambda *place: s.project(*s.lifted(*place, self.cube)), 2.0 * self.edge)
        found = {}
        for place in places:
            for rule, (*part, opacity) in self._seen(scene, place, light, stir).items():
                found.setdefault(rule, []).append((*part, together(opacity, len(places))))
        return found or None

    def _large(self, scene, when, large):
        """{rule: ...} of the one ball a sound that grows has, and its "globe" (globe.py)."""
        found, light, stir = large
        middle, around, reach, strong = swell.in_room(scene, found, when, self.cube, self.ball)
        parts = self._seen(scene, middle, light, stir, swell.tone(middle[2] / scene.peak))
        parts["globe"] = swell.GLOBE, around, reach, parts["ball"][4:7], strong
        parts["beyond"] = self._seated and s.beyond_seat(middle)
        if self.object_lines == "none":
            parts = {rule: part for rule, part in parts.items() if rule not in ("stem", "shadow")}
        return parts

    def _seen(self, scene, place, light, stir, tone=None):
        """{rule: ...} of a ball at that place; `tone`: another height's colour."""
        x, y, z = place
        k, (left, top, _, _) = self.scale, self.box
        across, up, near = s.project(*s.lifted(x, y, z, self.cube))
        line_x, below, _ = s.project(x, y, 0.0)
        floor = below
        if abs(x) > s.BESIDE or abs(y) > s.BESIDE:
            line_x, floor = s.foot(x, y, self._bases)
        tint = tuple(c / 255.0 for c in s.rgb(z / scene.peak if tone is None else tone))
        part = near * self.ball / BALL
        middle, size = across * k - left, self.ball_px * part
        found = {"ball": (middle - size / 2, up * k - top - size / 2, size, size, *tint, light)}
        line = floor - up - near * self.edge
        if stir > 0.0 and line > 1.0 and (z > EAR or s.FLOATING):  # in the high room all of them are up in the air
            tall, wide, high = self.stem * max(0.002, line / STEM), self.shade[0] * part, self.shade[1] * part
            found["stem"] = line_x * k - left - self.line / 2, floor * k - top - tall, self.line, tall, *tint, STEM_LIGHT * stir
            found["shadow"] = middle - wide / 2, below * k - top + self._low * part - high / 2, wide, high, *tint, SHADOW_LIGHT * stir
        return found


def camera():
    """How the room now drawn is seen (scene.project()), in its own units: (the eye, and how far to the right, up and ahead of it
    a ray goes, so that what a point of the panel shows is on eye + t * (ahead + right * x + up * y); how far to the right, up and
    ahead each point is: 9 numbers, row after row, and 3 more to add)."""
    sy, cy, sp, cp = math.sin(s._YAW), math.cos(s._YAW), math.sin(s._PITCH), math.cos(s._PITCH)
    rows = (cy, -sy, 0.0), (sy * sp, cy * sp, cp), (sy * cp, cy * cp, -s._LENS * sp)
    shift = 0.0, -s._LOOK_Z * cp, s._DISTANCE + s._LOOK_Z * sp

    def cross(a, b):
        return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]

    ways = cross(rows[1], rows[2]), cross(rows[2], rows[0]), cross(rows[0], rows[1])
    size = sum(a * b for a, b in zip(rows[0], ways[0]))
    right, up, ahead = (tuple(each / size for each in way) for way in ways)
    eye = tuple(-(right[k] * shift[0] + up[k] * shift[1] + ahead[k] * shift[2]) for k in range(3))
    return eye, right, up, ahead, (*rows[0], *rows[1], *rows[2]), shift


def shown(box, visible):
    """That box without what Kodi has no room for: `visible` is (left, top, right, bottom) of all it can show, in the skin's pixels from
    the panel's corner. The fewer points a picture has, the finer they may be."""
    if not visible:
        return box
    left, top = (max(box[k], visible[k]) for k in (0, 1))
    return left, top, min(box[0] + box[2], visible[2]) - left, min(box[1] + box[3], visible[3]) - top


def globes(cube, ball):
    """[(left, top, right, bottom)] in the panel's pixels: of globes around sounds that grow, the farthest from the room's middle among them."""
    *_, turn, shift = camera()
    rows = turn[:3], turn[3:6], turn[6:]

    def dot(a, b):
        return sum(x * y for x, y in zip(a, b))

    found = []
    for middle, reach in swell.farthest(cube, ball):
        at, ends = [dot(row, middle) + more for row, more in zip(rows, shift)], []
        for row, here in zip(rows, at[:2]):  # where the ways from the eye only touch it
            a, b, c = (x - reach * reach * y for x, y in ((at[2] * at[2], dot(rows[2], rows[2])), (here * at[2], dot(row, rows[2])), (here * here, dot(row, row))))
            root = math.sqrt(b * b - a * c)
            ends.append((s._FOCAL * (b - root) / a, s._FOCAL * (b + root) / a))
        (left, right), (low, high) = ends
        found.append((s._CENTRE_X + left, s._CENTRE_Y - high, s._CENTRE_X + right, s._CENTRE_Y - low))
    return found


def of(how):
    """The Stage for that: the room's, the binaural view's (domestage.Dome), or the heat map's in either (heatstage.stage())."""
    if how.get("heat"):
        from heatstage import stage
        return stage(how)
    if how.get("dome"):
        from domestage import Dome
        return Dome(how)
    return Stage(how)


def reach(how):
    """Two times (left, top, right, bottom), in the panel's pixels: of the room with its speakers, or of the binaural view's sphere with
    its listener; and of all that may be drawn, be it a ball in a corner. Globes are left out: the few that go farther than that are not
    worth a smaller room."""
    drawn = of(dict(how, scale=2.0, sizes=False))
    left, top, wide, high = (each / 2.0 for each in drawn.box)
    within, around = [], [(left, top), (left + wide, top + high)]
    if how.get("dome"):
        import dome

        x, y, across, tall = dome.HEADS[how["dome"]]
        within += [*dome.Camera(how["dome"]).edge(), (x, y), (x + across, y + tall)]
    else:
        across, deep, tall = s.room_box()
        within += [s.project(x, y, z)[:2] for x in (-across, across) for y in (-deep, deep) for z in (0.0, tall)]
    if isinstance(drawn, Stage):
        # The subwoofers' waves are far smaller than their pictures: so not drawn.box, which has all of these.
        around = [(x / 2.0, y / 2.0) for each in drawn.items if each.box and not each.name.startswith("bass_")
                  for x, y in (each.box[:2], (each.box[0] + each.box[2], each.box[1] + each.box[3]))]
        for x, y, z in itertools.product((-1.0, 1.0), (-1.0, 1.0), (0.0, 1.0)):
            across, down, near = s.project(*s.lifted(x, y, z, drawn.cube))
            half = drawn.ball * near
            around += [(across - half, down - half), (across + half, down + half)]
        radius = WAVE * DRIVER_PICTURE * s._DISTANCE / s._FOCAL_MADE if how["wave"] else 0.0
        for number, place in enumerate(drawn.layout.places):
            grounded = number in drawn.layout.subs
            x, y, near = s.project(*s.lifted(*place, drawn.cube, grounded))
            for corner in itertools.product((-1, 1), repeat=3):
                right, down = s.corner_at(place, drawn.cube, *corner, grounded)
                within.append((x + right * near, y + down * near))
            for turn in range(8 if grounded else 0):
                right, ahead = radius * math.sin(turn * math.pi / 4), radius * math.cos(turn * math.pi / 4)
                around.append(s.project(place[0] + right, place[1] + ahead / s._DEPTH, 0.0)[:2])
    return tuple(tuple(least(each[n] for each in points) for least, n in ((min, 0), (min, 1), (max, 0), (max, 1))) for points in (within, within + around))


def larges(scene, whens):
    """For balls_of(), of each of those film times: [the sound that grows then (swell.Large), how opaque its ball is, how much on its
    way], None if there is none."""
    scene.advance(whens[0])
    return [found and [found, 0.0, 0.0] for found in map(scene.large, whens)]


def balls_of(scene, whens, ball, stirred, large=()):
    """(what is seen at those film times, a little apart and in order: scene.visible(), {object: [`ball(scene, index, when,
    how opaque, how much on its way, seconds between two)` of each, None while it is not seen]}). `stirred`: whether it matters
    how much it is on its way. `large`: larges()'s; the objects that are in such a sound give way to its one ball, whose light
    is told there."""
    first, last, count = whens[0], whens[-1], len(whens)
    step = (last - first) / (count - 1) if count > 1 else 1 / 24.0
    scene.advance(first)
    seen, balls = scene.visible(first), {}
    if last > first:  # one that comes up meanwhile is there from the right picture on
        scene.advance(last)
        seen |= scene.visible(last)
    for index in sorted(seen):
        if index < MAX_OBJECTS:
            lights = scene.lights(index, first, step, count)
            if any(light[0] > 0.0 for light in lights):
                stirs = scene.stirs(index, first, step, count) if stirred else None
                for k, one in enumerate(large):
                    part = one and one[0].parts.get(index)
                    if part:
                        one[1] = max(one[1], lights[k][0] * (1.0 - (1.0 - part) ** 2))
                        stirs = list(stirs or [1.0] * count)
                        one[2] = max(one[2], stirs[k] if lights[k][0] > 0.0 else 0.0)
                        lights[k], stirs[k] = (lights[k][0] * (1.0 - part * part),), stirs[k] * (1.0 - part * part)
                balls[index] = [ball(scene, index, when, light[0], stirs[k] if stirs else 1.0, step) if light[0] > 0.0 else None
                                for k, (when, light) in enumerate(zip(whens, lights))]
    return seen, balls


def way(scene, index, when, step, place, project, wide):
    """Where an object is drawn in the picture of that film time, `step` seconds before the next one: once, or all along its
    way if it goes fast (OPEN). `place(when)`: where it is; `project(*place)`: where that is seen; `wide`: a ball there."""
    there, half = place(when), OPEN * step / 2.0
    if there is None:
        return []
    first, last = place(when - half), place(when + half)
    if first and last and first != last and not scene.jumps(index, when - half, when + half):
        (ax, ay, near), (bx, by, _) = project(*first), project(*last)
        count = min(MOST, 1 + int(math.hypot(bx - ax, by - ay) / (near * wide * CLOSE)))
        if count > 1:
            return [tuple(a + (b - a) * (k + 0.5) / count for a, b in zip(first, last)) for k in range(count)]
    return [there]


def together(opacity, count):
    """How opaque each of so many is, one over the other, for all of them to be as opaque as that."""
    return opacity if count < 2 else 1.0 - (1.0 - min(0.98, opacity)) ** (1.0 / count)


def read_png(path):
    """(wide, high, its points as red, green, blue, opacity, a byte each) of one of the add-on's pictures."""
    with open(path, "rb") as file:
        data = file.read()
    at, packed, wide, high = 8, [], 0, 0
    while at < len(data):
        size, kind = struct.unpack_from(">I4s", data, at)
        if kind == b"IHDR":
            wide, high, bits, colour, _, _, woven = struct.unpack_from(">IIBBBBB", data, at + 8)
            if (bits, colour, woven) != (8, 6, 0):
                raise ValueError("%s: another kind of PNG" % os.path.basename(path))
        elif kind == b"IDAT":
            packed.append(data[at + 8 : at + 8 + size])
        at += 12 + size
    lines, long, before = zlib.decompress(b"".join(packed)), 4 * wide, bytes(4 * wide)
    found = []
    for start in range(0, high * (long + 1), long + 1):
        kind, line = lines[start], lines[start + 1 : start + 1 + long]
        if kind:
            line = _line(kind, bytearray(line), before)
        found.append(line)
        before = line
    return wide, high, b"".join(found)


def _line(kind, line, above):
    """A line of a PNG as it is, that is told by what is before and above it."""
    if kind == 2:
        return bytes((value + up) & 255 for value, up in zip(line, above))
    for k, value in enumerate(line):
        left, up, corner = (line[k - 4], above[k], above[k - 4]) if k > 3 else (0, above[k], 0)
        if kind == 1:
            more = left
        elif kind == 3:
            more = (left + up) // 2
        else:
            guess = left + up - corner
            _, _, more = min((abs(guess - left), 0, left), (abs(guess - up), 1, up), (abs(guess - corner), 2, corner))
        line[k] = (value + more) & 255
    return bytes(line)
