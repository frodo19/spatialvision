"""Make the heat map's pictures ahead of the film, in a process of its own, and talk to one from Kodi.

One takes ten or twenty milliseconds. Made in Kodi when it was due, it came late, and only a dozen
a second could be had. The film is decoded a little ahead of its picture, so they can be made ahead,
too: in Kodi there is nothing left to do but to show the one whose time has come.

  python3 painter.py <which map> <its options, as JSON> <where to put the pictures>

It is told on its input, as pickles: the film's sounds, what time it is in the film, and which
pictures are not needed any more. It answers with one line of JSON for each picture.
"""

import collections
import fcntl
import json
import os
import pickle
import select
import shutil
import struct
import subprocess
import sys
import tempfile
import time

import heat
import scene as s

ROOM = (0, 0, s.PANEL_W, s.PANEL_H)

AHEAD = 5  # pictures made before the first of them is due
PAST = 0.5  # seconds for which they are kept: after a pause the film may be a little earlier
PIPE = 1 << 20  # bytes that may wait for it
EARLY = 0.85  # parts of the time between two pictures by which one may come early, or late
KNOWN = 0.16  # seconds that have to be known after a moment, to tell where all is, see path.HALF
PATIENCE = 0.7  # seconds without news after which a picture is made of what there is
LATE, TRIED = 4, 24  # so many of so many pictures were late: from then on there are fewer
FEWEST = 3  # times as long, at most, from one picture to the next
IDLE = 0.6  # parts of its time: below, there are more again


def layers(look, media):
    """Of each picture a map consists of: (where in the panel it belongs, whether over the seat)."""
    if look == "fog":
        return [(ROOM, False)]
    return [(heat.box(_table(look, media)), False)]


def _table(look, media):
    """The table of that map, of the room drawn (scene.use_room())."""
    return os.path.join(media, s.room_file(media, "heat_%s.bin" % look))


