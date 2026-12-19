"""The live preview of the window "Apparence de la heatmap" (colourwindow.py): a scene made up for it, its
heat map made as the film's is (heat.maker), RATE pictures a second, round and round. In a process of its
own, as painter.py's, so that the window answers the remote at once.

    python3 showcase.py <its options, as JSON> <where to put the pictures>

It is told other options on its input, a line of JSON each: {"look", "colours", "moving"}, as at first. Still
(the window opens so), it makes a picture of the same moment after each; moving (the button "Animation"), RATE a
second. It answers a line of JSON for each picture: {"look", "file"}. The scene is made up here, the same in
any room: no part of a film, nothing of the listener's.

Show and events() need no Kodi, for the tests on a PC.
"""

import collections
import json
import math
import os
import shutil
import sys
import time

import heat
import scene as s

LOOP = 12.0  # seconds of the scene, which then begins again: it ends as it began
TICK = 0.04  # seconds between two of its events, as a decoder tells them
AHEAD = 2.0  # seconds of it told before they come
RATE = 24.0  # pictures a second: as many as Kodi draws of such a window on a 4K screen (some 23)
STILL = 5.0  # seconds into the scene shown still as the window opens
WARM = 1.0  # seconds of it gone through before a picture of a new map: the dots' ways, the fog
KEEP = 24  # pictures kept on the disk: Kodi may still be loading one of the last ones
SOUNDS = {"fog": "objects", "dots": "objects", "sheet": "flat", "balls": "flat"}
TAU = 2.0 * math.pi


def _wave(part, turns, low, high, shift=0.0):
    """From low to high and back, `turns` times a round."""
    return low + (high - low) * (0.5 - 0.5 * math.cos(TAU * (turns * part + shift)))


def _sum(*levels):
    """dB of these sounds together."""
    return 10.0 * math.log10(sum(10.0 ** (level / 10.0) for level in levels))


# A sound with 3D objects: of each, where it is and how loud (dB), by the part of the round gone by. From
# the quietest to the loudest, so that every colour of a palette is seen.
OBJECTS = (
    # A voice at the screen, its words coming and going.
    lambda p: ((0.08, 0.9, 0.12), _wave(p, 4, -18.0, -5.0) + 2.5 * math.sin(TAU * 21 * p)),
    # Something that flies round the room up high, the loudest as it passes in front.
    lambda p: ((0.72 * math.sin(TAU * p), 0.72 * math.cos(TAU * p), 0.85), _wave(p, 1, -22.0, -1.0)),
    # Along the left wall, from the front to the back and back, twice.
    lambda p: ((-0.86, math.cos(TAU * 2 * p), 0.15), _wave(p, 2, -24.0, -7.0, 0.25)),
    # Up and down the right wall.
    lambda p: ((0.86, -0.25, 0.5 + 0.42 * math.sin(TAU * 3 * p)), _wave(p, 3, -30.0, -13.0)),
    # The room's air: quiet ones behind, and up at the ceiling.
    lambda p: ((-0.62, -0.84, 0.3), _wave(p, 2, -39.0, -28.0)),
    lambda p: ((0.62, -0.84, 0.3), _wave(p, 2, -39.0, -28.0, 0.5)),
    lambda p: ((0.0, -0.1, 0.95), _wave(p, 1, -40.0, -31.0, 0.3)),
)

# A sound without: the channels of a 7.1 mix, where a decoder puts them.
CHANNELS = (("L", (-1.0, 1.0, 0.0)), ("C", (0.0, 0.5, 0.0)), ("R", (1.0, 1.0, 0.0)), ("Ls", (-1.0, 0.0, 0.0)),
            ("Rs", (1.0, 0.0, 0.0)), ("Lb", (-1.0, -1.0, 0.0)), ("Rb", (1.0, -1.0, 0.0)), ("LFE", (0.5, 1.0, 0.0)))


