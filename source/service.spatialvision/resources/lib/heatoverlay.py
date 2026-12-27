"""Draw a map of the film's sound into the room, in place of its balls and cubes, see heat.py and fog.py.

It is one control, or one for each of its layers, given another picture in every GUI frame. Those
are made ahead, in another process, see painter.py: here they are only shown when it is time.
Kodi keeps the pictures it had for some seconds, by their names: so each has a new one.
"""

import math
import time

import xbmcgui

import painter
from panel import LOADING_FADE, LOADING_MOST, REVEALED, Panel

MARGIN_TIME = 0.003  # seconds before a GUI frame from which on it is too late for it
SHORTEST = 1 / 31.0  # seconds between two pictures, at least: more are not seen to be more
TRIES = 4  # GUI frames in which it goes on before something else is looked after
AGAIN = 3.0  # seconds until the process is started once more, should it have stopped
# The pictures, unseen while the loading sign turns: they come in as it goes (Panel._reveal).
APPEARS = ("visible", "effect=fade start=0 end=100 time=%d" % round(1000 * LOADING_FADE))


class HeatOverlay(Panel):
    bass, cubes, alone = False, None, False  # nothing of the kind
    called = "heat"

    def __init__(self, media_dir, view, look, colours, log, room=None):
        super().__init__(media_dir, view)
        self.look = look  # one of those painter.py knows
        self._how = look, media_dir, colours, log, room  # room: see painter.Painter
        self._painter, self._started = painter.Painter(*self._how), time.monotonic()
        self._scene = None
        self._pictures, under, over = [], [], []
        for (x, y, wide, high), above in painter.layers(look, media_dir):
            x, y, wide, high = map(self._px, (x, y, wide, high))
            self._pictures.append(xbmcgui.ControlImage(self.left + x, self.top + y, wide, high, ""))
            (over if above else under).append(self._pictures[-1])
        self._names = [None] * len(self._pictures)  # what each of them shows
        self._when = None  # the film time of that
        self._frames = self._same = 0  # those that could have shown something new, and those that did not
        self._veiled = not self.loading  # whether the pictures wait for the scene to be shown, see _veil()
        self._add(under=under, over=over)

    def set_bass(self, there):
        pass

    def set_cubes(self, cubes):
        pass

    def balls(self, now):
        """How many objects to say there are: they are not all shown themselves."""
        return self._scene.balls(now) if self._scene else 0

    def restart(self, sought=True):
        """What was told so far is over: the film was sought, or the channels were settled."""
        self._painter.restart(sought)
        self._when = None
        if self.meters:
            self.meters.restart(sought)

    def hear(self, events):
        self._painter.hear(events)

    def draw(self, scene, now, held=False):
        self._begin(now, held)
        at = time.monotonic()
        expected, seen = self._expected(MARGIN_TIME)
        step = self._period * max(1, math.ceil(SHORTEST / self._period - 0.1))
        self._scene = scene
        scene.advance(now)
        if self._painter.gone and at - self._started > AGAIN:
            self._painter.close()
            self._painter, self._started = painter.Painter(*self._how), at
        if self.prepare():
            if not self._veiled:
                self._veil()
            self._show(seen, step, held, expected)
            if self.loading and self._revealed_at is None and (any(self._names) or at - self._opened > LOADING_MOST):
                self._reveal("", "first picture" if any(self._names) else "in time")
            self._send(expected, seen, held)
        if not self._painter.gone:
            self._painter.tell(scene, seen, held, step)
        self._tick_meters(scene, seen, held, expected)
        self._want()

    def _show(self, seen, step, held, expected):
        """Give Kodi the pictures whose time has come, what moves first."""
        calls, tries = self._due(seen, step, held), 1
        while calls:
            layer, name = calls.pop(0)
            self._names[layer] = name
            if self._make(self._put(layer), name, expected) and not held and tries < TRIES:
                # It had to wait for the next frame: there, what moves has its turn again.
                calls, tries = self._due(seen + self._entered - expected, step, held), tries + 1

    def _due(self, seen, step, held):
        """[(layer, its picture)] of those that are to change by that film time."""
        self._painter.poll(seen)
        number = self._painter.at(seen, step) if held else self._painter.due(seen, step, self._when)
        if number is None:
            return []
        names, when = self._painter.files(number)
        if when != self._when:
            if self._when is not None and not held:
                self._frames += 1
                self._same += seen - when > 1.5 * step * self._painter.every
            self._when = when
        return [(layer, name) for layer, name in reversed(list(enumerate(names))) if name and name != self._names[layer]]

    def _veil(self):
        """Before any picture: they are seen from when the scene is shown on, the first coming in as the
        loading sign goes. Then each goes on as it did."""
        self._veiled = True
        for picture in self._pictures:
            self._make(picture.setAnimations, [APPEARS])
            self._make(picture.setVisibleCondition, REVEALED)

    def _put(self, layer):
        return lambda name: self._pictures[layer].setImage(name, False)

    def _line(self):
        shown = max(0.001, time.monotonic() - self._opened)
        return super()._line() + ", %s: %.1f pictures a second, %.1f ms each, %.1f%% of them late" % (
            self.look, self._painter.made / shown, 1000 * self._painter.cost,
            100.0 * self._same / max(1, self._frames))

    def close(self):
        super().close()
        self._painter.close()