class Painter:
    """The process, as seen from Kodi."""

    def __init__(self, look, media, colours, log, room=None):
        """`room`: the listener's speakers as the settings keep them, [floor, subwoofers, "front-top,..."],
        to show the sound as they play it; None for the original mix, in today's room (the setting
        heat_original)."""
        self._log = log
        self.gone = False
        self.made = self.shown = self.late = 0
        self.cost, self.every = 0.0, 1
        self._dir = tempfile.mkdtemp(prefix="spatialvision-")
        self._pictures = collections.deque()  # (film time, number, names of its layers' files or None)
        self._era = 0  # pictures of another one are of no use any more
        self._fresh, self._events, self._held = True, [], False
        self._left = b""
        # Kodi's own Python settings are not for another Python.
        env = {name: value for name, value in os.environ.items() if not name.startswith("PYTHON")}
        # "room" is the listener's speakers; "shape" the room drawn (scene.ROOMS) and "frame" its frame
        # (scene.FRAMES), that the process draws too.
        options = {"look": look, "media": media, "colours": colours, "room": room, "shape": s.ROOM, "frame": s.FRAME,
                   "tall": s.TALL}
        self._proc = subprocess.Popen(
            ["nice", "-n", "5", shutil.which("python3") or "/usr/bin/python3", os.path.abspath(__file__),
             json.dumps(options), self._dir],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0, env=env,
        )
        for pipe in (self._proc.stdin, self._proc.stdout):
            os.set_blocking(pipe.fileno(), False)
        try:
            fcntl.fcntl(self._proc.stdin, 1031, PIPE)  # F_SETPIPE_SZ
        except OSError:
            pass  # as large as it is, it will do for all but the longest news

    def restart(self, sought):
        """All it was told has changed; after a seek, the pictures made so far are of no use either."""
        self._fresh = True
        if sought or self._held:
            self._era += 1
            self._pictures.clear()

    def hear(self, events):
        self._events.extend(events)

    def tell(self, scene, seen, held, step):
        """What is new; `seen` is the film time that shows next, `step` how far apart pictures are to be."""
        news = {"era": self._era, "seen": seen, "held": held and self.at(seen, step) is None, "step": step,
                "since": self._pictures[0][1] if self._pictures else 0}
        if self._fresh:
            news["scene"] = scene  # all it has heard is in there
        elif self._events:
            news["events"] = self._events
        data = pickle.dumps(news, 4)
        self._fresh, self._events, self._held = False, [], held
        data = struct.pack("<I", len(data)) + data
        try:
            if os.write(self._proc.stdin.fileno(), data) != len(data):
                raise BlockingIOError
        except OSError as err:
            self.gone = True
            self._log("the heat map's process stopped: %s" % err)

    def poll(self, seen):
        """Take the pictures made meanwhile."""
        while not self.gone:
            try:
                data = os.read(self._proc.stdout.fileno(), 1 << 16)
            except BlockingIOError:
                break
            if not data:
                self.gone = True
                self._log("the heat map's process ended")
                break
            *lines, self._left = (self._left + data).split(b"\n")
            for line in lines:
                told = json.loads(line)
                if "log" in told:
                    self._log(told["log"])
                    continue
                self.made += 1
                self.cost, self.every = told["cost"], told["every"]
                if told["era"] == self._era:
                    self._pictures.append((told["when"], told["number"], told["files"]))
        while len(self._pictures) > 1 and self._pictures[1][0] < seen - PAST:
            *_, files = self._pictures.popleft()
            when, number, newer = self._pictures[0]  # what it leaves as it was is still needed
            self._pictures[0] = when, number, [new or old for new, old in zip(newer, files)]

    def at(self, seen, step):
        """The place of the picture for that film time among those there, None if there is none."""
        best = None
        for number, (when, *_) in enumerate(self._pictures):
            if when <= seen + step / 2:
                best = number
        if best is None or seen - self._pictures[best][0] > step:
            return None
        return best

    def files(self, number):
        """Of each layer the file to show by then, and the film time of the picture."""
        found = [None] * len(self._pictures[number][2])
        for _, _, files in list(self._pictures)[: number + 1]:
            found = [new or old for new, old in zip(files, found)]
        return [name and os.path.join(self._dir, name) for name in found], self._pictures[number][0]

    def due(self, seen, step, shown):
        """The picture whose time has come, after the one of that film time.

        The very next one, as long as that is not off by a whole step: a frame that is told a little
        early or late would else show the same once more, or leave one out.
        """
        whens = [when for when, *_ in self._pictures]
        last = max((number for number, when in enumerate(whens) if when <= seen + step / 2), default=None)
        after = whens.index(shown) + 1 if shown in whens else len(whens)
        if after < len(whens) and abs(whens[after] - seen) < EARLY * step:
            return after
        return last

    def close(self):
        self._proc.stdin.close()  # its sign to leave
        try:
            self._proc.wait(1)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.wait()
        self._proc.stdout.close()
        shutil.rmtree(self._dir, ignore_errors=True)


