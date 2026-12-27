"""Draw the scene over the film as one picture, another for each picture of the film: its balls and cubes, in the room of
panel.py. They are made ahead, in a process of its own (stagepainter.py): here each is shown when it is time.

Kodi takes one change from an add-on for each picture its interface draws, and shows it with the next one of the film: so a
picture is given to it for the moment it will be seen, not for the one it is given at. However much there is in the room,
this is all there is to do: nothing comes late, or stops, because there is too much of it.

What goes with the room in one's own views, the levels and the plan of the objects (boards.py), are pictures as well, fewer of
them. Each is given while the room's is: Kodi's door is opened once for both.
"""

import threading
import time

import xbmcgui

import atonce
import boards
import letters
import pictureclock
import scene as scene_module
import stage
import stagepainter
from overlay import UNPARKED
from panel import LOADING, LOADING_FADE, LOADING_MOST, MODULE, OTHER, PARK, PARKED, REVEALED, SHOWN, Panel, pixels
from scene import Layout, STANDARD

AGAIN = 3.0  # seconds until the process is started once more, should it have stopped
TRIES = 3  # times it is
TAKEN = 0.010  # seconds Kodi needs, at least, from taking a picture until the display can show it
CLOSE = 0.004  # seconds of film a picture may be early
TOGETHER = 0.06  # seconds one of those beside the room waits for the room's to be given
SHUT = 0.012  # seconds after which Kodi takes no more until it draws its next picture: a call sooner gets in with the last
POINTS = 1.2e6  # of the display a picture has at most: larger ones are made a little smaller, and Kodi enlarges them
# Where the picture's analysis goes on beside it (View.crowded): Kodi loads them all between two pictures of its own, which takes it 18
# thousandths of a second for a million points on the box. But as fine as in full screen, at least: for each pixel at 1080 lines.
CROWDED, FINE = 0.5e6, 0.78
# The pictures, unseen while the loading sign turns: they come in as it goes (Panel._reveal).
APPEARS = ("visible", "effect=fade start=0 end=100 time=%d" % round(1000 * LOADING_FADE))
# They have the seat in them: its own picture goes once theirs is there.
GOES = ("hidden", "effect=fade start=100 end=100 time=%d" % round(1000 * LOADING_FADE))

BACK = 0.6  # seconds after which a room put aside is shown again, be there a new picture of what is in it or not

failed = False  # whether this box cannot do it: overlay.py's way then


def _lines(usual):
    """How many the display's picture of Kodi's windows has: skins lay theirs out as if there were 1080, or 720."""
    try:
        return int(xbmcgui.getScreenHeight()) or usual
    except (AttributeError, RuntimeError, TypeError, ValueError):
        return usual


