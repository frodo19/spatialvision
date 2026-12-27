"""The live preview of the windows "Apparence de la heatmap" and "Apparence de la vue binaurale"
(colourwindow.py): a scene made up for them, its heat map made as the film's is (heat.maker), or its binaural view
(domestage.py), RATE pictures a second, round and round. In a process of its own, as painter.py's, so that the
window answers the remote at once.

    python3 showcase.py <its options, as JSON> <where to put the pictures>

It is told other options on its input, a line of JSON each, as at first: Show's or DomeShow's, with "moving". Still
(the window opens so), it makes a picture of the same moment after each; moving (the button "Animation"), RATE a
second. It answers a line of JSON for each picture: {"look": which of the window's pictures it is, "file"}. The
scene is made up here, the same in any room: no part of a film, nothing of the listener's.

Show, DomeShow and events() need no Kodi, for the tests on a PC.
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
KEEP_LARGE = 6  # of the binaural view's: larger files
POINTS = 1.2e6  # of the display those have at most while it moves, as the film's (stageoverlay.py); still, all there are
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

# The settings' large page has fewer of them, each easy to tell from the others: seen still, `when` pageshow.py says.
FEW = (
    # A voice at the front, that stays there.
    lambda p: ((-0.38, 0.82, 0.2), _wave(p, 4, -18.0, -5.0, 0.4) + 2.5 * math.sin(TAU * 21 * p)),
    # Something that goes by up high, from the left.
    lambda p: ((-0.5 + 0.3 * math.sin(TAU * p), 0.35 * math.cos(TAU * p), 0.8), _wave(p, 1, -16.0, -7.0)),
    # And something quiet behind, along the wall.
    lambda p: ((-0.5 + 0.25 * math.sin(TAU * 2 * p), -0.72, 0.3), _wave(p, 2, -24.0, -10.0, 0.4)),
)
# And one that grows and gets smaller again (swell.py): shared out among points that move apart, each as loud as the others.
GROWING = tuple((x, y, z) for x, y, z in ((0.0, 0.0, 0.0), (-0.52, 0.1, 0.05), (0.42, -0.2, 0.0), (0.0, -0.55, -0.1), (0.05, 0.5, 0.08), (0.0, 0.0, -0.45)))


def _growing(p):
    """[(where one of its points is, its dB)]."""
    size, level = _wave(p, 2, 0.12, 1.0, 0.45), _wave(p, 6, -26.0, -12.0, 0.4) + 1.5 * math.sin(TAU * 13 * p)
    return [((0.5 + 0.9 * size * x, -0.3 + size * y, 0.38 + 0.8 * size * z), level) for x, y, z in GROWING]


# A sound without: the channels of a 7.1 mix, where a decoder puts them (scene.CIRCLE).
CHANNELS = (("L", (-0.5, 0.433, 0.0)), ("C", (0.0, 0.5, 0.0)), ("R", (0.5, 0.433, 0.0)), ("Ls", (-1.0, 0.0, 0.0)),
            ("Rs", (1.0, 0.0, 0.0)), ("Lb", (-0.707, -0.354, 0.0)), ("Rb", (0.707, -0.354, 0.0)), ("LFE", (0.0, 0.5, 0.0)))
# And the four up high of a 7.1.4 one, for the binaural view: 45 degrees round and 45 up, as headphones have them.
HIGHS = (("Tfl", (-0.5, 0.25, 0.707)), ("Tfr", (0.5, 0.25, 0.707)), ("Tbl", (-0.5, -0.25, 0.707)), ("Tbr", (0.5, -0.25, 0.707)))


def _bass(p):
    return _wave(p, 4, -34.0, -16.0)


def _channels(p):
    """dB of each channel: music at the front, a voice at the centre, quiet air behind, and a sound that
    goes round the room once a round, the loudest where it passes."""
    turn = TAU * p
    made = []
    for name, (x, y, _) in CHANNELS:
        if name == "LFE":
            made.append(_bass(p))
            continue
        bed = {"L": _wave(p, 1, -26.0, -18.0), "R": _wave(p, 1, -26.0, -18.0, 0.5),
               "C": _wave(p, 4, -24.0, -11.0) + 2.0 * math.sin(TAU * 19 * p)}.get(name, -44.0 if y < 0 else -38.0)
        near = 0.5 + 0.5 * math.cos(math.atan2(x, y / s.CIRCLE) - turn)  # 1 where the sound goes by
        made.append(_sum(bed, -8.0 - 34.0 * (1.0 - near ** 2)))
    return made


def _highs(p):
    """dB of each of HIGHS: something that goes round up there the other way, twice a round, over a quiet air."""
    turn, made = -TAU * 2 * p, []
    for k, (_, (x, y, _)) in enumerate(HIGHS):
        near = 0.5 + 0.5 * math.cos(math.atan2(x, y / s.CIRCLE) - turn)
        made.append(_sum(_wave(p, 1, -38.0, -26.0, 0.25 * k), -10.0 - 30.0 * (1.0 - near ** 2)))
    return made


def events(sound, number):
    """The events of round `number`, as a decoder tells them: (time, kind, index, values), in order. `sound`: "flat",
    "tall": with the channels up high too, "objects", "whole": the objects and the bass's channel, as headphones have such a film, or
    "few": that, with fewer objects and a sound that grows."""
    first, made = number * LOOP, []
    objects, more = (FEW, GROWING) if sound == "few" else (OBJECTS, ())
    told = CHANNELS if sound == "flat" else CHANNELS + HIGHS if sound == "tall" else [(None, None)] * (len(objects) + len(more))
    for index, (name, place) in enumerate(told):
        made.append((first, "meta", index, [1, name, 0, ""] if name else [0, "", 0, ""]))
        if place:
            made.append((first, "xyz", index, list(place)))
    if sound in ("whole", "few"):
        made.append((first, "meta", len(told), [1, "LFE", 0, ""]))
    for step in range(round(LOOP / TICK)):
        when = first + step * TICK
        part = step * TICK / LOOP
        if sound in ("flat", "tall"):
            levels = _channels(part) + (_highs(part) if sound == "tall" else [])
            made += [(when, "level", index, [level]) for index, level in enumerate(levels)]
            continue
        for index, (place, level) in enumerate([where(part) for where in objects] + (_growing(part) if more else [])):
            made += [(when, "xyz", index, list(place)), (when, "level", index, [level])]
        if sound in ("whole", "few"):
            made.append((when, "level", len(told), [_bass(part)]))
    return made


class _Told:
    """The scene, told round after round."""

    _scene = _sound = None
    more = {}  # what is said of the last picture besides its file
    still = STILL
    _next = 0  # the round to tell next

    def _begin(self, sound, when):
        """That sound, from a little before scene time `when` on."""
        self._sound = sound
        self._scene = s.Scene({} if sound == "whole" else dict.fromkeys(s.SPOTS[:7]))
        self._next = max(0, int((when - WARM - TICK) // LOOP))

    def _hear(self, when):
        while self._next * LOOP < when + AHEAD:
            self._scene.feed(collections.deque(events(self._sound, self._next)))
            self._next += 1

    def ready(self):
        """Nothing is asked of it for now: a part of what may be next is made ready. Whether that was all."""
        return True


class Show(_Told):
    """The scene, and its heat map in the style and colours chosen: {"media", "room", "shape", "frame", "tall", "view", "look",
    "colours"}; picture(time) for each."""

    ends, kept = ".png", KEEP

    def __init__(self, options):
        self._media, self._room = options["media"], options.get("room")
        s.use_room(options.get("shape"), options.get("frame") or "tight", bool(options.get("tall")), options.get("view"))  # as the window draws it
        self.look = self._colours = self._map = None
        self._fresh = True  # the map is new: WARM seconds before its first picture
        self.set(options, STILL)

    def set(self, options, when=0.0):
        """Other options, from scene time `when` on."""
        look, colours = options["look"], options["colours"]
        self._last = None  # the last picture: the same is not made twice
        if look != self.look:
            if SOUNDS[look] != self._sound:
                self._begin(SOUNDS[look], when)
            self._map, layout = heat.maker(look, self._media, colours, self._room)
            self._scene.set_layout(layout)
            self.look, self._fresh = look, True
        elif colours != self._colours:
            self._map.recolour(colours)
        self._colours = colours

    def picture(self, when):
        """The PNG at scene time `when`, None if there is none yet."""
        self._hear(when)
        if self._fresh:
            self._fresh = False
            for step in range(round(WARM / 0.1), 0, -1):  # a tenth of a second at a time, as fast as can be
                self._scene.advance(when - step * 0.1)
                self._map.at(self._scene, when - step * 0.1)
        self._scene.advance(when)
        return self._map.at(self._scene, when)

    @property
    def where(self):
        """Which of the window's pictures it is."""
        return self.look

    def make(self, when, path, moving):
        """That picture in a file: whether it is another than the last."""
        made = self.picture(when)
        if made is None or made == self._last:
            return False
        self._last = made
        with open(path, "wb") as file:
            file.write(made)
        return True


