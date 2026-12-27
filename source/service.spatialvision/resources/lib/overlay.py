"""Draw the scene over the film: its balls and cubes, in the room of panel.py.

Kodi lets add-ons at its controls only at the start of each GUI frame, and each
animation effect given costs it time. So the objects are not moved frame by
frame: each is given its way for the next seconds, as far as the film is known,
as Kodi animations, and is called upon again before that runs out. Kodi then
draws every frame itself, between the pixels too. A way is as few straight
pieces as keep it within half a pixel of where the object really is.

A ball, its line and its shadow are three controls, hence three calls that Kodi
may take in different frames: they would move apart. So each object has two
sets of them. The one not shown is given what comes next, in as many frames as
that takes; then a single call, a window property all animations depend on,
swaps the sets and starts the new one, the whole of it in the same frame.

A speaker never moves: it is made where it stands, as big as it is drawn, and
its animations only light it.
"""

import math
import threading
import time

import xbmcgui

import scene as scene_module  # "scene" is the Scene in many places here

from panel import (
    APPEARING, CLEAR, EQ_PART, GO, LOADING_FADE, LOADING_MOST, MOVING, OBJECT, PARK, PARKED, REVEALED, SHOWN, SPEAKER,
    WHITE, Job, Panel, View, argb,
)
from scene import (
    BALL, BALL_EDGE, CUBE_PICTURE, CUBES, DRIVER_PICTURE, EAR, MAX_OBJECTS, REST, REST_EDGES, SHADOW_LIGHT, STAYS,
    STAND_WIDTH, STEM_LIGHT, Layout, STANDARD, corner_at, lifted, project, rgb,
)

STEM = 200  # the line to the floor as created; zoomed to the height it needs

LEVEL_STEP = 1 / 24.0  # seconds between two looks at where an object is and how loud
WAY_MOST = 2.5  # seconds an object's way lasts at the most, if that much is known
SPEAKER_WAY = 2.5  # and a speaker's
EXTRA, EXTRA_MOST = 0.35, 1.0  # seconds an object goes on its way after it should have had the next one;
# as much at the most, while the calls cannot keep up (see _strain): a ball that moves must never stop
AHEAD = 0.3  # seconds before it begins that a way is worked out and its calls queued
TOLERANCE = 1.0  # screen pixels a way may be off where the object really is, or its size (twice that
# at the most while the calls cannot keep up, as the opacities' below)
COLOUR_OFF = 0.05  # of the height, by which the colour may bend away from a straight change
# In one call at the most, a longer way is cut short: as many as take Kodi some 8 % of a GUI frame (some
# 45 microseconds each), within these bounds.
EFFECTS_LEAST, EFFECTS_MOST, CALL_SHARE, EFFECT_TIME = 30, 60, 0.08, 45e-6
LEVEL_RISE = 0.07  # of opacity between two steps: a sound that sets in
LEVEL_OFF = 0.08  # of opacity, or of a colour, by which what is drawn may differ
SPEAKER_RISE, SPEAKER_OFF = 0.1, 0.1  # the same for a speaker: its light changes all the time
LEAD = 3  # GUI frames between giving a set its way and showing it, at the least
LATE = 2  # GUI frames after its start from which on a way not begun is worked out anew
PLAN_TIME = 0.015  # seconds of working out ways in one round, at the most: then the calls are made
BACKLOG = 6  # frames' openings of calls queued, from which on no more ways are worked out for now
MARGIN_TIME = 0.004  # seconds before a GUI frame from which on it is too late for it
TRAIL = 2.0  # 1080p pixels an object may be behind its place before it is given another way
EMPTY = 1.5  # seconds without any object before the last ones are taken away
WEIGH_EVERY = 0.2  # seconds of the film heard that are weighed at once, when nothing waits for it
MOVES = 12.0  # screen pixels a second from which on an object is on its way
STIR, STIR_TIME = 0.01, 0.25  # of the room's size, in so many seconds: an object still so far moves

HOME = 10000
# SHOWN: the sets now shown, as "_go__3a__7b_": set a of object 3 and set b of object 7 (panel.py).
UNPARKED = "!String.Contains(Window(Home).Property(%s),parked)" % PARKED
# What is given while the room is made unseen: it comes in, all of it at once, as the scene is shown.
APPEAR = ("conditional", "condition=%s reversible=false effect=fade start=0 end=100 time=%d" % (
    REVEALED, round(1000 * LOADING_FADE)))

GREY = (214, 222, 235)  # what is below a speaker
UNSEEN = ["effect=fade start=0 end=0 time=0"]
SEEN = "0xFFFFFFFF"


def _ms(seconds):
    return int(round(1000 * seconds))


def _fade(start, end, seconds, delay=0.0, tints=(WHITE, WHITE)):
    return "effect=fadediffuse start=%s end=%s time=%d delay=%d" % (
        argb(start, tints[0]), argb(end, tints[1]), _ms(seconds), _ms(delay),
    )


def _bend(lights, first, last, off=LEVEL_OFF):
    """The legs of a line from one step to another, bent so that it keeps to those between."""
    if last == first:
        return []
    worst, at = off, None
    for channel, (start, stop) in enumerate(zip(lights[first], lights[last])):
        slope = (stop - start) / (last - first)
        for k in range(first + 1, last):
            off = abs(lights[k][channel] - start - slope * (k - first))
            if off > worst:
                worst, at = off, k
    if at is None:
        return [(first, last, False)]
    return _bend(lights, first, at, off) + _bend(lights, at, last, off)


def _legs(lights, rise=LEVEL_RISE, off=LEVEL_OFF):
    """How to go from step to step: (legs, what to start from, how many steps that covers).

    A leg is (first step, last step, whether at once). Each becomes a fade; they
    multiply, and none can exceed 1: a rise is a fade from less than 1 up to 1,
    and what it lacks at first is made up for by what all start from. That can
    not exceed 1 either, so the last steps may have to be left to the next set.
    """
    legs, since = [], 0
    for k in range(1, len(lights)):
        if lights[k][0] > lights[k - 1][0] + rise:
            legs += _bend(lights, since, k - 1, off) + [(k - 1, k, True)]
            since = k
    legs += _bend(lights, since, len(lights) - 1, off)

    whole = lights[0]
    for number, (first, last, _) in enumerate(legs):
        grown = []
        for was, start, stop in zip(whole, lights[first], lights[last]):
            if stop > start:
                # Once faded to nothing, no factor brings it back.
                was = was * stop / start if start else float("inf") if was else stop
            grown.append(was)
        if max(grown) > 1.0 + off:
            return legs[:number], whole, first + 1
        whole = grown
    return legs, whole, len(lights)


