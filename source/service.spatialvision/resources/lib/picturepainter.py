"""Draw the analysis of the video's picture, as often as the video has another one if the box can, in a process of its own.

  python3 picturepainter.py <options, as JSON> <where to put the pictures>

It is told on its input, a line of JSON each time: what the video says of itself ("facts"), which video it is
("film"), whether it is held ("held"), and which of its pictures Kodi shows ("shown"); and of one in two layers, of which it
has the first, what the second adds, scene after scene ("lights", secondlayer.py), and its time ("clock"). It answers with a line
for each of its pictures: when the video's own was shown, and where its lightest point is; and with another for those of
the other windows (scopes.arrangement()). Kodi's side is pictureoverlay.py, which has them go on as the video's do.

Each picture is looked at by the box's graphics chip (gpu.Eye), else by its own libraries (filters.Eye), or, where neither
is there, a smaller one in parts, by some processes at once (Crew). The next ones are read meanwhile (Reader). What is measured of it, the numbers and the
tools are the work of another process (Bench), some times a second, so that the picture does not wait for them. The
numbers are only changed a few times a second, or nobody could read them. The lightest point's mark follows each picture.

Every picture of the video is drawn if this can be done as fast as they come, else one in two, in three..., always as
far apart (Pace).

The tools that go on with the video are made by the graphics chip too (plots.py), for each of its pictures or for one in two; without
it, by Bench, some times a second. What that chip is asked for (Desk.begin()) is taken once it is done (Desk.end()), or once
the next picture is there: meanwhile that one is read.

Where the video chip draws the heat map itself (chip.py), no picture is made here: only what is measured of them, and where
a black bar is to be covered, should the video's own have light in it.

While nobody looks, there is no such process, and nothing is read of the video.
"""

import collections
import contextlib
import ctypes
import json
import math
import mmap
import os
import pickle
import queue
import select
import shutil
import struct
import sys
import threading
import time

import analysis
import atonce
import capture
import ending
import fastcores
import filters
import gpu
import keptfiles
import layer
import plots
import scopes
import secondlayer

WIDE, HIGH = 384, 216  # of the picture Crew measures
SHARE = 0.95  # parts of its time it may work, at most: a slower box has fewer pictures
PLENTY = 0.9  # of that: with less to do, more are drawn sooner
WAITING = 2  # pictures read that may wait to be drawn, at most
AHEAD = 8  # and drawn, to be shown: more than there are while Kodi's side waits (pictureclock.Clock.MOST)
MEASURE = 0.1  # seconds between two that are measured for the tools, at least
LOOK = 0.003  # and between two looks whether the graphics chip is done
LIT, FEW = 6, 200  # a black bar has light in it if one of its numbers in so many is over that: the chip keeps what is less black
LOOKED = 0.12  # seconds between two looks at the black bars where the chip draws « Couleurs étendues » and there are no tools
NUMBERS = 0.3  # seconds between two looks of the numbers, at least, but when the light changes by that much, on
CHANGE = 0.03  # the PQ curve from 0 to 1: another scene
CURVE = 0.2  # the same where only « Courbe de luminosité » needs them so often: that is a point of it
SELDOM = 0.5, 0.4  # both, where Kodi has the 3D view to load as well as the picture (Desk.crowds): the film is to go on as ever
FEWER = 3  # and the tools that go on with the video are made for one in so many of its pictures, at most
AFTER = 5  # and how much later than the others its turn comes (nice)
WRITTEN = {"window", "cie"}  # those with numbers written in them, by Bench, where the graphics chip draws them
# About what each costs, in thousandths of a second of the box: with more than so much of it, two processes draw them (_shared()).
COSTS, ALONE = {"parade": 40, "vector": 28, "histogram": 17, "wave": 16, "cie": 13, "time": 8, "facts": 4}, 60
HANDS = 3  # processes to measure a picture, at most: a fast core is left to Kodi
BESIDE = 0.08  # and between two where the 3D view is there as well, in one of one's own views: one in two
HELD = 0.5  # seconds between two looks while the video is held
STILL = 0.25  # seconds of the same picture after which all of it is drawn, and then nothing until another comes
MISSED = 8  # pictures not to be had, one after the other, before Kodi is told
WHOLE = 0.0, 0.0, 1.0, 1.0  # the video over all of the display


def _hurry():
    """Keep to the fast cores, if some are slower, and have no thread wait long for another."""
    sys.setswitchinterval(0.0005)
    fastcores.keep_to()
    try:  # the memory of a picture is used again for the next, not given back to be asked for anew, page after page
        for what, most in ((-4, 0), (-8, 1), (-1, 1 << 28)):  # mallopt()'s: no memory apart for large ones, one place for all, how much is kept
            ctypes.CDLL(None).mallopt(what, most)
    except (AttributeError, OSError, TypeError):
        pass