class DomeShow(_Told):
    """The scene in the binaural view, drawn as the film's is, by the graphics chip: {"media", "dome": one of dome.VIEWS, "look":
    one of dome.LOOKS, "listener": how opaque, 0 to 1, "headphones": whether they have them, "layers": the colours (colours.layers()),
    "sound": "tall" or "whole", "object_lines", "balls", "scale": the window's pixels for each of the panel's, "points": the
    display's for each of the window's}."""

    ends, kept = ".dds", KEEP_LARGE

    def __init__(self, options):
        self._sheets = {}
        s.set_ball_colours(options["balls"])
        self.set(options, STILL)

    def set(self, options, when=0.0):
        """Other options, from scene time `when` on."""
        self._options, self.where = options, options["dome"]
        if options["sound"] != self._sound:
            self._begin(options["sound"], when)
            self._scene.whole = self._scene.mixed = options["sound"] == "whole"

    def _sheet(self, view, moving):
        """(what is seen from there, what draws it, its points for each of the window's), made the first time."""
        if (view, moving) not in self._sheets:
            import gpu
            import stage
            gpu.FIRST = True  # Kodi draws the window and all there is behind it meanwhile: too few pictures if not
            seen = stage.of(dict(self._options, dome=view, listener=1.0))
            pictures = {name: stage.read_png(os.path.join(self._options["media"], name)) for name in seen.files(both=True)}
            _, _, wide, high = seen.box
            points = min(self._options["points"], (POINTS / (wide * high)) ** 0.5) if moving else self._options["points"]
            self._sheets[view, moving] = seen, seen.sheet(points, pictures), points
        return self._sheets[view, moving]

    def ready(self):
        import dome
        for one in (self.where, True), *((view, False) for view in dome.VIEWS):
            if one not in self._sheets:
                self._sheet(*one)
                return False
        return True

    def make(self, when, path, moving):
        """Its picture at scene time `when`, in a file."""
        self._hear(when)
        self._scene.advance(when)
        seen, sheet, points = self._sheet(self.where, moving)
        sheet.again(self._options["look"], self._options["listener"], self._options["layers"], self._options["headphones"])
        sheet.draw(seen.quads(self._scene, [when])[0], points)
        sheet.write(path)
        return True