class _Desk:
    """The process itself: what it was told, and what it has made."""

    def __init__(self, options, directory):
        self._dir = directory
        s.use_room(options.get("shape"), options.get("frame") or "tight", bool(options.get("tall")))
        self._map, self._room = heat.maker(options["look"], options["media"], options["colours"], options.get("room"))
        self._scene = None
        self._era, self._seen, self._held, self._step = None, 0.0, False, 1 / 24.0
        self._told = self._news = time.monotonic()  # when the film's time was told, and its sounds
        self._last = None  # the film time of the last picture
        self._number = 0
        self._shown = []  # the last picture of each layer
        self._files = []  # and its files: (number, name)
        self._cost, self._every, self._since, self._late = 0.0, 1, 0, 0

    def hear(self, news):
        self._told = time.monotonic()
        if "scene" in news:
            self._scene = news["scene"]
            # The listener's room, its bass shared out as heard; or today's, its speakers in its order.
            self._scene.set_layout(self._room)
        elif "events" in news:
            self._scene.feed(collections.deque(news["events"]))
        if "scene" in news or "events" in news:
            self._news = self._told
        if news["era"] != self._era:
            self._era, self._last = news["era"], None
        self._seen, self._step = news["seen"], news["step"]
        self._held = news["held"]
        self._scene.advance(self._seen)  # else it knows of nothing yet, after a seek
        for files in self._files:
            while len(files) > 1 and files[1][0] <= news["since"]:
                os.unlink(os.path.join(self._dir, files.popleft()[1]))

    def next(self):
        """The film time of the next picture to make, None if there is nothing to do."""
        if self._scene is None or not self._scene.complete():
            return None
        waited = time.monotonic() - self._news > PATIENCE
        if self._held:
            if self._last == self._seen or not waited and self._scene.known < self._seen + KNOWN:
                return None
            return self._seen
        step = self._step * self._every
        seen = self._seen + time.monotonic() - self._told
        when = -1.0 if self._last is None else self._last + step
        if not seen <= when <= seen + 2 * PAST:  # the first one, or it is late
            self._late += self._last is not None
            when = seen + min(self._cost, step)
        if when > seen + AHEAD * step:
            return None
        if self._scene.known < when + KNOWN and not waited and when > seen + 2 * step:
            return None  # a moment later more is known
        return when

    def make(self, when):
        began = time.monotonic()
        self._scene.advance(when)
        made = self._map.at(self._scene, when)
        if made is None:
            return None
        self._number += 1
        files = []
        made = made if isinstance(made, list) else [made]
        if not self._shown:
            self._shown, self._files = [None] * len(made), [collections.deque() for _ in made]
        for layer, picture in enumerate(made):
            if picture is None or picture == self._shown[layer] and self._last is not None:
                files.append(None)
                continue
            self._shown[layer] = picture
            files.append("%d_%d.png" % (self._number, layer))
            self._files[layer].append((self._number, files[-1]))
            with open(os.path.join(self._dir, files[-1]), "wb") as file:
                file.write(picture)
        if self._last is not None:  # the first one takes longer
            self._pace(time.monotonic() - began)
        self._last = when
        return {"era": self._era, "when": when, "number": self._number, "files": files,
                "cost": round(self._cost, 5), "every": self._every}

    def _pace(self, took):
        """Fewer pictures if they take too long to make."""
        self._cost += (took - self._cost) * (0.1 if self._cost else 1.0)
        self._since += 1
        if self._since < TRIED:
            return
        if self._late >= LATE:
            self._every = min(FEWEST, self._every + 1)
        elif self._every > 1 and self._cost < IDLE * self._step * (self._every - 1):
            self._every -= 1
        self._since = self._late = 0


def _hurry():
    """Keep to the fast cores, if some are slower: there, a picture takes more than twice as long."""
    try:
        speeds = {}
        for core in os.sched_getaffinity(0):
            with open("/sys/devices/system/cpu/cpu%d/cpufreq/cpuinfo_max_freq" % core) as file:
                speeds[core] = int(file.read())
        os.sched_setaffinity(0, {core for core, speed in speeds.items() if speed == max(speeds.values())})
    except (OSError, ValueError):
        pass  # it goes without


def _say(**what):
    os.write(1, json.dumps(what, separators=(",", ":")).encode() + b"\n")


def main(options, directory):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    _hurry()
    try:
        desk, left = _Desk(json.loads(options), directory), b""
        while True:
            when = desk.next()
            # With nothing to do, a look from time to time: what is due depends on the time.
            if select.select([0], [], [], 0 if when is not None else 0.02)[0]:
                told = os.read(0, PIPE)
                if not told:
                    return
                left += told
                while len(left) >= 4:
                    size = 4 + struct.unpack("<I", left[:4])[0]
                    if len(left) < size:
                        break
                    desk.hear(pickle.loads(left[4:size]))
                    left = left[size:]
                continue
            if when is not None:
                made = desk.make(when)
                if made:
                    _say(**made)
                else:
                    time.sleep(0.01)
    except BrokenPipeError:
        pass  # Kodi is gone
    except Exception as err:  # noqa: BLE001 - told in Kodi's log
        _say(log="heat map: %s: %s" % (type(err).__name__, err))
    finally:
        shutil.rmtree(directory, ignore_errors=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