def _channels(p):
    """dB of each channel: music at the front, a voice at the centre, quiet air behind, and a sound that
    goes round the room once a round, the loudest where it passes."""
    turn = TAU * p
    made = []
    for name, (x, y, _) in CHANNELS:
        if name == "LFE":
            made.append(_wave(p, 4, -34.0, -16.0))
            continue
        bed = {"L": _wave(p, 1, -26.0, -18.0), "R": _wave(p, 1, -26.0, -18.0, 0.5),
               "C": _wave(p, 4, -24.0, -11.0) + 2.0 * math.sin(TAU * 19 * p)}.get(name, -44.0 if y < 0 else -38.0)
        near = 0.5 + 0.5 * math.cos(math.atan2(x, y) - turn)  # 1 where the sound goes by
        made.append(_sum(bed, -8.0 - 34.0 * (1.0 - near ** 2)))
    return made


def events(sound, number):
    """The events of round `number`, as a decoder tells them: (time, kind, index, values), in order."""
    first, made = number * LOOP, []
    told = CHANNELS if sound == "flat" else [(None, None)] * len(OBJECTS)
    for index, (name, place) in enumerate(told):
        made.append((first, "meta", index, [1, name, 0, ""] if name else [0, "", 0, ""]))
        if place:
            made.append((first, "xyz", index, list(place)))
    for step in range(round(LOOP / TICK)):
        when = first + step * TICK
        part = step * TICK / LOOP
        if sound == "flat":
            made += [(when, "level", index, [level]) for index, level in enumerate(_channels(part))]
            continue
        for index, where in enumerate(OBJECTS):
            place, level = where(part)
            made += [(when, "xyz", index, list(place)), (when, "level", index, [level])]
    return made