# ---- The process ------------------------------------------------------------------------------------

def _say(**what):
    os.write(1, json.dumps(what, separators=(",", ":")).encode() + b"\n")


def main(options, directory):
    import select

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        os.makedirs(directory, exist_ok=True)
        options = json.loads(options)
        if "page" in options:  # the settings' large page
            from pageshow import PageShow as kind
        else:
            kind = DomeShow if "dome" in options else Show
        show, left = kind(options), b""
        moving, base, since = bool(options.get("moving")), show.still, time.monotonic()
        clock = lambda: base + (time.monotonic() - since if moving else 0.0)  # noqa: E731 - the scene's time
        due, wanted, ready = since, True, False  # wanted: a still picture, after a change
        number, kept = 0, collections.deque()
        while True:
            wait = max(0.0, due - time.monotonic()) if moving else 0.0 if wanted or not ready else None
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
                        wanted = True
                continue
            if not (moving or wanted):
                ready = show.ready()
                continue
            if moving:
                due = max(due + 1.0 / RATE, time.monotonic() + 0.2 / RATE)  # late, it does not try to catch up
            wanted = False
            name = os.path.join(directory, "%d%s" % (number + 1, show.ends))
            if not show.make(clock(), name + ".part", moving):
                continue
            number += 1
            os.replace(name + ".part", name)  # never seen half written
            _say(look=show.where, file=name, **show.more)
            kept.append(name)
            while len(kept) > show.kept:
                os.unlink(kept.popleft())
    except BrokenPipeError:
        pass  # the window is gone
    except Exception as err:  # noqa: BLE001 - told in Kodi's log
        _say(log="live preview: %s: %s" % (type(err).__name__, err))
    finally:
        shutil.rmtree(directory, ignore_errors=True)


# ---- The window's side ------------------------------------------------------------------------------

class LivePreview:
    """The process, seen from the window: show() what is chosen, its pictures are given to put(which, file, ...)
    as they come, in a thread of their own; close() at the end."""

    def __init__(self, options, put, log, ended=None):
        self._options = options  # Show's or DomeShow's: those that stay
        self._put, self._log = put, log
        self._ended = ended  # called if there are no more pictures though none asked for that
        self.there = True  # there may be pictures
        self._proc = self._thread = None
        self._told = None
        self._dir = None
        self._failed = False  # it could not start: the room is shown without

    def show(self, **chosen):
        """`chosen`: the others, and "moving"."""
        options = dict(self._options, **chosen)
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
            self.there = False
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
                if self.there and self._ended:
                    self.there = False
                    self._ended()
                return
            *lines, left = (left + data).split(b"\n")
            newest = {}
            for line in lines:
                told = json.loads(line)
                if "log" in told:
                    self._log(told["log"])
                else:
                    newest[told.pop("look")] = told
            for look, told in newest.items():
                self._put(look, *told.values())

    def close(self):
        import subprocess

        self.there = False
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