def _fades(lights, legs, whole, tints):
    """The effects that light a control that way, turning from one tint to the other meanwhile."""
    tinted = LEVEL_STEP * (len(lights) - 1) if tints[0] != tints[1] else 0.0
    effects = [_fade(whole, whole, tinted, 0.0, tints)]
    for first, last, at_once in legs:
        pairs = [(start, stop, max(start, stop) or 1.0)
                 for start, stop in zip(lights[first], lights[last])]
        if at_once or any(abs(start - stop) > 0.01 for start, stop, _ in pairs):
            effects.append(_fade(
                [start / top for start, _, top in pairs], [stop / top for _, stop, top in pairs],
                0.001 if at_once else LEVEL_STEP * (last - first),
                LEVEL_STEP * last - 0.001 if at_once else LEVEL_STEP * first,
            ))
    return effects


def _recolour(tints, changes, off=LEVEL_OFF):
    """(the tints to turn between, the effects that then change the colour piece by piece as
    `changes` [(from, until, colour then)] in seconds have it, how many of those they cover).

    Fades multiply, and none can exceed 1: where a channel rises, it is faded up to 1 from less, and
    the tints make up for what it lacks before. They cannot exceed 1 either: the first may only be
    cut down by `off`, and the last changes may have to be left out. A channel faded to nothing stays
    so, whatever comes after: none goes below 1 of 255 here.
    """
    was, grown, effects = [max(c, 1) for c in tints[1]], (1.0, 1.0, 1.0), []
    for done, (start, end, colour) in enumerate(changes):
        colour = [max(c, 1) for c in colour]
        if max(abs(a - b) for a, b in zip(was, colour)) <= 255 * off:
            continue
        tops = [max(a, b) for a, b in zip(was, colour)]
        more = [part * top / a for part, top, a in zip(grown, tops, was)]
        if any(max(c, 1) * part > 255.5 for c, part in zip(tints[1], more)) or any(
                c - 255.0 / part > 255 * off for c, part in zip(tints[0], more)):
            changes = changes[:done]
            break
        grown = more
        effects.append(_fade((1.0, *(a / top for a, top in zip(was, tops))),
                             (1.0, *(b / top for b, top in zip(colour, tops))), max(end - start, 0.001), start))
        was = colour
    tints = [tuple(c if part == 1.0 else min(255, int(round(max(c, 1) * part))) for c, part in zip(tint, grown))
             for tint in tints]
    return tints, effects, len(changes)


def _keep(times, rows, tolerance, forced=()):
    """Which samples to keep, so that between two of them a straight line, in time, is never further
    than `tolerance` from any sample between; `rows` are tuples of numbers, each kept within it."""
    keep = {0, len(times) - 1} | set(forced)
    order = sorted(keep)
    waiting = list(zip(order, order[1:]))
    while waiting:
        first, last = waiting.pop()
        if last - first < 2:
            continue
        t0, span = times[first], times[last] - times[first]
        a, b = rows[first], rows[last]
        worst, at = tolerance, None
        for k in range(first + 1, last):
            part = (times[k] - t0) / span if span > 0 else 0.0
            for value, p, q in zip(rows[k], a, b):
                off = abs(value - p - (q - p) * part)
                if off > worst:
                    worst, at = off, k
        if at is not None:
            keep.add(at)
            waiting += [(first, at), (at, last)]
    return sorted(keep)


def _straight(points, off):
    """How long the height stays within `off` of a straight change from the first point on: the
    colour turns as one straight line over a way."""
    t0, z0 = points[0][0], points[0][1][2]
    low, high, last = -math.inf, math.inf, t0
    for t, place in points[1:]:
        span = t - t0
        if span <= 0:
            continue
        slope = (place[2] - z0) / span
        if not low - 1e-9 <= slope <= high + 1e-9:
            return last  # a line to this one misses one before it
        last = t
        low, high = max(low, (place[2] - off - z0) / span), min(high, (place[2] + off - z0) / span)
        if low > high:
            return last  # no line to one after this can hold them all
    return math.inf


class _Part:
    """One control, created where it is drawn from, and only ever animated from there."""

    def __init__(self, control):
        self.control = control
        self.ready = False  # made visible: from then on its animations decide
        self.sent = None  # the effects it was last given
        self.next = None  # those worked out for now

    def give(self, what):
        """The call that gives it its animations: (them, the effects they are made of)."""
        animations, effects = what
        self.control.setAnimations(animations)
        self.sent = effects

    def show(self, _):
        """Made seen: it was created CLEAR, see Panel._add()."""
        self.control.setColorDiffuse(SEEN)
        self.ready = True


class _Set:
    """A ball, cube or the subwoofer's driver, the line to the floor and its shadow.

    A speaker's cube has the pictures of its look, of which some are shown.
    """

    def __init__(self, token, pictures, stem, shadow, absent, below=((STEM_LIGHT, GREY), (SHADOW_LIGHT, GREY))):
        self.token = token
        self.below = below  # of a speaker: (opacity, colour) of that line, and of its shadow
        shown = "String.Contains(Window(Home).Property(%s),%s)" % (SHOWN, token)
        # Not reversible: an animation is over at once when its set is swapped out.
        self._while_shown = "condition=%s reversible=false " % shown
        self._hide = ("conditional", "condition=!%s reversible=false %s" % (shown, UNSEEN[0]))
        self.pictures = pictures
        self.lined = stem is not None  # whether it has a line to the floor, and a shadow
        self.stem, self.shadow = (stem, shadow) if self.lined else (absent, absent)
        self.parts = (*pictures.values(), *((stem, shadow) if self.lined else ()))
        self.speed = 0.0  # pixels a second, at the most
        self.since, self.lit = 0.0, (False,)  # its film time, and whether it is seen, step by step
        self.until = 0.0  # the film time its way ends
        self.moving = False  # whether it is on its way when that ends
        self.counted = False  # its way ran out, and that was counted

    def is_lit(self, when):
        """Whether it is seen at that film time, once it is shown."""
        return self.lit[min(max(0, int((when - self.since) / LEVEL_STEP)), len(self.lit) - 1)]

    def animations(self, effects):
        return [("conditional", self._while_shown + effect) for effect in effects] + [self._hide]


class _Rest:
    """What a speaker is while nothing is heard of it (« Enceintes au repos » shown): below its two sets,
    part of the room, never called while the film plays."""
    lined = False

    def __init__(self, pictures):
        self.pictures = pictures


class _Slot:
    """One object: the set that is shown, and the one that takes over next."""

    def __init__(self, name, sets, rest=None):
        self.name = name  # of the speaker, None for an object
        self.sets = sets
        self.drawn = [rest] * bool(rest) + sets  # all it has, in the order it is drawn
        self.front = None  # the set shown, None when the object is not there
        self.swap = None  # (film time, set) of the next one, its calls all made
        self.job = None  # the calls of the next one, while they are being made
        self.due = 0.0  # film time from which on it needs another way
        self.together = False  # a subwoofer: its ways are worked out and shown with the others', see _plan()


