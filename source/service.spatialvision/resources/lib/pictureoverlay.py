"""The picture's analysis over the video: the heat map in a window, with the tools chosen, or without it; or over the
whole of the video, alone or with them. Its pictures come from a process of its own (picturepainter.py); here they are only shown. Where the
video chip draws the heat map itself (chip.py), only the scale, the title and the lightest point's mark are.

Each window is one control, or two for the picture's. Three threads see to them, so that the rest of the add-on goes on
meanwhile: one listens to that process, one gives Kodi the picture as often as the video has another, each at its time
(pictureclock.py), one all the others, a few times a second: Kodi may keep a thread waiting for each.
"""

import collections
import json
import math
import os
import queue
import shutil
import subprocess
import tempfile
import threading
import time

import xbmcgui

import atonce
import capture
import ending
import keptfiles
import pictureclock
import scopes
from scopes import said

FULLSCREEN_VIDEO = 12005
FINE = 1440  # lines a display has at least, for the windows to be drawn finer than one of 1080 needs (scopes.load())
POINTS = 2.1e6  # of all that goes on with the video, at most, where the picture is in a window: Kodi loads them all for each of its pictures
TOGETHER = 12  # so many of them told at once, at most: each has a thread that waits for Kodi
APART = 0.03  # seconds between two windows made finer, at least: for the next of Kodi's pictures
COVERS = ("above", "below", "left", "right")  # over the black bars with light in them, where the chip draws
SHADE = "shade"  # and over all of the picture in its box, until the chip draws it there: the video would be seen in it, small