class Show:
    """The scene, and its heat map in the style and colours chosen: picture(time) for each."""

    def __init__(self, options):
        self._media, self._room = options["media"], options.get("room")
        s.use_room(options.get("shape"), options.get("frame") or "tight", bool(options.get("tall")))  # as the window draws it
        self.look = self._colours = None
        self._scene = self._map = None
        self._next = 0  # the round to tell next
        self._fresh = True  # the map is new: WARM seconds before its first picture
        self.set(options, STILL)

    def set(self, options, when=0.0):
        """Other options, from scene time `when` on."""
        look, colours = options["look"], options["colours"]
        if look != self.look:
            if self.look is None or SOUNDS[look] != SOUNDS[self.look]:
                self._scene = s.Scene(dict.fromkeys(s.SPOTS[:7]))
                self._next = max(0, int((when - WARM - TICK) // LOOP))
            self._map, layout = heat.maker(look, self._media, colours, self._room)
            self._scene.set_layout(layout)
            self.look, self._fresh = look, True
        elif colours != self._colours:
            self._map.recolour(colours)
        self._colours = colours

    def picture(self, when):
        """The PNG at scene time `when`, None if there is none yet."""
        while self._next * LOOP < when + AHEAD:
            self._scene.feed(collections.deque(events(SOUNDS[self.look], self._next)))
            self._next += 1
        if self._fresh:
            self._fresh = False
            for step in range(round(WARM / 0.1), 0, -1):  # a tenth of a second at a time, as fast as can be
                self._scene.advance(when - step * 0.1)
                self._map.at(self._scene, when - step * 0.1)
        self._scene.advance(when)
        return self._map.at(self._scene, when)


# ---- The process ------------------------------------------------------------------------------------

def _say(**what):
    os.write(1, json.dumps(what, separators=(",", ":")).encode() + b"\n")


def main(options, directory):
    import select

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        os.makedirs(directory, exist_ok=True)
        options = json.loads(options)
        show, left = Show(options), b""
        moving, base, since = bool(options.get("moving")), STILL, time.monotonic()
        clock = lambda: base + (time.monotonic() - since if moving else 0.0)  # noqa: E731 - the scene's time
        due, wanted = since, True  # wanted: a still picture, after a change
        number, kept, last = 0, collections.deque(), None
        while True:
            wait = max(0.0, due - time.monotonic()) if moving else 0.0 if wanted else None
            if select.select([0], [], [], wait)[0]:
                told = os.read(0, 1 << 16)
                if not told:
                    return
                *lines, left = (left + told).split(b"\n")
                for line in lines:
                    if line.strip():
                        options = json.loads(line)
                        if bool(options.get("moving")) != moving:  # it goes on, or stops, from where it is
                            base, since, moving = clock(), time.monotonic(), not moving
                            due = since
                        show.set(options, clock())
                        wanted, last = True, None
                continue
            if moving:
                due = max(due + 1.0 / RATE, time.monotonic() + 0.2 / RATE)  # late, it does not try to catch up
            wanted = False
            made = show.picture(clock())
            if made is None or made == last:
                continue
            last, number = made, number + 1
            name = os.path.join(directory, "%d.png" % number)
            with open(name + ".part", "wb") as file:
                file.write(made)
            os.replace(name + ".part", name)  # never seen half written
            _say(look=show.look, file=name)
            kept.append(name)
            while len(kept) > KEEP:
                os.unlink(kept.popleft())
    except BrokenPipeError:
        pass  # the window is gone
    except Exception as err:  # noqa: BLE001 - told in Kodi's log
        _say(log="live preview: %s: %s" % (type(err).__name__, err))
    finally:
        shutil.rmtree(directory, ignore_errors=True)


# ---- The window's side ------------------------------------------------------------------------------

class LivePreview:
    """The process, seen from the window: show() what is chosen, its pictures are given to put(look, file)
    as they come, in a thread of their own; close() at the end."""

    def __init__(self, media, room, put, log):
        # room: the listener's speakers; shape and frame: the room drawn
        self._options = {"media": media, "room": room, "shape": s.ROOM, "frame": s.FRAME, "tall": s.TALL}
        self._put, self._log = put, log
        self._proc = self._thread = None
        self._told = None
        self._dir = None
        self._failed = False  # it could not start: the room is shown without

    def show(self, look, colours, moving=False):
        options = dict(self._options, look=look, colours=colours, moving=moving)
        if options == self._told or self._failed:
            return
        self._told = options
        try:
            if self._proc is None:
                self._start(options)
            else:
                self._proc.stdin.write((json.dumps(options) + "\n").encode())
                self._proc.stdin.flush()
        except OSError as err:
            self._failed = self._proc is None
            self._log("live preview: %s" % err)

    def _start(self, options):
        import subprocess
        import tempfile
        import threading

        self._dir = tempfile.mkdtemp(prefix="spatialvision-preview-")
        # Kodi's own Python settings are not for another Python.
        env = {name: value for name, value in os.environ.items() if not name.startswith("PYTHON")}
        try:
            self._proc = subprocess.Popen(
                ["nice", "-n", "5", shutil.which("python3") or "/usr/bin/python3", os.path.abspath(__file__),
                 json.dumps(options), self._dir],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0, env=env,
            )
        except OSError:
            shutil.rmtree(self._dir, ignore_errors=True)
            raise
        self._thread = threading.Thread(target=self._listen, args=(self._proc,), daemon=True)
        self._thread.start()

    def _listen(self, proc):
        """Give the window each picture as it comes; of a few that came at once, the last one only."""
        left = b""
        while True:
            data = os.read(proc.stdout.fileno(), 1 << 16)
            if not data:
                return
            *lines, left = (left + data).split(b"\n")
            newest = {}
            for line in lines:
                told = json.loads(line)
                if "log" in told:
                    self._log(told["log"])
                else:
                    newest[told["look"]] = told["file"]
            for look, name in newest.items():
                self._put(look, name)

    def close(self):
        import subprocess

        if self._proc is None:
            return
        try:
            self._proc.stdin.close()  # its sign to leave
        except OSError:
            pass
        try:
            self._proc.wait(1)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.wait()
        self._thread.join(1)
        self._proc.stdout.close()
        shutil.rmtree(self._dir, ignore_errors=True)
        self._proc = None


if __name__ == "__main__":
    main(*sys.argv[1:])