class StageOverlay(Panel):
    bass = False

    def __init__(self, media_dir, view, cubes, lines, object_lines, wave, stands, always, balls, loudness, log,
                 alone=False, high=True, sizes=False, offset=0.0, display=None):
        how = {"layout": view.layout or Layout(STANDARD), "cubes": cubes, "lines": lines, "object_lines": object_lines,
               "wave": wave, "stands": stands, "always": always, "seat": (view.seat_kind, view.seat), "sizes": sizes}
        super().__init__(media_dir, view, how)
        self.cubes, self.alone, self.high = cubes, alone, high
        self._made_of(how, balls, loudness, log, offset, display)

    def _made_of(self, how, balls, loudness, log, offset, display):
        """The rest of it: `how` is stage.of()'s but for the scale, None where there is no room."""
        self.look = self._usual = how.get("heat") if how else None  # which heat map, if any; another word once it has to be made anew
        self.offset = offset
        lines = _lines(self.screen_h)
        points = max(1.0, lines / self.screen_h)
        self.picture = None
        if how:
            how = dict(how, scale=self.scale)
            if not self.look:
                how["visible"] = -self.left, -self.top, self.screen_w - self.left, self.screen_h - self.top
            left, top, wide, high_ = stage.of(how).box
            most = (POINTS / (wide * high_)) ** 0.5
            points = min(points, most, max(FINE, (CROWDED / (wide * high_)) ** 0.5) if self.view.crowded else most)
            self.picture = xbmcgui.ControlImage(self.left + left, self.top + top, wide, high_, "")
        options = {"media": self._media, "points": points, "lines": lines, "balls": balls, "loudness": loudness,
                   "room": [scene_module.ROOM, scene_module.FRAME, scene_module.TALL, scene_module.VIEW]}
        if display:
            options["display"] = display  # files in place of the box's, for the tests
        self._stills, self._given, self._giving = {}, {}, threading.Event()  # what Kodi has of those beside; whether it is given the room's now
        beside = self._modules(self.view, how)
        self._how = how, options, log, beside
        self._painter, self._started, self._tries = stagepainter.Painter(*self._how), time.monotonic(), 1
        self._scene = None
        self._veiled = False
        self._shown = None  # (film time, file) Kodi has
        self._stopped = False
        self._parked, self._back = False, None  # put aside by park(), and since when it is to come again
        self._to_park = None  # controls that cannot be hidden by PARKED so far
        self._unseen = None  # in the place of another (View.after): its controls, not seen before its first picture
        if self.view.after:
            self.seat = None  # it is in the pictures
        self._revealed, self._unparked = (text.replace(name, name + OTHER * self.side) for text, name in ((REVEALED, SHOWN), (UNPARKED, PARKED)))
        self.gaps, self.offs, self.times = [], [], []  # for the report: between two pictures, and how far off their time
        self._add(over=[self.picture] * bool(self.picture), beside=self._around)
        self._threads = [threading.Thread(target=self._safely, args=(play,), name="spatialvision pictures", daemon=True)
                         for play, there in ((self._play, self.picture), (self._play_beside, self.boards)) if there]

    def _modules(self, view, how):
        """The controls of what goes with the room, {name: what changes in it} and `_around`, all in their order; what boards.Boards
        is told, None if there is nothing."""
        self.boards, self._fixed, self._around = {}, {}, []
        layout = view.layout or Layout(STANDARD)
        heard, through = scene_module.Mix() if view.dome else layout, view.ground < boards.CLOSED
        for kind, place in view.beside:
            self._around += self._module(place, view.words[kind], layout.text if kind == "meters" and not view.dome else "")
            for name, area in boards.areas(kind, place, heard, {"letters": letters.load(self._media), "words": view.words, "open": through}).items():
                control = xbmcgui.ControlImage(*pixels(area, self.skin), "")
                (self._fixed if name in boards.STILL else self.boards)[name] = control
                self._around.append(control)
        return view.beside and {"boards": list(view.beside), "layout": layout, "around": bool(view.dome), "apart": bool(how and how.get("heat")),
                                "words": view.words, "black": view.black, "notches": view.notches, "peaks": view.peaks,
                                "ground": (0, 0, 0) if view.black else MODULE, "open": through, "parts": list(self.boards)} or None

    def set_bass(self, there):
        pass

    def set_cubes(self, cubes):
        if cubes != self.cubes:
            self.look = "cubes"  # the viewer makes the room anew

    def balls(self, now):
        """How many objects are seen at that film time."""
        return self._scene.balls(now) if self._scene else 0

    def restart(self, sought=True):
        """What was told so far is over: the film was sought, or the channels were settled."""
        self._painter.restart(sought)
        if sought:
            self._shown, self._given = None, {}

    def hear(self, events):
        self._painter.hear(events)

    def draw(self, scene, now, held=False):
        if self._parked:
            return
        self._begin(now, held)
        at, painter = self._clock[0], self._painter
        self._scene = scene
        scene.advance(now)
        if painter.failed or painter.gone and (self._tries >= TRIES or not (painter.made or painter.others[0])):
            if self.look == self._usual:
                global failed
                failed, self.look = True, "stage"
                self._how[2]("the scene cannot be one picture here (%s): drawn part by part" % (painter.failed or "it stopped"))
            return
        if painter.gone and at - self._started > AGAIN:
            painter.close()
            self._painter, self._started, self._tries = stagepainter.Painter(*self._how), at, self._tries + 1
        if self.waits and self._unseen is None:
            self._hide()
        if self.prepare():
            if not self._veiled:
                self._veil()
            there = self._shown or not self.picture and (self._given or "meters" not in self.boards and any(self._painter.beside.values()))
            if self._revealed_at is None and (there or at - self._opened > LOADING_MOST):
                self._reveal("", "first picture" if there else "in time")
                if self.waits:  # and what was there is not seen any more, in the same frame
                    self.view.after.park()
                    self.view.after = None
            elif self._revealed_at is not None and self._to_park is None:
                self._parkable()
            for kind, file in list(self._painter.stills.items()):
                if self._stills.get(kind) != file:
                    self._stills[kind] = file
                    self._later([(lambda path, control=self._fixed[kind]: control.setImage(path, False), file)])
            if self._back is not None and ((self._shown or not self.picture) and len(self._given) == len(self.boards) or at - self._back > BACK):
                self._back = None
                self._home.clearProperty(self._marks[1])
            self._send()
        self._painter.tell(scene, now, at, held, {"alone": bool(self.alone), "high": bool(self.high), "offset": self.offset})
        self._want()

    @property
    def there(self):
        """Whether it is seen, and no other is in its place or about to go."""
        return self._revealed_at is not None and not self._parked and not self.waits

    @property
    def waits(self):
        """Whether the one it takes the place of is still there: it is to be told the film's sounds and drawn meanwhile, then closed."""
        return self.view.after is not None

    @property
    def lasts(self):
        """Whether it can stay until another has taken its place."""
        return self.there and not self._painter.gone and not self._painter.failed

    def _hide(self):
        """In the place of another: it is put there beforehand, not to be seen until there is a picture of what is in it."""
        self._unseen = [control for part, _ in self._parts for control in part if control is not self._stop_control]
        for control in self._unseen:
            control.setVisible(False)

    def _veil(self):
        """Before any picture: they are seen from when the scene is shown on, the first coming in as the loading sign goes."""
        self._veiled = True
        calls = []
        for picture in self._pictures():
            calls += [(picture.setAnimations, [APPEARS]), (picture.setVisibleCondition, self._revealed + " + " + self._unparked)]
        if self.seat:
            calls += [(self.seat.setAnimations, [GOES]), (self.seat.setVisibleCondition, "!" + self._revealed)]
        if self._unseen is not None:  # all of it comes in one frame, and can be put aside from the start
            calls = [call for control in self._unseen for call in ((control.setVisibleCondition, self._revealed + " + " + self._unparked), (control.setVisible, True))]
            self._to_park = set()
        # The first of them is not to be seen before that is done.
        self._later(calls + [(lambda _: [thread.start() for thread in self._threads], None)], LOADING)

    def _pictures(self):
        """The controls of all that moves: they come in as the loading sign goes. The list's are many: they are empty until then."""
        return [self.picture] * bool(self.picture) + [control for name, control in self.boards.items() if name == "meters"]

    # ---- put aside, to come again at once
    def _parkable(self):
        """One window property is to hide all there is: see overlay.py's."""
        controls = [control for control in self.controls if control not in (*self._pictures(), self.seat, self._stop_control)
                    and control not in self.loading]  # those have theirs
        self._to_park = {id(control) for control in controls}


        def hidden_by_parked(control):
            control.setVisibleCondition(self._unparked)
            self._to_park.discard(id(control))

        self._later([(hidden_by_parked, control) for control in controls], rank=PARK)

    def park(self):
        """Hide the whole room at once, its controls and its process kept, until unpark(). False when it cannot be done
        (yet): close() it then."""
        if self._parked:
            return True
        if self._to_park is None or self._to_park or self._painter.gone or self.look != self._usual:
            return False
        self._parked, self._back = True, None
        self._home.setProperty(self._marks[1], "parked")
        self._painter.rest()
        self._shown, self._given = None, {}
        self._doorstop.wanted.clear()
        return True

    def unpark(self):
        """Show it again, with the next draw(): as soon as there is a picture of what is in it by then."""
        if self._parked:
            self._parked, self._back = False, time.monotonic()

    # ---- the pictures, one after the other
    def _safely(self, play):
        try:
            play()
        except RuntimeError:
            pass  # the window is gone

    def _play(self):
        atonce.first()
        frame, looked = pictureclock.frame() or self._period, time.monotonic()
        taken = looked  # when Kodi took the last one
        while not self._stopped:
            painter = self._painter
            now = time.monotonic()
            if now - looked > 2.0:
                frame, looked = pictureclock.frame() or frame, now  # Kodi may have changed it
            with painter.there:
                chosen, wait = self._next(painter, now, taken, frame)
                if not chosen:
                    painter.there.wait(wait)
                    continue
            if wait > 0.0:
                time.sleep(wait)
                if self._stopped:
                    return
            when, file = chosen
            before, taken_before = time.monotonic(), taken
            self._giving.set()
            self.picture.setImage(file, False)
            self._giving.clear()
            taken = time.monotonic()
            self._calls += 1
            painter.shown(file)
            with painter.there:
                if painter is self._painter and any(file == each for _, each in painter.pictures):  # not sought meanwhile
                    self._shown = chosen
            line = painter.line
            if line and painter.held is None:
                film = line[0] + taken + TAKEN + frame - line[1]  # what the display shows with it is no later than that
                self.times.append((round(before, 4), round(taken, 4), round(when, 4), round(film, 4)))
                if len(self.times) > 6000:
                    del self.times[:3000]
                if taken_before != looked:
                    self.gaps.append(taken - taken_before)
                    del self.gaps[:-3000]

    def _next(self, painter, now, taken, frame):
        """(the picture to give next, seconds to wait before) or (None, seconds until there may be one)."""
        line, there, shown = painter.line, painter.pictures, self._shown
        if painter.gone:
            return None, 0.1
        if not line or not there:
            return None, 0.02
        if painter.held is not None:
            when, file = min(there, key=lambda each: abs(each[0] - painter.held))
            return ((when, file), 0.0) if not shown or file != shown[1] else (None, 0.05)
        film, at, _ = line
        turns = max(1, int((now - taken) / frame) + 1)
        for turn in range(turns, turns + 4):
            opens = taken + turn * frame  # when Kodi takes the next one, about
            seen = film + opens + TAKEN + frame - at + CLOSE  # the last moment of the film the display shows with it
            best = max((each for each in there if each[0] <= seen), default=None)
            if best and (not shown or best[0] > shown[0] + 0.001 or best[0] < shown[0] - 0.2):
                return best, max(0.0, taken + SHUT - now, 0.0 if turn == turns else opens - 0.7 * frame - now)
        return None, 0.01

    def _play_beside(self):
        """The levels and the lines of the list: with the room's own if there is a room, for all these calls to get in at once."""
        atonce.first()
        frame, looked = pictureclock.frame() or self._period, time.monotonic()
        while not self._stopped:
            painter, now = self._painter, time.monotonic()
            if now - looked > 2.0:
                frame, looked = pictureclock.frame() or frame, now
            with painter.there:
                chosen, wait = self._next_beside(painter, now, frame)
                if not chosen:
                    painter.there.wait(wait)
                    continue
            if self.picture:
                self._giving.wait(TOGETHER)
                if self._stopped:
                    return
            for name, when, file in chosen:
                if self._stopped:
                    return
                self.boards[name].setImage(file, False)
                self._calls += 1
                painter.shown(file, name)
                with painter.there:
                    if painter is self._painter and any(file == each for _, each in painter.beside[name]):  # not sought meanwhile
                        self._given[name] = when, file

    def _next_beside(self, painter, now, frame):
        """([(name, film time, picture)] to give now, 0) or (None, seconds until there may be some): those that are due for the
        longest time first."""
        if painter.gone or not painter.line:
            return None, 0.05
        (film, at, _), found, soon = painter.line, [], 0.05
        seen = film + now + TAKEN + frame - at + CLOSE
        for name, there in painter.beside.items():
            if name != "meters" and self._revealed_at is None:
                continue
            given = self._given.get(name)
            if painter.held is not None:
                best = min(there, key=lambda each: abs(each[0] - painter.held), default=None)
                if best and (not given or best[1] != given[1]):
                    found.append((given[0] if given else -1.0, name, *best))
                continue
            best = max((each for each in there if each[0] <= seen), default=None)
            if best and (not given or best[0] > given[0] + 0.001 or best[0] < given[0] - 0.2):
                found.append((given[0] if given else -1.0, name, *best))
            soon = min([soon] + [each[0] - seen for each in there if each[0] > seen])
        if not found:
            return None, max(0.004, soon)
        return [each[1:] for each in sorted(found)], 0.0

    def _line(self):
        shown = max(0.001, time.monotonic() - self._opened)
        painter, gaps, offs = self._painter, sorted(self.gaps), sorted(film - when for _, _, when, film in self.times)
        some = lambda rows, part: 1000 * rows[min(len(rows) - 1, int(len(rows) * part))] if rows else 0.0  # noqa: E731
        made, took = painter.others
        beside = ", %s: %.1f made a second, %.1f ms each" % (" and ".join(kind for kind, _ in self.view.beside), made / shown, 1000 * took / max(1, made)) if self.boards else ""
        if not self.picture:
            return super()._line() + beside
        return super()._line() + beside + ", one picture for all: %.1f made a second, %.1f ms each, %.1f shown a second, %.0f/%.0f/%.0f ms apart, off %.0f/%.0f ms" % (
            painter.made / shown, 1000 * painter.cost / max(1, painter.made), len(self.times) / shown,
            some(gaps, 0.5), some(gaps, 0.99), some(gaps, 1.0), some(offs, 0.01), some(offs, 0.99))

    def close(self):
        self._stopped = True
        with self._painter.there:
            self._painter.there.notify_all()
        self._giving.set()
        super().close(self._threads)
        self._home.clearProperty(self._marks[1])  # only now: until they are gone, what was put aside is not to be seen
        self._painter.close()