class Crew:
    """Measures a picture in parts, some lines each, one for each of its processes: they are made from this one
    (os.fork), with its tables, and leave when it does. Without them, as on a PC, it is done here."""

    wide, high = WIDE, HIGH

    def __init__(self, tables, colours, far):
        self.tables, self.asked, self.hands = tables, (colours, far), []
        analysis.Picture(bytes(32 * 2 * 3), 32, 2, tables).told(*self.asked)  # the tables made when first asked
        count = min(HANDS, len(os.sched_getaffinity(0)) - 1) if hasattr(os, "fork") else 0
        self.lines = HIGH // count if count > 1 else HIGH
        for _ in range(count if count > 1 else 0):
            (theirs, ours), (back, give) = os.pipe(), os.pipe()
            if not os.fork():
                try:
                    for put, get in self.hands:  # else those before would not see this process gone
                        put.close(), get.close()
                    os.close(ours), os.close(back)
                    nothing = os.open(os.devnull, os.O_RDWR)
                    os.dup2(nothing, 0), os.dup2(nothing, 1)  # these are between Kodi and this process
                    self._hand(os.fdopen(theirs, "rb"), os.fdopen(give, "wb"))
                finally:
                    os._exit(0)
            os.close(theirs), os.close(give)
            self.hands.append((os.fdopen(ours, "wb"), os.fdopen(back, "rb")))

    def _hand(self, get, give):
        size = WIDE * self.lines * 3
        while True:
            data = get.read(size)
            if len(data) < size:
                return
            parts = analysis.Picture(data, WIDE, self.lines, self.tables).told(*self.asked)
            give.write(struct.pack("<%dI" % len(parts), *map(len, parts)) + b"".join(parts))
            give.flush()

    def picture(self, data):
        if not self.hands:
            return analysis.Picture(data, WIDE, HIGH, self.tables)
        size = WIDE * self.lines * 3
        for k, (put, _) in enumerate(self.hands):
            put.write(data[k * size : (k + 1) * size])
            put.flush()
        told = []
        for _, get in self.hands:
            sizes = struct.unpack("<9I", get.read(36))
            told.append([get.read(each) for each in sizes])
        return analysis.joined(WIDE, HIGH, self.tables, told)

    @staticmethod
    def glance(picture):
        """About how light it is, from 0 to 1."""
        return analysis.glanced(picture.curve(), 255)

    def rest(self, data, picture):
        """What Bench needs of it: all that was measured, of every other point."""
        small = picture.half()
        small.curve(), small.strongest(), self.asked[0] and small.beyond()
        return [getattr(small, name) for name in ("r", "g", "b", "_curve", "_strongest", "_beyond")]