class Overlay(Panel):
    _held = False  # the doorstop may look before all is made

    def __init__(self, media_dir, view=None, cubes="glass", lines=True, alone=False, object_lines="all", wave=True,
                 stands="none", always=False, high=True):
        view = view or View()
        self._swapping = threading.Lock()  # see _turn()
        super().__init__(media_dir, view)
        self.layout = view.layout or Layout(STANDARD)
        if scene_module.VIEW == "top":  # seen from above, a line down to the floor is hidden by what it is below
            lines, object_lines, stands = False, "none", "none"
        self.alone = alone  # whether only the objects are shown, without speakers
        self._always = always  # « Enceintes au repos »: whether they are seen with nothing to play too
        # Whether this film has anything for the speakers up high: a multichannel one has not, and they are not
        # shown then, always or not.
        self.high = high
        # What is part of the room and never called while the film plays, but goes with the speakers when only the
        # objects are shown, or those up high: [(control, its colour, whether of one up high)], and which are seen
        # now (_lasting_wanted()). Told once the film is known.
        self._lasting, self._lasting_seen = [], self._lasting_wanted()
        # Whether the speakers overhead have one to the floor, and which of the objects: "none",
        # "moving" or "all".
        self._lines, self._object_lines = lines, object_lines
        # « Pieds des enceintes »: in the high room, a stand under each speaker at ear height, up in the air there:
        # its line to the floor and its shadow, dark or as those of a speaker up high.
        self._stood = stands if scene_module.FLOATING else "none"
        self._bases = scene_module.bases_of(self.layout.places, self._stood)
        self._wave = wave  # « Onde des caissons »: the subwoofers' rings on the floor, in their driver's picture
        self._home = xbmcgui.Window(HOME)
        self.look = None  # no heat map; "cubes" once the cubes are to look otherwise: see set_cubes()
        self.cubes = cubes
        self.cube, self.ball, self._names = CUBES[cubes]
        things = self.layout.things
        self._subs = [MAX_OBJECTS + number for number in self.layout.subs]
        # How far the line to the floor has to stay from a thing's middle: it would show through.
        self.edges = [BALL_EDGE * self.ball] * MAX_OBJECTS + [
            corner_at(place, self.cube, *scene_module.near_foot(), number in self.layout.subs)[1]
            for number, place in enumerate(self.layout.places)
        ]
        self._ball_px = 2 * self._px(BALL / 2)
        line, wide = 2 * max(1, self._px(1)), 2 * self._px(BALL * 0.4)
        flat = wide // 2 if scene_module.VIEW != "side" else 2 * max(1, wide // 9)  # as the floor is seen
        # Where the moving pictures are created: at the panel's centre, and zoomed and slid from there.
        self._at = {
            "ball": (self.x - self._ball_px // 2, self.y - self._ball_px // 2, self._ball_px, self._ball_px),
            "stem": (self.x - line // 2, self.y - self._px(STEM), line, self._px(STEM)),
            "shadow": (self.x - wide // 2, self.y - flat // 2, wide, flat),
        }
        # A part that is not there: never added, never called.
        self._absent = _Part(xbmcgui.ControlImage(0, 0, 1, 1, self._file("white.png"), colorDiffuse=CLEAR))
        self.slots = []
        for index in range(MAX_OBJECTS + len(things)):
            name = things[index - MAX_OBJECTS] if index >= MAX_OBJECTS else None
            self.slots.append(_Slot(name, [self._set(index, name, side) for side in "ab"],
                                    self._rest(index, name) if name and always else None))
        for index in self._subs:
            self.slots[index].together = True
        self._sub_effects = 0.0  # effects a subwoofer's way has, about: see _plan()
        # The seat hides the lines and shadows of the speakers beyond it (scene.behind_seat()).
        behind = {index for index in range(MAX_OBJECTS, len(self.slots))
                  if self.seat and scene_module.behind_seat(self.layout.places[index - MAX_OBJECTS], view.seat_kind)}
        # What is below the speakers goes with each: seen while it is (_set()). With those always shown it is part
        # of the room, as the seat is, never called while the film plays: {index: (stem, shadow)}
        self.stands = self._stands() if always else {}
        # In the order they are drawn: an object at a speaker's place is inside its glass. The lines to
        # the floor go over the subwoofers, as the web page draws them: never cut by a box on the floor.
        slots = list(self.slots)
        if scene_module.VIEW == "side":  # the far speakers first: they are named from the front on
            slots.sort(key=lambda slot: (slot.name is not None, slot.name and self.layout.places[self.layout.things.index(slot.name)][0]))
        sets = [each for slot in slots for each in slot.drawn]
        hidden = [each for index in sorted(behind) for each in self.slots[index].drawn]
        seen = [each for each in sets if each not in hidden]
        # What is below the speakers: those up high first, a stand and its base are over the line and the light of one
        # right above.
        low = lambda index: index >= MAX_OBJECTS and self.layout.places[index - MAX_OBJECTS][2] <= EAR  # noqa: E731
        around = {id(each) for index, slot in enumerate(self.slots) if low(index) for each in slot.drawn}
        lined = lambda group, name: [getattr(each, name).control  # noqa: E731
                                     for each in sorted(group, key=lambda each: id(each) in around) if each.lined]
        stood = lambda behind_seat, part: [  # noqa: E731
            pair[part] for index, pair in sorted(self.stands.items(), key=lambda item: (low(item[0]), item[0]))
            if (index in behind) == behind_seat]
        beyond = hidden if scene_module.VIEW == "side" else []  # from the side, these speakers themselves are behind the seat
        pictured = lambda *names, group=None: [  # noqa: E731
            each.pictures[name].control for name in names for each in (sets if group is None else group)
            if name in each.pictures and (group is not None or each not in beyond)]
        self._add(under=[*stood(True, 1), *lined(hidden, "shadow"), *pictured("box", "driver", "edges", group=beyond),
                         *stood(True, 0), *lined(hidden, "stem"), *pictured("solid", "behind", "glass", group=beyond)], over=[
            *stood(False, 1), *lined(seen, "shadow"), *pictured("box", "driver", "edges"), *stood(False, 0),
            *lined(seen, "stem"), *pictured("solid", "behind", "ball", "glass"),
        ])

        self.bass = False  # whether the subwoofer is there
        self._shown = ""
        self._cost = 0.001  # seconds it takes to work out one object's way
        self._weighing = 0.001  # and to weigh the speakers' volumes
        self._held = False
        self._still = 0.0  # the film time it is held at
        self._empty_since = None
        self._swaps = self._late = self._ran_out = self._ways = self._way_effects = 0
        self._complete_at = None  # when all that sounds was first shown
        self._queued = [0, 0]  # effects queued, rounds: to tell how far behind the calls are
        self._worked = 0.0  # seconds of this thread's time spent in draw()
        self._parked = False  # put aside by park()
        # How far the calls are behind, 0 to 1: the ways are then coarser (_loose), go on longer (_extra).
        self._strain, self._loose, self._extra = 0.0, 1.0, EXTRA
        self._effects_most = EFFECTS_MOST
        self._to_park = None  # controls not in a set that cannot be hidden by PARKED so far
        self._thread = None  # this thread's time when it first drew: how busy it is, all in all
        # While the room is made, unseen: "hidden", then "coming" while it fades in, None once it is as ever.
        self._loading = "hidden" if self.loading else None
        self._frozen = None  # the film time it is made at meanwhile, as if the film were paused there
        self._film = 0.0  # and the film's own time, meanwhile
        self._frozen_held = False  # whether the film was paused then
        self._loading_since = self._opened

    # -- the controls --------------------------------------------------------------------------

    def _spot(self, index):
        """Where a speaker is drawn: (across, up, near). A subwoofer is on the floor in every room."""
        return project(*lifted(*self.layout.places[index - MAX_OBJECTS], self.cube, index in self._subs))

    def _after(self, rect, zoom, slide):
        """Where a control created at `rect` is drawn once zoomed (in %) about the panel's centre, then
        slid: in whole pixels, its centre within half a pixel."""
        x, y, w, h = rect
        zx, zy = zoom[0] / 100.0, zoom[1] / 100.0
        cx = self.x + (x + w / 2.0 - self.x) * zx + slide[0]
        cy = self.y + (y + h / 2.0 - self.y) * zy + slide[1]
        wide, high = max(1, int(round(w * zx))), max(1, int(round(h * zy)))
        return int(round(cx - wide / 2.0)), int(round(cy - high / 2.0)), wide, high

    def _fixed(self, index, picture, name, colour=CLEAR):
        """A speaker's picture, made where it is drawn and as big."""
        across, up, near = self._spot(index)
        size = self._cube_size(index, near, picture)
        return self._image(*self._after(self._at["ball"], (size, size), self._place(across, up)), name,
                           colorDiffuse=colour)

    def _lasting_wanted(self):
        """(whether what is always shown of the speakers around the seat is seen now, and of those up high)."""
        return not self.alone, not self.alone and bool(self.high)

    def _last(self, make, colour, index):
        """The control `make` makes in that colour: part of the room, seen with the speaker (_show_lasting())."""
        colour, up = "0x" + colour, self.layout.places[index - MAX_OBJECTS][2] > EAR
        control = make(colour if self._lasting_seen[up] else CLEAR)
        self._lasting.append((control, colour, up))
        return control

    def _show_lasting(self):
        """Whether only the objects are shown, and whether the film has sound up high, is known once the film
        is: what goes with the speakers follows."""
        was, self._lasting_seen = self._lasting_seen, self._lasting_wanted()
        self._later([(control.setColorDiffuse, colour if self._lasting_seen[up] else CLEAR)
                     for control, colour, up in self._lasting if was[up] != self._lasting_seen[up]])

    def _rest(self, index, name):
        """A speaker with nothing to play, always shown: its cube in grey, a subwoofer's box as it is, unlit."""
        grey, opaque = REST[self.cubes]
        if index not in self._subs:
            look = self._names[-1]
            pictures = {look: ("%s_%s.png" % (look, name), opaque, grey)}
        elif self.cubes == "glass":
            pictures = {"box": ("subglass_%s.png" % name, 1.0, WHITE), "edges": ("subedge_%s.png" % name, REST_EDGES, grey)}
        else:
            pictures = {"box": ("sub_%s.png" % name, 1.0, WHITE)}
        return _Rest({part: _Part(self._last(lambda colour, file=file: self._fixed(index, CUBE_PICTURE, file, colour),
                                             argb((alpha,), tint), index)) for part, (file, alpha, tint) in pictures.items()})

    def _set(self, index, name, side):
        token = "_%d%s_" % (index, side)
        stem = shadow = None
        if name is None:  # an object
            pictures = {"ball": _Part(self._image(*self._at["ball"], "ball.png", colorDiffuse=CLEAR))}
            if self._object_lines != "none":
                stem = _Part(self._image(*self._at["stem"], "white.png", colorDiffuse=CLEAR))
                shadow = _Part(self._image(*self._at["shadow"], "shadow.png", colorDiffuse=CLEAR))
        elif name.startswith("S"):  # a subwoofer: its box, of glass with glass cubes, solid with solid ones,
            # seen while the bass is heard, as a speaker is; its driver lit as loud as the bass, and the
            # box's edges too (of the solid one, those in front)
            glass = self.cubes == "glass"  # always shown, its box is there already (_rest())
            pictures = {} if self._always else {
                "box": _Part(self._fixed(index, CUBE_PICTURE, ("subglass_%s.png" if glass else "sub_%s.png") % name))}
            pictures = {**pictures,
                        "driver": _Part(self._fixed(index, DRIVER_PICTURE, ("bass_%s.png" if self._wave else "bass_nowave_%s.png") % name)),
                        "edges": _Part(self._fixed(index, CUBE_PICTURE, ("subedge_%s.png" if glass else "subrim_%s.png") % name))}
        else:  # a speaker: each look has pictures of its own, drawn as seen from here
            pictures = {look: _Part(self._fixed(index, CUBE_PICTURE, "%s_%s.png" % (look, name)))
                        for look in self._names}
            below = None if self._always else self._below(index)  # always shown, it is there already (_stands())
            if below:
                (bar, line, *lit), (disc, light, *shade) = below
                return _Set(token, pictures, _Part(self._image(*bar, line, colorDiffuse=CLEAR)),
                            _Part(self._image(*disc, light, colorDiffuse=CLEAR)), self._absent, (lit, shade))
        return _Set(token, pictures, stem, shadow, self._absent)

    def _below(self, index):
        """What is below a speaker, if its line to the floor is long enough: that line, and what is on the floor, each
        as (where it is drawn, its picture, its opacity, its colour); None if it has none. Up high, a thin line
        (« Repères ») and a light; at ear height, a stand (« Pieds des enceintes »): light, as such a line, or dark, a
        thin bar, STAND_WIDTH of such a light's width; and its base."""
        x, y, z = self.layout.places[index - MAX_OBJECTS]
        _, up, near = self._spot(index)
        kind = None if z > EAR else self._stood
        across, floor = scene_module.stand_foot(x, y, kind) if kind else scene_module.foot(x, y, self._bases)
        line = floor - up - near * self.edges[index]
        if line <= 1.0 or not (kind in ("dark", "light") if kind else self._lines):
            return None
        dark = kind == "dark"
        foot = self._place(across, floor)
        flat = 100.0 * near * self.ball / BALL
        thick = flat * STAND_WIDTH * self._at["shadow"][2] / self._at["stem"][2] if dark else 100.0
        bar = self._after(self._at["stem"], (thick, max(0.2, 100.0 * line / STEM)), foot)
        stem = (bar, "stand.png", 1.0, WHITE) if dark else (bar, "white.png", STEM_LIGHT, GREY)
        name = self.layout.things[index - MAX_OBJECTS]
        if kind:
            left, top, wide, high = scene_module.base_box(x, y)
            size = wide * self.scale, high * self.scale
            box = self._after((self.x - size[0] / 2, self.y - size[1] / 2, *size), (100.0, 100.0), self._place(left + wide / 2, top + high / 2))
            return stem, (box, "base_%s.png" % name, 1.0, scene_module.BASE_RIM[kind])
        across, floor, _ = project(x, y, 0.0)
        disc = self._after(self._at["shadow"], (flat, flat), self._place(across, floor))
        return stem, (disc, scene_module.shadow_file(self._media, name), SHADOW_LIGHT, GREY)  # it ends where the floor does

    def _stands(self):
        """{index: (stem, shadow)} of what is below the speakers always shown (_below())."""
        stands = {}
        for index in range(MAX_OBJECTS, len(self.slots)):
            below = None if index in self._subs else self._below(index)
            if below:
                stands[index] = tuple(
                    self._last(lambda colour, box=box, file=file: self._image(*box, file, colorDiffuse=colour),
                               argb((opacity,), tint), index) for box, file, opacity, tint in below)
        return stands

    def _first_calls(self):
        self._home.clearProperty(SHOWN)
        self._home.clearProperty(PARKED)

    def set_bass(self, there):
        """Whether the film has a channel for the subwoofer. Its box is seen as a speaker is: while the bass is heard."""
        self.bass = there and not self.alone

    def set_cubes(self, cubes):
        """Give the cubes that look: "glass" or "solid". Each speaker has the pictures of the look it
        was made with only: for another, the viewer makes the room anew, as `look` tells it."""
        if cubes != self.cubes:
            self.look = "cubes"

    def _cube_size(self, index, near, picture):
        """The zoom, in %, of a speaker's picture. The subwoofer has one size of it for all looks."""
        fit = self.cube / CUBES["glass"][0] if index in self._subs else 1.0
        return 100.0 * near * picture * fit / BALL

    def balls(self, now):
        """How many objects are seen at that film time: a faint one may be drawn a little late."""
        return sum(slot.front.is_lit(now) for slot in self.slots[:MAX_OBJECTS] if slot.front)

    def hear(self, events):
        """What the engine tells, before it is in the scene: it is taken from there."""

    def restart(self, sought=True):
        """Nothing given so far holds any more: the film was sought, or shapes were settled."""
        if sought and self._loading == "hidden":
            self._frozen = None  # made unseen at where the film now is
        with self._lock:
            for slot in self.slots:
                slot.due, slot.swap, slot.job = 0.0, None, None
            self._queue[:] = [job for job in self._queue if getattr(job, "slot", None) is None]
        if self.meters:
            self.meters.restart(sought)

    # -- each round ----------------------------------------------------------------------------

    def draw(self, scene, now, held=False):
        """Give Kodi what it needs next; `now` is the film's time at this moment."""
        worked = time.thread_time()
        if self._thread is None:
            self._thread = (worked, time.monotonic())
        try:
            self._draw(scene, now, held)
        finally:
            self._worked += time.thread_time() - worked

    def _draw(self, scene, now, held):
        if self._parked:
            return  # see park()
        if self._loading:
            now, held = self._while_made(now, held)
        self._begin(now, held)
        if not self.prepare():
            return
        if self._to_park is None:
            self._parkable()
        if self._lasting and self._lasting_seen != self._lasting_wanted():
            self._show_lasting()
        if held != self._held or held and abs(now - self._still) > 0.05:
            self._held, self._still = held, now
            self.restart(sought=False)
        at = time.monotonic()
        expected, seen = self._expected(MARGIN_TIME)
        when = seen if held else seen + LEAD * self._period
        scene.advance(when)
        if scene.weighed < when:
            self._weigh(scene, when)
        there = {index for index in scene.visible(when) if index < len(self.slots)}
        if there:
            self._empty_since = None
        elif self._empty_since is None:
            self._empty_since = at
        if there or at - self._empty_since > EMPTY:
            if self.alone:
                there = {index for index in there if index < MAX_OBJECTS}
            self._plan(scene, there, when)
        self._send()
        if held:
            self._turn(time.monotonic())  # a still picture: all at once
        # No call of the room for the next frame is waiting: the equalizer has its share of the door.
        with self._lock:
            soon = seen + self._period
            quiet = not any(getattr(job, "slot", None) and job.due <= soon for job in self._queue)
            queued = sum(job.effects for job in self._queue if getattr(job, "slot", None))
            self._queued[0] += queued
            self._queued[1] += 1
        if not held:
            self._strained(queued)
        self._tick_meters(scene, seen, held, expected, quiet)
        if not held:
            self._turn_alone()
        if scene.known - scene.weighed > WEIGH_EVERY:
            self._weigh(scene, when)  # for the next time: now there is no hurry
        if self._complete_at is None and not held and there and all(
                self.slots[index].front for index in there if index >= MAX_OBJECTS or scene.light(index, seen)[0] > 0.0):
            self._complete_at = time.monotonic()
        if self._loading == "hidden":
            self._ready(scene, there, seen)
        self._want()

    # -- while the room is made ----------------------------------------------------------------

    def _while_made(self, now, held):
        """(film time, held) to draw at while the room is made: as if the film were paused where it was
        once all was added, all of it given at once, unseen, then shown; until it has come in. Then as it
        is: all is worked out anew from there, as after a pause."""
        if self._loading == "coming" and time.monotonic() - self._revealed_at >= LOADING_FADE:
            self._loading = None
            return now, held
        self._film = now
        if self._loading == "hidden" and self._frozen is not None and held != self._frozen_held:
            self._frozen = None  # paused or played on meanwhile: made anew
        if self._frozen is None or not self._added:
            self._frozen, self._frozen_held = now, held
        return self._frozen, True

    def _ready(self, scene, there, seen):
        """Show the scene once all that is seen at that film time is made, or LOADING_MOST seconds after
        the opening, made or not. Made once only: made again where the film has got to meanwhile, it
        would take as long once more, the speakers' lights having all changed (and paused ahead of the
        film, where it will be once all is made, it takes longer: measured)."""
        with self._lock:
            busy = any(slot.job for slot in self.slots)
        made = (there and scene.known >= seen and not busy and
                all(self.slots[index].front for index in there
                    if index >= MAX_OBJECTS or scene.light(index, seen)[0] > 0.0))
        if made or time.monotonic() - self._loading_since > LOADING_MOST:
            with self._swapping:
                self._loading = "coming"
                self._reveal(self._shown, "all made, %.2f s of film late" % (self._film - self._frozen)
                             if made else "in time", self._loading_since)

    def _strained(self, queued):
        """How far behind the calls are: the ways queued, in frames' openings beyond the lead."""
        behind = queued / max(1.0, self._door * (1.0 - EQ_PART if self.meters else 1.0)) - LEAD
        self._strain += 0.05 * (min(1.0, max(0.0, behind / (2.0 * BACKLOG))) - self._strain)
        self._loose = 1.0 + self._strain
        self._extra = EXTRA + (EXTRA_MOST - EXTRA) * self._strain
        self._effects_most = int(min(EFFECTS_MOST, max(EFFECTS_LEAST, CALL_SHARE * self._period / EFFECT_TIME)))

    def _weigh(self, scene, when):
        """Have the speakers' volumes worked out up to what is known, out of the frames' openings."""
        self.keep_clear(min(PLAN_TIME, 2 * self._weighing))
        began = time.monotonic()
        scene.weigh(when)
        self._weighing += 0.1 * (min(time.monotonic() - began, 0.05) - self._weighing)

    def _rank(self, scene, index, slot, when):
        """How urgent its next way is: what moves and would stop first, then what sounds and is not seen,
        then the other objects, then the speakers."""
        front = slot.front
        if index >= MAX_OBJECTS:
            return SPEAKER, front.until if front else when
        lit = front and front.is_lit(when)
        if lit and (front.speed > MOVES or self._stirs(scene, index, when)):
            return MOVING, front.until  # the one whose way runs out first
        if not lit and scene.light(index, when)[0] > 0.0:
            return APPEARING, slot.due
        return OBJECT, slot.due

    @staticmethod
    def _stirs(scene, index, when):
        """Whether it moves soon, be it still now: its way must not run out then."""
        here, there = scene.place(index, when), scene.place(index, when + STIR_TIME)
        return bool(here and there and math.dist(here, there) > STIR)

    def _plan(self, scene, there, when):
        """Work out the ways wanted soon, the most urgent first, as long as their calls can be made in time."""
        waiting = []
        for index, slot in enumerate(self.slots):
            if slot.swap or slot.job:
                continue
            if index in there:
                # Just after a start or a seek, a speaker stays as it is until it is known how loud.
                if slot.due <= when + AHEAD and (index < MAX_OBJECTS or scene.weighed >= when):
                    waiting.append((self._rank(scene, index, slot, when), index))
            elif slot.front:
                with self._lock:
                    slot.swap = (when, None)
                slot.due = 0.0
        if not waiting:
            return
        waiting.sort()
        started = time.monotonic()
        door = self._door * (1.0 - EQ_PART if self.meters else 1.0)  # the equalizer has its part of each
        subs_done = False
        for number, (rank, index) in enumerate(waiting):
            together = self.slots[index].together
            if together and subs_done:
                continue  # worked out with the first of them
            # The calls of those before go first: in so many frames' openings.
            with self._lock:
                backlog = sum(job.effects for job in self._queue if job.rank <= rank)
            if number and not self._held and (
                    time.monotonic() - started > PLAN_TIME or backlog > BACKLOG * door):
                break  # the others in a later round: worked out now, they would come late
            if not together:
                slot = self.slots[index]
                start = when if self._held else max(slot.due, when + math.ceil(backlog / door) * self._period)
                self._plan_one(scene, index, rank, start)
                continue
            # The subwoofers all play the same bass: they come and go together. Their ways are worked out
            # at once, from the same moment, and shown at once (see _turn()): once none of them is busy.
            subs_done = True
            group = [k for k in self._subs if k in there]
            if any(self.slots[k].swap or self.slots[k].job for k in group):
                continue
            # From where the last of them would have begun, its calls after the others'.
            ahead = backlog + self._sub_effects * (len(group) - 1)
            start = when if self._held else max(
                max(self.slots[k].due for k in group), when + math.ceil(ahead / door) * self._period)
            effects = [self._plan_one(scene, k, rank, start) for k in group]
            given = [each for each in effects if each]
            if given:
                self._sub_effects += 0.3 * (sum(given) / len(given) - self._sub_effects)

    def _plan_one(self, scene, index, rank, start):
        """Work out one object's way from `start` on, and queue its calls; the effects they have."""
        self.keep_clear(min(PLAN_TIME, 2 * self._cost))
        slot = self.slots[index]
        spare = slot.sets[1] if slot.front is slot.sets[0] else slot.sets[0]
        began = time.monotonic()
        due, resting = self._object(scene, index, spare, start)
        self._cost += 0.1 * (min(time.monotonic() - began, 0.02) - self._cost)
        if resting and slot.front and all(
            shown.sent == part.next for shown, part in zip(slot.front.parts, spare.parts)
        ):
            slot.due = due
            return 0  # it stays as it is
        calls = []
        for part in spare.parts:
            if not part.ready and part.next is UNSEEN:
                continue  # it is not there so far, and goes on like that
            if part.next != part.sent:
                animations = spare.animations(part.next)
                if self._loading == "hidden":
                    animations.append(APPEAR)
                calls.append((part.give, (animations, part.next), len(animations)))
            if not part.ready:
                calls.append((part.show, True, 0))
        slot.due = due
        self._ways += 1
        effects = sum(each for _, _, each in calls)
        self._way_effects += effects
        if not calls:
            with self._lock:
                slot.swap = (start, spare)
            return 0
        # A speaker's lights that come late are only late: worked out anew, they would come later still.
        late = None if self._held or index >= MAX_OBJECTS else start + LATE * self._period
        job = Job(calls, rank, due=start, late=late)
        job.slot, job.swap = slot, (start, spare)
        slot.job = job
        self._queue_job(job)
        return effects

    def _done(self, job):
        slot = getattr(job, "slot", None)
        if slot is None:
            return
        with self._lock:
            if slot.job is not job:
                return  # given up meanwhile
            slot.job, slot.swap = None, job.swap  # only now is all of that set in place
        if self._held:
            self._turn(time.monotonic())

    def _dropped(self, job):
        slot = getattr(job, "slot", None)
        if slot is not None:
            slot.job, slot.due = None, 0.0

    def _points(self, scene, index, when, span):
        """The object's way from `when` on, as (seconds from then, position), and the moments it is
        put elsewhere at once."""
        if self._held or span <= 0.0:
            return [(0.0, scene.place(index, when))], ()
        marks = [LEVEL_STEP * k for k in range(int(span / LEVEL_STEP + 1e-6) + 1)]
        jumps = [jump - when for jump in scene.jumps(index, when, when + span)]
        for jump in jumps:
            marks += [jump - 0.001, jump]
        points = [(mark, scene.place(index, when + mark)) for mark in sorted(set(marks)) if mark >= 0.0]
        points = [point for point in points if point[1] is not None]
        first = points[0][1]
        if all(math.dist(first, position) < 0.002 for _, position in points):
            return points[:1], ()
        return points, jumps

    def _place(self, x, y):
        """A point of the panel, from its centre."""
        return (x * self.scale + self.left - self.x, y * self.scale + self.top - self.y)

    def _slides(self, places):
        """Slides add up: one to where it starts, then one for each piece."""
        (_, x, y), effects = places[0], []
        effects.append("effect=slide start=%.2f,%.2f end=%.2f,%.2f time=0" % (x, y, x, y))
        for (t0, x0, y0), (t1, x1, y1) in zip(places, places[1:]):
            if abs(x1 - x0) + abs(y1 - y0) > 0.05:
                effects.append("effect=slide start=0,0 end=%.2f,%.2f time=%d delay=%d" % (
                    x1 - x0, y1 - y0, max(1, _ms(t1 - t0)), _ms(t0),
                ))
        return effects

    def _zooms(self, sizes):
        """Zooms multiply: one to the size at the start, then each piece's change."""
        (_, w, h), effects = sizes[0], []
        effects.append("effect=zoom start=%.2f,%.2f end=%.2f,%.2f center=%d,%d time=0" % (
            w, h, w, h, self.x, self.y,
        ))
        for (t0, w0, h0), (t1, w1, h1) in zip(sizes, sizes[1:]):
            wide, high = 100.0 * w1 / w0, 100.0 * h1 / h0
            if abs(wide - 100) > 0.05 or abs(high - 100) > 0.05:
                effects.append(
                    "effect=zoom start=100,100 end=%.2f,%.2f center=%d,%d time=%d delay=%d" % (
                        wide, high, self.x, self.y, max(1, _ms(t1 - t0)), _ms(t0),
                    )
                )
        return effects

    def _object(self, scene, index, spare, when):
        """Work out one object's effects; (film time for the next ones, whether it rests).

        Its three controls get the same way, so that they stay together whatever it does.
        """
        is_speaker = index >= MAX_OBJECTS
        # Up to where all is known of it: where it is, how loud, and whether it is a fixed channel.
        told = (scene.weighed if is_speaker else scene.known - STAYS) - when
        longest = 0.0 if self._held else max(LEVEL_STEP, min(SPEAKER_WAY if is_speaker else WAY_MOST, told))
        steps = int(longest / LEVEL_STEP + 1e-6) + 1
        lights = scene.lights(index, when, LEVEL_STEP, steps)
        points, jumps = ([(0.0, None)], ()) if is_speaker else self._points(
            scene, index, when, 0.0 if self._held else min(max(told, LEVEL_STEP), longest + self._extra))
        if len(points) > 1:
            # The colour turns as one straight line: the way ends where the height bends away from it.
            bent = _straight(points, COLOUR_OFF)
            if bent < LEVEL_STEP * (steps - 1):
                steps = max(2, int(bent / LEVEL_STEP + 1e-6) + 1)
        for _ in range(4):
            legs, whole, kept = _legs(lights[:steps], *((SPEAKER_RISE, SPEAKER_OFF * self._loose) if is_speaker
                                                       else (LEVEL_RISE, LEVEL_OFF * self._loose)))
            way = self._way(scene, index, spare, when, lights[:kept], legs, whole, points, jumps)
            if way <= self._effects_most or kept <= 2:
                break
            steps = max(2, int(kept * 0.6))  # too much for one call: a shorter way
        lasts = LEVEL_STEP * max(1, kept - 1)  # then the next way begins
        if self._held:  # once all is known about this moment, nothing changes any more
            return float("inf") if told > 0.0 else when, True
        # A colour never changes without the opacity.
        lights = lights[:kept]
        return when + lasts, not any(spare.lit) or len(points) == 1 and max(lights)[0] - min(lights)[0] < 0.01

    def _way(self, scene, index, spare, when, lights, legs, whole, points, jumps):
        """Give the spare set its effects; the most any of its controls has."""
        is_speaker = index >= MAX_OBJECTS
        lasts = LEVEL_STEP * max(1, len(lights) - 1)
        spare.since, spare.lit = when, [light[0] > 0.0 for light in lights]
        unseen = not any(spare.lit)
        recolour = []
        if is_speaker:
            tints = GREY, GREY
            points = points[:1]
        else:
            # Its colour at the end of the light's way, and the way a little longer than that.
            then = min(points, key=lambda point: abs(point[0] - lasts))
            peak = scene.peak  # an object at the ceiling has its colour, however high that is shown
            tints = rgb(points[0][1][2] / peak), rgb(then[1][2] / peak)
            points = [point for point in points if point[0] <= lasts + self._extra + 1e-6]
            # Its next way may come late: on that longer way, its colour keeps up with its height, and changes
            # at once where it is put elsewhere at once. Else it would keep the one it had. Where that cannot
            # be done, the way stops before it is put elsewhere.
            on = [(mark, rgb(place[2] / peak)) for mark, place in points if mark >= min(then[0], points[-1][0])]
            turns = _keep([mark for mark, _ in on], [colour for _, colour in on], 255 * LEVEL_OFF * self._loose)
            changes = [(on[a][0], on[b][0], on[b][1]) for a, b in zip(turns, turns[1:])]
            tints, recolour, done = _recolour(tints, changes, LEVEL_OFF * self._loose)
            undone = [start for start, end, _ in changes[done:] if end - start < 0.002]
            if undone:
                points = [point for point in points if point[0] <= undone[0]]
            jumps = [jump for jump in jumps if jump <= points[-1][0]]

        def lit(opacity):
            """What goes with the ball: there whenever it is, or whenever it moves."""
            same = [(opacity * stir * (light[0] > 0.0),) for light, stir in zip(lights, stirs)]
            return _fades(same, *_legs(same)[:2], tints) + recolour

        def there(opacity, tint=WHITE):
            """What keeps its own colours (a subwoofer's box, what is below a speaker): seen whenever that is
            lit, else not."""
            same = [(opacity * (light[0] > 0.0),) for light in lights]
            return _fades(same, *_legs(same)[:2], (tint, tint))

        fades = UNSEEN if unseen else _fades(lights, legs, whole, tints) + recolour
        stirs = [1.0] * len(lights)
        boxed = UNSEEN
        if is_speaker:  # where it stands already: it is only lit
            picture, stem, shadow = fades, None, None
            if "box" in spare.pictures and not unseen:
                boxed = there(1.0)
            raised = spare.lined and not unseen
            if raised:
                stem, shadow = (there(*each) for each in spare.below)
            spare.speed, spare.moving, spare.until = 0.0, False, when + lasts
        else:
            raised = False
            ball, foot, below, sizes, heights, line_px = [], [], [], [], [], self._px(STEM) / 100.0
            for mark, (x, y, z) in points:
                across, up, near = project(*lifted(x, y, z, self.cube))
                ball.append(self._place(across, up))
                line_x, floor, _ = project(x, y, 0.0)
                below.append(self._place(across, floor)[1])
                if abs(x) > scene_module.BESIDE or abs(y) > scene_module.BESIDE:
                    line_x, floor = scene_module.foot(x, y, self._bases)
                foot.append(self._place(line_x, floor))
                sizes.append(100.0 * near * self.ball / BALL)
                line = floor - up - near * self.edges[index]
                # In the high room what is at ear height is up in the air too: each has its line.
                raised = raised or (z > EAR or scene_module.FLOATING) and line > 1.0 and spare.lined
                heights.append(max(0.2, 100.0 * line / STEM))
            times = [mark for mark, _ in points]
            forced = [k for k, mark in enumerate(times) if any(abs(mark - jump) < 1e-6 or abs(mark - jump + 0.001) < 1e-6
                                                                for jump in jumps)]
            moves = [(x, y, low) for (x, y), low in zip(ball, below)]
            tolerance = TOLERANCE * self._loose
            kept = _keep(times, moves, tolerance, forced)
            px = self._ball_px / 100.0
            grown = _keep(times, [(size * px,) for size in sizes], tolerance, forced)
            speeds = [(abs(x1 - x0) + abs(y1 - y0)) / (t1 - t0)
                      for (t0, (x0, y0)), (t1, (x1, y1)) in zip(zip(times, ball), zip(times[1:], ball[1:])) if t1 - t0 > 0.002]
            spare.speed = max(speeds or [0.0])
            spare.until = when + times[-1]
            spare.moving = len(times) > 1 and max(speeds[-6:] or [0.0]) > MOVES
            if unseen:
                picture, spare.speed, spare.moving = UNSEEN, 0.0, False
            else:
                # Last in a list is first to apply: zoomed where created, then slid.
                picture = self._slides([(times[k], *ball[k]) for k in kept]) + fades + self._zooms(
                    [(times[k], sizes[k], sizes[k]) for k in grown])
            if raised and not unseen and self._object_lines == "moving":
                stirs = scene.stirs(index, when, LEVEL_STEP, len(lights))
                raised = any(stirs)
            stem = shadow = None
            if raised and not unseen:
                way = self._slides([(times[k], ball[k][0], below[k]) for k in kept])
                tall = _keep(times, [(height * line_px,) for height in heights], tolerance, forced)
                stem = self._slides([(times[k], *foot[k]) for k in kept]) + lit(STEM_LIGHT) + self._zooms([(times[k], 100.0, heights[k]) for k in tall])
                shadow = way + lit(SHADOW_LIGHT) + self._zooms([(times[k], sizes[k], sizes[k]) for k in grown])
        for name, part in spare.pictures.items():
            part.next = picture if name in ("ball", "driver", "edges", *self._names) else boxed if name == "box" else UNSEEN
        if spare.lined:
            spare.stem.next = stem or UNSEEN
            spare.shadow.next = shadow or UNSEEN
        spare.counted = False
        return max(len(part.next) for part in spare.parts) + 1

    # -- swaps -----------------------------------------------------------------------------------

    def _door_swaps(self, moment):
        if not self._held:
            self._turn(moment)

    def _turn_alone(self):
        """While no call is waiting or being made, none comes back to have the sets turned (_door_swaps): as
        in a film without objects, whose speakers are all given their ways at once, well ahead. Then it is
        done from here, for the next frame."""
        with self._lock:
            if self._queue or self._sending or not any(slot.swap for slot in self.slots):
                return
            since = time.monotonic() - self._beat
            opening = self._beat + math.ceil(since / self._period) * self._period
        self._turn(opening)
    def _turn(self, moment):
        """Show the sets whose time has come, from the frame whose opening is at that moment on."""
        if self._clock is None or not self._added or self._parked:
            return
        with self._swapping:  # one at a time, so that the last tokens set are the last worked out
            if self._parked:
                return
            with self._lock:
                held = self._clock[2]
                period = self._period
                shown = self._shown_at(moment)
                turned = []
                # The subwoofers' next ways are shown together, once all their calls are made.
                subs_busy = any(self.slots[index].job for index in self._subs)
                for slot in self.slots:
                    swap = slot.swap
                    if swap and (held or swap[0] <= shown + period / 2) and not (subs_busy and slot.together):
                        slot.front, slot.swap = swap[1], None
                        turned.append((slot, swap[0]))
                tokens = "".join(slot.front.token for slot in self.slots if slot.front)
            if tokens != self._shown:
                self._shown = tokens
                if self._loading != "hidden":  # else all at once, see _ready()
                    self._home.setProperty(SHOWN, GO + tokens)  # a window property needs no opening
        if held:
            return
        with self._lock:
            for slot, due in turned:
                late = (shown - due) / period
                if slot.name is None:
                    self._swaps += 1
                    self._late += late > 0.5
                self._bursts += 1  # the "% missed" of the report: ways shown after their frame
                self._missed += late > 0.5
                if slot.front and late > 0.5 and (shown - due) * slot.front.speed > TRAIL:
                    slot.due = 0.0
            for slot in self.slots[:MAX_OBJECTS]:  # what moves and has no more way: it stops
                front = slot.front
                if front and front.moving and not front.counted and shown > front.until + period / 2:
                    front.counted = True
                    self._ran_out += 1

    # -- put aside -------------------------------------------------------------------------------

    def _parkable(self):
        """Once all is added: when nothing else waits, the controls not in a set are given a visible
        condition, so that one window property hides them all (park())."""
        in_sets = {id(part.control) for slot in self.slots for each in slot.sets for part in each.parts}
        self._to_park = {id(control) for control in self.controls if id(control) not in in_sets and
                         control is not self._stop_control and control not in self.loading}  # those have theirs
        controls = [control for control in self.controls if id(control) in self._to_park]

        def hidden_by_parked(control):
            control.setVisibleCondition(UNPARKED)
            self._to_park.discard(id(control))

        self._later([(hidden_by_parked, control) for control in controls], rank=PARK)

    def park(self):
        """Hide the whole room at once, its controls kept, until unpark(): for a show again soon. Only
        window properties: no wait for Kodi. False when it cannot be done (yet): close() it then. Its
        report() is taken before, as before a close().

        Parked, it is not drawn (no draw()), and it is closed for good like any room. No other room
        may be made while one is parked."""
        if self._parked:
            return True
        if not self._added or self._to_park is None or self._to_park:
            return False
        with self._swapping:  # no swap may show a set any more
            self._parked = True
            with self._lock:
                for slot in self.slots:
                    slot.front = slot.swap = slot.job = None
                    slot.due = 0.0
                self._queue[:] = [job for job in self._queue if getattr(job, "slot", None) is None]
            self._home.setProperty(PARKED, "parked")
            self._shown = ""
            self._loading = None
            self._home.clearProperty(SHOWN)  # every set hides at once
        self._doorstop.wanted.clear()
        if self.meters:
            self.meters.hide()
        return True

    def unpark(self):
        """Show the room again: what is in it comes back with the next draw(), as at the start."""
        if not self._parked:
            return
        self.restart(sought=True)
        if self.loading:  # made again unseen, the loading sign there meanwhile, as at the opening
            self._loading, self._frozen, self._loading_since = "hidden", None, time.monotonic()
        self._parked = False
        self._complete_at = None
        self._home.clearProperty(PARKED)

    def _line(self):
        shown = max(0.001, time.monotonic() - self._opened)
        return super()._line() + (", %.1f ms an object, %.1f ways a second (%.1f effects each), %.0f swaps a second, %.1f%% of them late, "
                                   "%d ways ran out, all shown after %s s, %.0f effects queued, draw %.0f ms a second, "
                                   "the add-on's thread busy %.0f%%, strain %.2f") % (
            1000 * self._cost, self._ways / shown, self._way_effects / max(1, self._ways), self._swaps / shown, 100.0 * self._late / max(1, self._swaps),
            self._ran_out, "%.2f" % (self._complete_at - self._opened) if self._complete_at else "-",
            self._queued[0] / max(1, self._queued[1]), 1000 * self._worked / shown,
            100.0 * (time.thread_time() - self._thread[0]) / max(0.001, time.monotonic() - self._thread[1])
            if self._thread else 0.0, self._strain,
        )

    def close(self):
        super().close()
        self._home.clearProperty(SHOWN)
        self._home.clearProperty(PARKED)