class DomeOverlay(StageOverlay):
    """The binaural view (dome.py) in place of the room: `view.dome` says from where, and `view.seat` how opaque the listener
    is, `view.headphones` whether they have them; `look`: one of dome.LOOKS; `layers`: its colours (colours.layers())."""

    def __init__(self, media_dir, view, look, object_lines, balls, loudness, log, sizes=False, offset=0.0, display=None, layers=None):
        how = {"dome": view.dome, "look": look, "listener": view.seat, "object_lines": object_lines,
               "sizes": sizes, "layers": layers, "headphones": view.headphones}
        Panel.__init__(self, media_dir, view, how)
        self.cubes, self.alone, self.high = None, False, True  # there are no speakers
        self._made_of(how, balls, loudness, log, offset, display)

    def set_cubes(self, cubes):
        pass


class HeatStageOverlay(DomeOverlay):
    """A map of the film's sound (heatstage.py) in place of all that is in the room, or in the sphere of the binaural view:
    `look`: "sheet", "balls", "fog" or "dots"; `colours`: heat.palette()'s; `room`: the listener's as the settings keep it, None for the
    original mix."""

    called = "heat"

    def __init__(self, media_dir, view, look, colours, balls, loudness, log, room=None, offset=0.0, display=None):
        how = {"heat": look, "colours": colours}
        how.update({"dome": view.dome, "listener": view.seat, "headphones": view.headphones} if view.dome else {"room": room, "seat": (view.seat_kind, view.seat)})
        Panel.__init__(self, media_dir, view, how)
        self.cubes, self.alone, self.high = None, False, True
        self._made_of(how, balls, loudness, log, offset, display)


class BesideOverlay(DomeOverlay):
    """One of one's own views that has no room: only the levels, the plan of the objects, or both (View.beside). `look` is what the
    room would show, a heat map or None: only for whoever asks."""

    def __init__(self, media_dir, view, balls, loudness, log, look=None, offset=0.0, display=None):
        Panel.__init__(self, media_dir, view, room=False)
        self.cubes, self.alone, self.high = None, False, True
        self._made_of(None, balls, loudness, log, offset, display)
        self.look = self._usual = look