class Bench:
    """What is measured of a picture, the numbers and the tools, done by a process of its own: while it is at it, the next
    ones are shown. Without such a process, as on a PC, it is done here."""

    def __init__(self, options, tables, tools, colours, folder, first=True, under=None, boxes=None):
        """`tools`: {name: (how wide it is, how high)}, "window" too, the picture's; `colours`: whether how far they go is
        measured; `first`: whether the numbers are its own, not those of another beside it; `under`: those in which the graphics
        chip draws what goes by, None if it draws nothing: what is under that is given in `got` (plots.Plots.ground()); `boxes`: where each
        window is, if they are made finer than a display of 1080 lines has points: each is given once, then only what changes of it
        (scopes.areas()); None if they are not."""
        self._made, self.under, self.got = (options, tables, tools, colours, folder, first), under, {}
        self.boxes = boxes
        self._put, self._busy = None, False
        if hasattr(os, "fork"):
            # Room for what is given, which both have: through a pipe it would come little by little, and be waited for.
            self._shelf = mmap.mmap(-1, max(1, sum(4 * wide * high for name, (wide, high) in tools.items() if name in (under or ()))))
            (theirs, ours), (back, give) = os.pipe(), os.pipe()
            _widen(ours), _widen(give)
            if not os.fork():
                try:
                    os.close(ours), os.close(back)
                    os.dup2(os.open(os.devnull, os.O_RDWR), 0)  # what it makes, it tells Kodi itself
                    self._sit(os.fdopen(theirs, "rb"), os.fdopen(give, "wb"))
                except (BrokenPipeError, FileNotFoundError):
                    pass  # closed while it was at it
                except Exception as err:  # noqa: BLE001 - told in Kodi's log: whoever has begun it only sees it gone
                    _say(log="picture analysis: the numbers stopped: %s: %s, line %d" % (type(err).__name__, err, _line_of(err)))
                finally:
                    os._exit(0)
            os.close(theirs), os.close(give)
            self._put, self._get = os.fdopen(ours, "wb"), os.fdopen(back, "rb")
        else:
            self._ready()

    def _ready(self):
        options, self.tables, tools, self.colours, self.folder, first = self._made
        media, words = scopes.load(options["media"], bool(self.boxes)), scopes.Words(options["words"], options["language"])
        view = options["view"]
        self.window = self.bars = self.spot = self.half = None
        self.once = {}  # what is made once
        if "window" in tools:
            self.window = scopes.Window(media, words, view, tools["window"], bool(options.get("lent")))
        elif view and first:
            self.bars = scopes.Bars(media, words, view)
        if view == "heat" and options["layout"] != "inset" and options["peak"] and first:
            self.spot = scopes.Spot(media, words)
            self.once = {"mark": self.spot.mark()}
        self.tools = {name: scopes.KIND[name](media, words, size, self.tables) for name, size in tools.items() if name != "window"}
        self.past, self.said, self._given, self._moves = scopes.Past(), None, {}, {}
        if self.boxes:
            for name, tool in [("window", self.window)] * bool(self.window) + list(self.tools.items()):
                if name != "facts":  # which nothing is under
                    self.once[name] = tool.base.png()

    def _sit(self, get, give):
        with contextlib.suppress(AttributeError, OSError):
            os.sched_setaffinity(0, range(os.cpu_count()))  # the slow cores too (_hurry()): the others have the pictures to make
        self._ready()
        while True:
            try:
                asked = pickle.load(get)
            except EOFError:
                return
            at, given = 0, {}
            for name, points in self._draw(*asked).items():
                given[name] = slice(at, at + len(points))
                self._shelf[given[name]] = points
                at += len(points)
            pickle.dump(given, give, pickle.HIGHEST_PROTOCOL)
            give.flush()

    def _draw(self, number, size, rest, peak, bars, film, held, facts, values, numbers, part=None):
        whole = analysis.made(*size, self.tables)  # only what follows is known of it
        whole._peak, whole.bars = peak, bars
        if isinstance(rest, bytes):  # filters.Eye's: gpu's and Crew's come measured
            self.half = self.half or filters.Half(self.tables, self.colours, self.folder)
            if len(rest) == 3 * whole.count:
                whole._curve, whole._strongest = self.half.light(rest)
                rest = filters.halved(rest, *size)
        whole._small = self.half.picture(rest) if isinstance(rest, bytes) else analysis.made(size[0] // 2, size[1] // 2, self.tables, *rest)
        found, made = whole.measure(self.colours), {}
        if part is not None and "p3" in found:
            found.update(zip(("p3", "more"), part))
        l1 = facts.get("dovi", {}).get("l1")
        self.past.add(film, found, held, l1 and (l1[2], l1[1]))
        if numbers and self.boxes:
            if self.bars:
                scale, title = self.bars.sheets(found)
                self._change("scale", scale.cut(scopes.TILES), made)
                self._change("title", [title], made)
            elif self.window:
                self._change("window", self.window.parts(found), made)
        elif numbers and self.bars:
            made["scale"], made["title"] = self.bars.pngs(found)
        elif numbers and self.window:
            made["window"] = self.window.sheet(found) if self.under else self.window.png(found)
        if numbers and self.spot:
            made["spot"], made["spot_left"] = self.spot.png(found), self.spot.png(found, True)
        if numbers and self.once:
            made.update(self.once)
            self.once = {}
        if numbers or self.said is None:
            self.said = found
        under = {}
        if self.tools:
            shown = scopes.Shown(None, None if self.under is not None or self.boxes else whole.inside(), found, list(self.past.times), self.past.most, facts, self.said, values, numbers)
            for name, tool in self.tools.items():
                if self.boxes:
                    if numbers or name == "time":
                        self._change(name, tool.parts(shown), made)
                elif self.under and name in self.under:
                    if numbers:
                        sheet = tool.base.copy()
                        tool.written(sheet, shown)
                        under[name] = plots.bgra(sheet.points, sheet.inks)
                elif numbers or name not in scopes.CALM or self.under is not None and name == "time":
                    made[name] = tool.png(shown)
        if self.under and "window" in made:
            sheet = made["window"]
            if "window" in self.under:
                under["window"] = plots.bgra(sheet.points, sheet.inks)
                del made["window"]
            else:
                made["window"] = sheet.png()
        if made:
            _give(self.folder, number, made, **({"moves": self._moves} if self._moves else {}))
            self._moves = {}
        return under

    def _change(self, name, parts, made):
        """Give those of the window that are not as they were. The one that goes about is told where it is."""
        for k, part in enumerate(parts):
            which = name if name == "title" else "%s%d" % (name, k)
            if which == "time4":
                at = (-400, -400)
                if part:
                    (x, y, wide, _), (left, top) = self.boxes[name], part.area[:2]
                    at = round(x + left * wide / part.wide, 2), round(y + top * wide / part.wide, 2)
                if self._given.get("at") != at:
                    self._given["at"] = self._moves[which] = at
            was = self._given.get(which)
            if part and not (part.same(was) if was else not any(part.points)):
                self._given[which], made[which] = part, part.png(self.bars.TITLE[0]) if name == "title" else part.png()

    def ask(self, *what):
        """Have that done (_draw()), once the last asked for is (free())."""
        if self._put is None:
            self.got = self._draw(*what)
            return
        pickle.dump(what, self._put, pickle.HIGHEST_PROTOCOL)
        self._put.flush()
        self._busy = True

    def free(self, wait=False):
        """Whether it has nothing to do; `wait`: until then."""
        if self._busy and (wait or select.select([self._get], [], [], 0)[0]):
            try:
                self.got = {name: self._shelf[place] for name, place in pickle.load(self._get).items()}
            except EOFError:
                raise BrokenPipeError  # it is gone
            self._busy = False
        return not self._busy


class Aside(threading.Thread):
    """Does one thing while this goes on with another: the graphics chip and the files take their time without Python."""

    def __init__(self):
        super().__init__(daemon=True)
        self._asked, self._made, self._busy = queue.SimpleQueue(), queue.SimpleQueue(), False
        self.start()

    def run(self):
        while True:
            do, what, named = self._asked.get()
            try:
                made = do(*what, **named), None
            except Exception as err:  # noqa: BLE001 - raised where it is asked for
                made = None, err
            self._made.put(made)

    def ask(self, do, *what, **named):
        self.had()
        self._busy = True
        self._asked.put((do, what, named))

    def had(self):
        """What came of the last thing asked for, once it is done; None if that was told already."""
        if not self._busy:
            return None
        (made, wrong), self._busy = self._made.get(), False
        if wrong:
            raise wrong
        return made


class Desk:
    """Everything that is drawn, for one look: `options` are pictureoverlay.look()'s."""

    def __init__(self, options, folder):
        self.o, self.view = options, options["view"]
        self.lent = bool(options.get("lent"))  # whether the chip draws the picture
        self.crowds = bool(self.view and options.get("room")) and not self.lent  # whether Kodi has it to load beside the 3D view
        self.numbers, self.curve = SELDOM if self.crowds else (NUMBERS, CURVE)
        # Whether « Couleurs étendues » has the colours themselves: only the graphics chip can do that here.
        self.real = self.view == "wide" and not options.get("solid") and (self.lent or not options.get("plain") and gpu.there())
        scopes.use_look(options["black"], options["opacity"], options["edges"], options["names"], options.get("cie", 0), options.get("wave", 0), self.real)
        self.tables = analysis.Tables(options["curve"], capture.MATRIX)
        found = scopes.arrangement(self.view, options["layout"], options["corner"], options["size"], options["tools"], options["dovi"],
                                   options.get("places"), options["names"], options.get("boxes"), options.get("cie", 0))
        self.tools = {name: size for name, _, size in found if name == "window" or name in scopes.KIND}
        sheets = [] if options.get("plain") or not gpu.there() else scopes.sheets([each for each in found if not (self.lent or self.crowds) or each[0] != "window"])
        chip = {name for _, _, members in sheets for name, _, _ in members}  # those the graphics chip is to make (plots.py)
        fine = options.get("fine") and not options.get("plain") and gpu.there()
        boxes = {name: box for name, box, _ in found} if fine else None
        # How far the colours go is only worked out where it is shown.
        colours = self.view == "wide" or not {"cie", "facts"}.isdisjoint(self.tools)
        # First: else Crew's would keep them from ending.
        shared = [{name: size for name, size in self.tools.items() if fine or name in WRITTEN or name not in chip}] if chip else _shared(self.tools)
        under = (set() if fine else chip & WRITTEN) if chip else None
        self.benches = [Bench(options, self.tables, tools, colours and not k, folder, not k, under, boxes) for k, tools in enumerate(shared)]
        self.drawn = bool(self.view) and not self.lent and "window" not in chip  # whether it is drawn here: else it is only measured, or among the tools
        self.marked = self.view == "heat" and options["layout"] != "inset" and options["peak"]  # its lightest point
        self.eye = self._eye(colours, folder)
        self.plots = self._plots(sheets) if chip else None
        self.edges = analysis.Edges(max(1, round(self.eye.wide / 960)), bool(self.camera), self.camera and self.camera.colours)
        self.folder, self.whole = folder, False  # whether the last time was all of it
        self._files = keptfiles.Files(folder)  # for a picture that is not one of numbered colours
        self.plain = not isinstance(self.eye, Crew) and filters.reads("bmp")
        self._asked = self._numbers = self._light = 0.0  # when, for the first two; for how much light the numbers were
        self._changed = False
        self._film, self._lit, self._covered = None, set(), [0.0] * 4  # which black bars of that video have light in them
        self._counted = None  # the picture the chip draws of « Couleurs étendues » (layer.Counted)
        self._place = WHOLE  # where the video was on the display the last time
        self._looks, self.gives = Aside(), Aside()  # for the black bars, for the files: here, once all the processes are made

    def _eye(self, colours, folder):
        without, far, size, self.camera = self.o.get("plain", 0), self.view == "wide", self.o.get("copy", capture.SMALL), None
        if without < 1:
            try:
                if self.drawn and tuple(size) == capture.SHARP and gpu.there():
                    self.camera = capture.own(size, self.o.get("device"), self.o.get("colours") if far else None)
                return gpu.Eye(self.tables, far, *size, self.drawn, self.camera, self.real and not self.lent)
            except filters.Missing as err:
                if self.real and not self.lent:
                    raise  # picture.py starts another process, which goes without: its scale is not the same
                self.camera = None
                _say(log="picture analysis: %s, the box's libraries do it" % err)
        if without < 2:
            try:
                return filters.Eye(self.tables, far, folder)
            except filters.Missing as err:
                _say(log="picture analysis: %s, a smaller picture is measured" % err)
        return Crew(self.tables, colours, self.view == "wide")

    def _plots(self, sheets):
        if not isinstance(self.eye, gpu.Eye):
            raise filters.Missing("the graphics chip draws no windows")  # picture.py starts another process, which goes without
        media, words = scopes.load(self.o["media"]), scopes.Words(self.o["words"], self.o["language"])
        tools = {name: scopes.KIND[name](media, words, size, self.tables) for _, _, members in sheets for name, _, size in members if name != "window"}
        made = plots.Plots(self.eye, self.tables, sheets, tools, scopes.palette(self.view, self.tables) if self.view and not self.real else None,
                           bool(self.benches[0].boxes))
        made.beside = self.drawn
        if self.crowds:
            made.least = made.every = max(FEWER, made.least)
        return made

    def begin(self, number, data, facts, film, held, values=0, whole=False, light=None):
        """Have a picture drawn, which end() gives; with all of the windows if `whole`, else those whose turn it is. `values`: what
        « Courbe de luminosité » shows (scopes.Shown.how); `light`: what the second layer adds."""
        now, size = time.monotonic(), (self.eye.wide, self.eye.high)
        chip, numbers = isinstance(self.eye, gpu.Eye), whole or self._changed or now - self._numbers >= self.numbers
        measured = all([bench.free(whole) for bench in self.benches]) and (
            numbers or (now - self._asked >= self.curve and "time" in self.tools if self.plots else self.tools and now - self._asked >= MEASURE))
        self._looks.ask(self.edges.look, data, *size, film, now)
        if chip:
            self.eye.add(light)
            self.eye.begin(data, bool(measured))
        bars, place = self._looks.had(), self._place
        if numbers or whole:
            place = capture.placed() or WHOLE
        if self.plots:  # asked for now, and read once the graphics chip is done with all of it
            for bench in self.benches:
                under, bench.got = bench.got, {}
                for name, points in under.items():
                    self.plots.ground(name, points)
            self.plots.draw(bars, self.edges.hidden, place, whole)
        if chip:
            self.eye.asked()
        self._begun = number, data, facts, film, held, values, whole, now, bars, place, measured, numbers

    def done(self):
        """Whether end() has nothing to wait for."""
        return not isinstance(self.eye, gpu.Eye) or self.eye.done()

    def end(self, shown=0):
        """(the picture, or its name if it is in its file already, or None if it is not drawn here; {"spot": where the lightest point is, "cover": how much is to be black
        above, below, at the left and at the right, "place": where the video is}, in parts of the display, each when it is to
        change). `shown`: the last one Kodi has."""
        number, data, facts, film, held, values, whole, now, bars, place, measured, numbers = self._begun
        size = self.eye.wide, self.eye.high
        picture = self.eye.picture(data)
        picture.bars, picture.hidden = bars, self.edges.hidden
        made, more = None, {}
        if self.drawn and self.real:
            made = "picture_%d.dds" % number
            self.eye.write(self._files.at(os.path.join(self.folder, made), *size), picture.hidden)
        elif self.drawn:
            made = scopes.picture_png(picture, self.view, self.tables, self.plain)
        light = self.eye.glance(picture)
        if measured:
            self._asked = now
            if numbers:
                self._numbers, self._light = now, light
            rest = self.eye.rest(data, picture)
            peak = picture.peak() if rest is not data else None  # else it is worked out there
            less, bars = size, picture.bars
            if isinstance(self.eye, gpu.Eye):  # what it gets is every other point of a picture of that size
                less = tuple(2 * side for side in self.eye.FEW)
                bars, peak = _lesser(size, less, bars, peak)
            part = self._part(picture.bars, size, place) if self._counted else None
            for bench in self.benches:
                bench.ask(number, less, rest, peak, bars, film, held, facts, values, numbers, part)
            for bench in self.benches if whole else ():
                bench.free(True)  # they all come at once
        self._changed = abs(light - self._light) > CHANGE  # the next one's numbers are to be told at once
        if self.plots:
            more["sheets"] = self.plots.write(number, shown, self.folder)
        if place != self._place:
            self._place = place
            if self.drawn:
                more["place"] = place
        left, top, wide, high = place
        if self.marked:
            y, x = divmod(picture.peak()[1], size[0])
            more["spot"] = round(left + (x + 0.5) / size[0] * wide, 5), round(top + (y + 0.5) / size[1] * high, 5)
        if self.lent:
            above, below, before, after = self._cover(data, *size, picture.hidden, film)
            covered = [round(part and beside + part * across, 5) for part, beside, across in (
                (above, top, high), (below, 1 - top - high, high), (before, left, wide), (after, 1 - left - wide, wide))]
            if covered != self._covered:
                self._covered = more["cover"] = covered
        self.whole = whole
        return made, more

    def count(self, address, wide=3840):
        """Where the chip's picture is from now on, None if there is none: how much is beyond Rec.709 is counted there, in what is seen."""
        try:
            self._counted, self._parted = address and layer.Counted.at(address, wide), None
        except (OSError, ValueError, AttributeError) as err:
            self._counted = None
            _say(log="picture analysis: the colours are counted in the copy: %s" % err)

    def _part(self, bars, size, place):
        """As the numbers have it: looked at when these are told."""
        if self._parted is None or self._numbers == self._asked:
            (above, below), (before, after) = bars
            left, top, wide, high = place
            across, down = wide / size[0], high / size[1]
            self._parted = self._counted.part(left + before * across, top + above * down, wide - (before + after) * across, high - (above + below) * down)
        return self._parted

    def give(self, number, picture, **more):
        """What end() gave, for Kodi."""
        if self.plots:
            self.plots.leave()
        if isinstance(picture, str):
            more["there"], picture = {"picture": picture}, None
        _give(self.folder, number, {"picture": picture} if picture else {}, number=number, **more)

    def _cover(self, data, wide, high, hidden, film):
        """How much of the video is to be covered on each side: the black bar of this very picture, where the video has
        light in its bars, from the first time on."""
        if film != self._film:
            self._film, self._lit = film, set()
        (above, below), (left, right) = hidden
        line = 3 * wide
        columns = lambda first, last: b"".join(data[at::line] for at in range(3 * first, 3 * last))  # noqa: E731
        # Without the last line, which may have some of the picture.
        sides = ((above, high, lambda: data[: (above - 1) * line]), (below, high, lambda: data[(high - below + 1) * line :]),
                 (left, wide, lambda: columns(0, left - 1)), (right, wide, lambda: columns(wide - right + 1, wide)))
        for side, (bar, _, points) in enumerate(sides):
            if bar > 1 and side not in self._lit:
                told = points()
                if FEW * len(told.translate(None, bytes(range(LIT + 1)))) > len(told):
                    self._lit.add(side)
        return [round(bar / size, 5) if bar and side in self._lit else 0.0 for side, (bar, size, _) in enumerate(sides)]


def _shared(tools):
    """Those of each process that draws them: a second one with much to draw, for those that take the longest. What tells how
    far the colours go is the first one's: only one of them measures it."""
    cost, other = sum(COSTS.get(name, 0) for name in tools), []
    if cost > ALONE and hasattr(os, "fork"):
        for name in COSTS:
            if name in tools and sum(COSTS[each] for each in other) < cost / 2 and name not in ("cie", "facts"):
                other.append(name)
    parts = [{name: size for name, size in tools.items() if (name in other) == second} for second in (False, True)]
    return parts if other else parts[:1]


def _lesser(size, less, bars, peak):
    """The same of that picture `less` wide and high: its black bars, its lightest point."""
    (wide, high), (top, at) = size, peak
    line, column = divmod(at, wide)
    bars = tuple(tuple(-(-each * less[0] // wide) for each in pair) for pair in bars)
    return bars, (top, line * less[1] // high * less[0] + column * less[0] // wide)


def _say(**what):
    os.write(1, json.dumps(what, separators=(",", ":")).encode() + b"\n")  # one line at once: two processes do


def _give(folder, turn, made, sheets={}, there={}, **more):
    """Leave these pictures, {window: its own}, for Kodi, which takes them away once it has others; `sheets`: {number: name} of
    those that are there already (plots.Plots.write()), which it leaves; `there`: {window: name} of others that are."""
    files = {name: "%s_%d.%s" % (name, turn, "bmp" if picture[:2] == b"BM" else "png") for name, picture in made.items()}
    for name, picture in made.items():
        with open(os.path.join(folder, files[name]), "wb", buffering=0) as file:
            file.write(picture)
    files.update(there)
    files.update(("sheet%d" % k, name) for k, name in sheets.items())
    _say(files=files, **more)


def _line_of(err):
    """Where it went wrong: the last line of this add-on's own it passed."""
    at = err.__traceback__
    while at and at.tb_next:
        at = at.tb_next
    return at.tb_lineno if at else 0


def _widen(pipe):
    """Have a pipe take a whole picture at once, where it can."""
    try:
        import fcntl

        fcntl.fcntl(pipe, 1031, 1 << 20)  # F_SETPIPE_SZ
    except (ImportError, OSError):
        pass


def _listen(told):
    """What Kodi says, as it comes; None once it wants this gone. By a way in of its own: Python waits a second for sys.stdin at its end
    if a thread still has it then."""
    try:
        with open(0, "rb", closefd=False) as heard:
            for line in heard:
                told.put(json.loads(line))
    except (OSError, ValueError):
        pass
    told.put(None)


class Reader(threading.Thread):
    """Reads the video's pictures, each as it is shown, whatever is done of the last ones, as long as they are wanted
    (`go`). They come with what Kodi says, `told`: (it, when it was shown), the same again when the video has no other
    for a while (`wait`)."""

    def __init__(self, camera, curve, told):
        super().__init__(daemon=True)
        self._camera, self._curve, self._told = camera, curve, told
        self.wait, self.go = STILL, threading.Event()
        self.go.set()
        self.follow = capture.Follow(camera, capture.Beat(capture.COUNT if camera.real else ""))
        self.start()

    def run(self):
        self._camera.asked, last, failed = atonce.last, None, 0
        while True:
            if not self.go.is_set():
                self._camera.leave()
                self.go.wait()
            if self._camera.own:  # two copies of the same picture: the first is to be asked for as soon as it is there
                atonce.first()  # and until both are, or it only holds the others up
            got = self.follow.next(self._curve, self.wait)
            last = got[0] if got else None if self._camera.error else last
            failed = failed + 1 if last is None else 0
            if failed > 1:
                time.sleep(HELD)  # else once more, at once: one may fail
            self._told.put((last, got and got[1] or time.monotonic()))


class Pace:
    """One in how many of the video's pictures is drawn (capture.Follow.at_least()): as many as there is time for. The tools are
    the first to have fewer (plots.Plots.every)."""

    FIRST = 12  # pictures that tell nothing: everything is still beginning

    def __init__(self, follow, apart=0.0, plots=None):
        """`apart`: seconds between two of them, at least."""
        self._follow, self._took, self._count, self._apart, self._plots = follow, 0.0, -self.FIRST, apart, plots
        if plots and plots.beside:
            plots.every = max(3, plots.least + 1)  # beside a large picture they get closer as there is time, not the other way round
        self._calm, self._patience = 0, 3  # looks in a row with time for more, and how many it takes
        self._short = False  # whether there was a little too little of it at the last one

    def add(self, took):
        plots = self._plots
        if self._count < 0:
            self._took = 0.0
            if plots:
                plots.spent = 0.0
        self._took, self._count = self._took + took if self._count >= 0 else 0.0, self._count + 1
        if self._count < 24 and self._took < 1.0:
            return
        every = self._follow.every or capture.PACE
        part = self._took / self._count / SHARE / every
        few = max(1, math.ceil(self._apart / every - 0.05))
        need = max(few, math.ceil(part))
        tools = plots.spent / self._count / SHARE / every if plots else 0.0
        self._took, self._count = 0.0, 0
        if plots:
            plots.spent = 0.0
        least = self._follow.least
        if need > least:
            if plots and plots.every < max(3, plots.least + 1):
                plots.every += 1
            elif least >= few and part < (1.15 if self._short else 1.3) * least:
                # It may only be a moment, as when Kodi opens a menu; and one picture left out now and then is less than one in two.
                self._short = True
                return
            else:
                self._follow.at_least(need)
            self._short = False
            self._calm, self._patience = 0, min(48, 2 * self._patience)
            return
        more, self._short = need < least, False
        if not more and plots and plots.every > plots.least:  # what it would be with the tools' pictures one step closer
            part += tools / (plots.every - 1)
            more = part <= least
        self._calm = 0 if not more else self._calm + (1 if part > PLENTY * (need if need < least else least) else 3)
        if self._calm >= self._patience:
            self._calm = 0
            if need < least:
                self._follow.at_least(need)
            else:
                plots.every -= 1


def _work(desk, told):
    camera = desk.camera or capture.Camera(desk.eye.wide, desk.eye.high, desk.o.get("device"))
    reader = Reader(camera, desk.o["curve"], told)
    # The tools alone: no more than they are drawn. Nor where nothing goes on with each picture: the chip draws « Couleurs étendues » itself.
    apart = LOOKED if desk.lent and desk.view == "wide" and not desk.tools else BESIDE if desk.o.get("room") else 0.0 if desk.view or desk.plots else MEASURE
    if apart == BESIDE:
        reader.follow.at_least(2)
    pace = Pace(reader.follow, apart, desk.plots)
    waiting = collections.deque()  # (a picture to draw, when the video showed it)
    facts, film, held, values = desk.o["facts"], None, False, 0
    number = shown = missed = 0
    last, still = None, 0.0  # the last one drawn, and since when it is the same
    second, lit = secondlayer.Second(), None  # and what was added to that
    begun = None  # the one the graphics chip is at: (when the video showed it, how long it took so far)

    def end():
        nonlocal begun
        (at, took), begun, began = begun, None, time.monotonic()
        desk.gives.had()  # what the last ones were made in is free again
        picture, more = desk.end(shown)
        so_far = took + time.monotonic() - began
        desk.gives.ask(desk.give, number, picture, at=round(at, 4), took=round(so_far, 4), **more)
        if not desk.whole:  # else it waited for the tools
            pace.add(took + time.monotonic() - began)

    while True:
        room = number - shown < AHEAD  # else Kodi shows none of them now: no use making others
        reader.go.set() if room else reader.go.clear()
        if begun and (waiting or desk.done()):
            end()
        try:
            news = told.get_nowait() if room and waiting else told.get(timeout=LOOK if begun else 1.0)
        except queue.Empty:
            if begun:
                continue
            news = None if room and waiting else {}
        else:
            if news is None:
                return
        if isinstance(news, tuple):
            missed = 0 if news[0] is not None else missed + 1
            if missed and not camera.able and camera.own:
                raise filters.Missing("the box gives the video's own numbers no more")
            if missed == MISSED:
                _say(none=camera.error or "nothing was read")
            if not missed:
                waiting.append(news)
                if len(waiting) > WAITING:
                    waiting.popleft()
            continue
        if news is not None:
            if "leave" in news:  # Kodi may still be loading one: the add-on deletes them, once its threads are done
                desk.kept = True
                return
            second.hear(news)
            if "counted" in news:
                desk.count(news["counted"], news.get("across", 3840))
            facts, film, held, values, shown = (news.get(name, was) for name, was in (
                ("facts", facts), ("film", film), ("held", held), ("values", values), ("shown", shown)))
            reader.wait = HELD if held else STILL
            if "facts" in news:
                last = None  # drawn again, should the picture be the same
            continue
        began = time.monotonic()
        now, at = waiting.popleft()
        light = second.light(at)
        same = now == last and light is lit  # as while the video is held
        still = still if same else began
        if same and (desk.whole or not held and began - still < STILL):
            continue
        last, lit = now, light
        number += 1
        desk.begin(number, now, facts, film, held, values, same or number == 1, light)
        begun = at, time.monotonic() - began


def main(options, directory):
    ending.gently()
    _hurry()
    told, desk = queue.Queue(), None
    try:
        options = json.loads(options)
        if options.get("room") and not options.get("lent") and hasattr(os, "nice"):
            os.nice(AFTER)
        desk = Desk(options, directory)  # before the thread: it makes processes of this one
        threading.Thread(target=_listen, args=(told,), daemon=True).start()
        _work(desk, told)
    except BrokenPipeError:
        pass  # Kodi is gone, or Bench is
    except Exception as err:  # noqa: BLE001 - told in Kodi's log
        _say(log="picture analysis: %s: %s" % (type(err).__name__, err))
    finally:
        if desk:
            with contextlib.suppress(Exception):
                desk.gives.had()  # nothing is written any more after this
        if not getattr(desk, "kept", False):  # Kodi is gone all at once
            shutil.rmtree(directory, ignore_errors=True)


if __name__ == "__main__":
    main(*sys.argv[1:])