class PictureOverlay:
    """`look`: {"view", "layout", "corner", "size", "black", "opacity", "edges", "names", "peak", "solid", "cie", "wave", "tools", "places"}, as the settings have them (picture.look_of()),
    and "boxes" where each is in a box of its own (picture.owned());
    `facts`: picturefacts.read()'s; `plain`: 1 if the graphics chip is to be left alone (gpu.py), 2 if the box's own
    libraries are too (filters.py); `lent`: whether the chip draws the picture (chip.py); `copy`: how large a one of the video
    is worth reading (capture.size_of()), and of how many `colours` (capture.colours_of())."""

    def __init__(self, media, look, facts, say, language, log, plain=0, device=None, lent=False, copy=capture.SMALL, colours=None):
        self._log, self.gone, self.failed, self._lent = log, False, "", lent
        self.key = self.key_of(look, facts)
        self.sets, self.took, self.late = 0, 0.0, 0  # pictures shown, seconds they took, those not shown: the next was there
        self._opened = time.monotonic()
        self._told = self._lit = self._clock = self._counted = None
        self.window = xbmcgui.Window(FULLSCREEN_VIDEO)
        self._k = (self.window.getHeight() or 1080) / 1080.0  # skins lay their windows out at 1080 or 720 lines
        dovi = "dovi" in facts
        view, tools = look["view"], list(look["tools"])
        self._controls, self._names, self._box = {}, [], (0, 0, 1920, 1080)
        self._in_box, self._drawn = bool(lent and look.get("boxes")), False  # whether the chip draws it in a box of one's own views; whether it does by now
        if lent and not self._in_box:  # first: under all the others
            for name, place in zip(COVERS, self._places(0, 0, 0, 0)):
                self._controls[name] = xbmcgui.ControlImage(*place, *self._whole(), os.path.join(media, "white.png"), 0, "0xFF000000")
                self._names.append(name)
        places, boxes = look.get("places"), look.get("boxes")
        found = scopes.arrangement(view, look["layout"], look["corner"], look["size"], tools, dovi, places, look["names"], boxes, look.get("cie", 0))
        # Where the graphics chip makes those that go on with the video, they are in a few pictures (plots.py), and theirs stay empty.
        self._crowds = bool(look.get("room") and view and not lent)  # whether Kodi has the 3D view to load as well: the picture on its own then, the tools come less often
        sheets = scopes.sheets([each for each in found if not (lent or self._crowds) or each[0] != "window"]) if not plain else []
        # The mark of the lightest point: how large it is, whether its words are at its left, and where they are.
        marked, self._spot, self._left_of, self._at = False, 1.0, False, {}
        self._fine = not plain and xbmcgui.getScreenHeight() >= FINE
        for name, box, drawn in found:
            if name == "ground":  # the video is seen between the windows as it is through them
                self._controls[name] = xbmcgui.ControlImage(0, 0, *self._whole(), os.path.join(media, "white.png"), 0, "0x%02X000000" % round(2.55 * look["opacity"]))
                self._names.append(name)
                continue
            if name == "picture":
                self._box = box
                for each, place in (*((name, (-400, -400, 1, 1)) for name in COVERS), (SHADE, self._around(box))) if self._in_box else ():
                    self._controls[each] = xbmcgui.ControlImage(*place, os.path.join(media, "white.png"), 0, "0xFF000000")
                    self._names.append(each)
            if not lent or name != "picture":
                self._put(name, *box)
            if name == "scale" and self._fine:  # at once: the mark goes over them too
                self._put_areas(name, box, drawn, view, look["names"])
            if name == "window" and boxes:  # its words as large as the window's
                self._spot = box[2] / drawn[0]
            if name == "picture":
                marked = look["layout"] != "inset" and view == "heat" and look["peak"]
                last = "title" if look["layout"] == "full" else "picture"
            if marked and name == last and not any("window" in [each for each, _, _ in members] for _, _, members in sheets):
                self._mark()  # over the scale and the title, under the tools
        for k, (box, _, _) in enumerate(sheets):
            self._put("sheet%d" % k, *box)
        for name, box, drawn in found if self._fine else ():
            if name != "scale":
                self._put_areas(name, box, drawn, view, look["names"])
        if marked and "spot" not in self._names:  # the picture is in one of those
            self._mark()
        if marked:
            self._controls["spot_left"].setVisible(False)
        self.window.addControls([self._controls[name] for name in self._names])
        options = {"media": media, "words": said(say), "language": language, "view": view, "layout": look["layout"], "corner": look["corner"], "size": look["size"],
                   "black": look["black"], "opacity": look["opacity"], "edges": look["edges"], "names": look["names"], "peak": look["peak"], "solid": look.get("solid", False), "cie": look.get("cie", 0), "wave": look.get("wave", 0),
                   "tools": tools, "places": places, "dovi": dovi, "curve": facts["curve"], "facts": facts}
        if boxes:
            options["boxes"] = boxes
        if plain:
            options["plain"] = plain
        if self._fine:
            options["fine"] = True
        points = copy[0] * copy[1] + sum(box[2] * box[3] / scale ** 2 for box, scale, _ in sheets)
        if view and self._box[2] > capture.SMALL[0] and not lent and not plain and copy != capture.SMALL and (look["layout"] == "full" or points <= POINTS):
            options["copy"], options["colours"] = copy, colours
        if lent:
            options["lent"] = True
        if look.get("room") and view:
            options["room"] = True
        if device:
            options["device"] = device  # a file of pictures, for the tests
        self._dir = tempfile.mkdtemp(prefix="spatialvision-")
        env = {name: value for name, value in os.environ.items() if not name.startswith("PYTHON")}
        here = os.path.dirname(os.path.abspath(__file__))
        self._proc = subprocess.Popen(
            self.PYTHON() + [os.path.join(here, "picturepainter.py"), json.dumps(options), self._dir],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)
        self._lock = threading.Lock()
        self._pictures, self._others = queue.Queue(), queue.Queue()
        self._left = collections.defaultdict(collections.deque)  # {window: the files of its last pictures}
        self._at_once = [atonce.Together("spatialvision-picture", begin) for begin in (atonce.first, None)]  # _play()'s and _show()'s
        self._threads = [threading.Thread(target=self._safely, args=work, name="spatialvision-picture", daemon=True)
                         for work in ((self._listen,), (self._play, self._at_once[0]), (self._show, self._at_once[1]))]
        for thread in self._threads:
            thread.start()

    @staticmethod
    def PYTHON():
        return ["nice", "-n", "5", shutil.which("python3") or "/usr/bin/python3"]

    @staticmethod
    def key_of(look, facts):
        """What the windows are made for: another one calls for new ones. Not what the curve shows, told as it goes on."""
        return json.dumps([dict(look, values=0), facts["curve"], "dovi" in facts], sort_keys=True)

    def _mark(self):
        for name, size in (("mark", scopes.Spot.MARK), ("spot", scopes.Spot.SIZE), ("spot_left", scopes.Spot.SIZE)):
            self._put(name, -400, -400, *(self._spot * each for each in size))

    def _put_areas(self, name, box, drawn, view, named):
        (x, y, wide, high), found = box, scopes.areas(name, drawn, view, named) if drawn else ()
        for k, (left, top, across, down) in enumerate(found):
            larger, taller = wide / drawn[0], high / drawn[1]
            self._put("%s%d" % (name, k), x + left * larger, y + top * taller, across * larger, down * taller)
            if name == "time" and k == 4:  # until it is told where it is
                self._controls["time4"].setPosition(-400, -400)

    def _put(self, name, x, y, wide, high):
        k = self._k
        left, top = round(x * k), round(y * k)
        self._controls[name] = xbmcgui.ControlImage(left, top, round((x + wide) * k) - left, round((y + high) * k) - top, "")
        self._names.append(name)

    def tell(self, facts, film, held, lights=None, values=0):
        """What is new of the video. `lights`: secondlayer.Lights, if it is in two layers; `values`: what the curve shows."""
        news = {"facts": facts, "film": film, "held": held, "values": values}
        if news != self._told:
            self._told = news
            self._send(news)
        if lights and lights.number != self._lit:
            self._lit = lights.number
            self._send({"lights": lights.scenes})
        if lights and lights.clock != self._clock:
            self._clock = lights.clock
            self._send({"clock": lights.clock})

    def counted(self, address, wide=3840):
        """Where the picture is the chip makes of « Couleurs étendues » (layer.Layer.picture): the numbers are to be that one's."""
        if address != self._counted:
            self._counted = address
            self._send({"counted": address, "across": wide})

    def _send(self, news):
        try:
            with self._lock:
                self._proc.stdin.write(json.dumps(news, separators=(",", ":")).encode() + b"\n")
                self._proc.stdin.flush()
        except (OSError, ValueError):
            self.gone = True

    def _safely(self, work, *at_once):
        try:
            work(*at_once)
        except RuntimeError:
            pass  # the window is gone
        for each in at_once:
            each.leave()
        self.gone = True
        self._pictures.put(None), self._others.put(None)

    def _listen(self):
        """What that process says."""
        for line in self._proc.stdout:
            told = json.loads(line)
            if "log" in told:
                self._log(told["log"])
            elif "none" in told:
                self.failed = told["none"]
            else:
                told["there"] = time.monotonic()
                (self._pictures if "number" in told else self._others).put(told)

    def _play(self, at_once):
        """The picture, as the video goes on."""
        atonce.first()
        clock, looked = pictureclock.Clock(pictureclock.frame()), time.monotonic()
        told = self._pictures.get()
        while told and not self.gone:
            now = time.monotonic()
            if now - looked > 2:
                clock.frame, looked = pictureclock.frame(), now  # Kodi may have changed it
            clock.ready(told["there"] - told["at"])
            wait = told["at"] + clock.settle() - now if told["files"] else 0  # else there is no picture to go on as the video does
            if wait > 0:
                time.sleep(min(wait, clock.MOST))
                if self.gone:
                    return
            following = None
            if wait < 0 and not self._pictures.empty():
                following = self._pictures.get()
                if following and following["at"] + clock.delay <= now:  # it is its turn already
                    if "picture" in told["files"]:
                        self._left["picture"].append(told["files"]["picture"])
                    for name in ("place", "cover"):  # told once, when it changes
                        if name in told:
                            following.setdefault(name, told[name])
                    told, following = following, None
                    self.late += 1
                    continue
            self._give(told["files"], at_once)
            clock.taken(time.monotonic() - told["at"])
            if not self.sets:
                self._log("picture analysis there after %.1f s" % (time.monotonic() - self._opened))
            self.sets, self.took, self.failed = self.sets + 1, self.took + told["took"], ""
            self._send({"shown": told["number"]})
            if "spot" in told or "cover" in told or "place" in told:
                self._others.put(told)
            told = following or self._pictures.get()

    def _show(self, at_once):
        """All the others, as they come. Those of windows made finer are many, and Kodi loads all it is told of before it draws:
        after the first time, one window for each of its pictures."""
        waits, begun, due = {}, False, 0.0  # {window: ({name: file}, {name: place})}: the turn they are in
        while not self.gone:
            try:
                told = self._others.get(timeout=max(0.001, due - time.monotonic()) if waits else None)
            except queue.Empty:
                told = {"files": {}}
            if not told:
                return
            calls = []
            if "cover" in told:
                for name, place in zip(COVERS, self._places(*told["cover"])) if not self._in_box else ():
                    self._controls[name].setPosition(*place)
                if self._in_box:
                    self._cover(told["cover"])
            if "place" in told:
                self._place(*told["place"])
            if "spot" in told:
                calls = self._moves(*told["spot"])
            elif "number" not in told and not (self._fine and begun):
                self._give(told["files"], at_once, told.get("moves", {}))
                begun = begun or bool(told["files"])
            elif "number" not in told:
                self._sort(told["files"], told.get("moves", {}), waits)
            if waits and time.monotonic() >= due:
                files, moves = waits.pop(next(iter(waits)))
                self._give(files, at_once, moves, calls)
                due = time.monotonic() + APART
            else:
                at_once(calls)

    def _sort(self, files, moves, waits):
        for kind, all_ in enumerate((files, moves)):
            for name, each in all_.items():
                of = waits.setdefault(name.rstrip("0123456789"), ({}, {}))[kind]
                if name in of and not kind:
                    self._left[name].append(of[name])  # never shown: the next one is there
                of[name] = each

    def _give(self, files, at_once, moves={}, calls=()):
        """`calls`: what else Kodi is to be told with them."""
        if self.gone:
            return  # and that process deletes its files
        calls = [*calls, *((self._controls[name].setPosition, round(x * self._k), round(y * self._k)) for name, (x, y) in moves.items())]
        calls += [(self._controls[name].setImage, os.path.join(self._dir, file), False) for name, file in files.items()]
        for at in range(0, len(calls), TOGETHER):
            at_once(calls[at : at + TOGETHER])
        for name, file in files.items():
            if name.startswith("sheet"):
                continue  # that process uses them again
            left = self._left[name]
            left.append(file)
            while len(left) > 2:  # Kodi may still be loading the last one
                path = os.path.join(self._dir, left.popleft())
                if path.endswith(".dds"):  # used again
                    keptfiles.leave(path)
                    continue
                try:
                    os.unlink(path)
                except OSError:
                    pass

    def _whole(self):
        return round(1920 * self._k), round(1080 * self._k)

    def _places(self, above, below, left, right):
        """Where the four COVERS go, each as large as the video, to be over these parts of it."""
        wide, high = self._whole()
        above, below, left, right = (math.ceil(part * size - 0.01) for part, size in zip((above, below, left, right), (high, high, wide, wide)))
        return (0, above - high), (0, high - below), (left - wide, 0), (wide - right, 0)

    def _cover(self, parts):
        """The same in a box: each no larger than what it is over, or it would be over the windows beside."""
        (x, y, wide, high), (above, below, left, right) = self._box, parts
        for name, box in zip(COVERS, ((x, y, wide, above * high), (x, y + (1 - below) * high, wide, below * high), (x, y, left * wide, high),
                                      (x + (1 - right) * wide, y, right * wide, high))):
            self._over(name, box)

    def _over(self, name, box):
        """One of those, over that much of the display from now on: away if that is nothing."""
        control, seen = self._controls[name], min(box[2:]) * self._k >= 1
        if seen:
            left, top, wide, high = self._around(box)
            control.setPosition(left, top), control.setWidth(wide), control.setHeight(high)
        control.setVisible(seen)

    def _around(self, box):
        """The pixels all of it is in."""
        left, top, wide, high = (each * self._k for each in box)
        return math.floor(left), math.floor(top), math.ceil(wide) + 1, math.ceil(high) + 1

    @property
    def hole(self):
        """Where the chip draws the picture, in the window's points, if that is in a box: nothing may be over it."""
        return self._around(self._box) if self._in_box else None

    def drawn(self, there):
        """Whether the chip draws the picture now, where that is in a box."""
        if self._in_box and there != self._drawn:
            self._drawn = there
            self._controls[SHADE].setVisible(not there)

    def _place(self, left, top, wide, high):
        """The picture where the video is on the display, or as much smaller in its window: those parts of its box."""
        x, y, across, down = self._box
        x, y, across, down = (round(value * self._k) for value in (x + left * across, y + top * down, wide * across, high * down))
        picture = self._controls["picture"]
        picture.setPosition(x, y), picture.setWidth(across), picture.setHeight(down)

    def _moves(self, across, down):
        """The mark of the lightest point: its square there, its words beside, inside the picture. What Kodi is to be asked for that."""
        square, words, left = scopes.Spot.place(self._box, (across, down), self._spot, self._left_of)
        name, other = ("spot_left", "spot") if left else ("spot", "spot_left")
        found = {"mark": square, name: words}
        found = {each: (round(x * self._k), round(y * self._k)) for each, (x, y) in found.items()}
        calls = [(self._controls[each].setPosition, *at) for each, at in found.items() if self._at.get(each) != at]
        self._at.update(found)
        if left != self._left_of:
            self._left_of = left
            calls += [(self._controls[name].setVisible, True), (self._controls[other].setVisible, False)]
        return calls

    def close(self):
        self.gone = True
        self._send({"leave": True})
        try:
            self._proc.stdin.close()  # its sign to leave
        except OSError:
            pass
        # The windows go first, with the picture: that process may take a moment.
        self._pictures.put(None), self._others.put(None)
        try:
            if ending.over(self._threads[1:]) and ending.over([thread for each in self._at_once for thread in each.threads]):
                self.window.removeControls([self._controls[name] for name in self._names])
            else:
                self._log("Kodi stands still: what was shown is left there")
        except RuntimeError:
            pass  # the skin was reloaded and took them with it
        ending.dismiss(self._proc)
        self._threads[0].join(1)
        self._proc.stdout.close()
        shutil.rmtree(self._dir, ignore_errors=True)
        seconds = time.monotonic() - self._opened
        self._log("picture analysis closed: %d pictures in %.1f s, %d left out, %.0f ms each" % (
            self.sets, seconds, self.late, 1000 * self.took / max(1, self.sets)))