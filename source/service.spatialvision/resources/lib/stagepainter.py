"""Make the pictures of the scene ahead of the film, in a process of its own, and talk to one from Kodi.

One for each picture of the film, whatever there is in it: the film's sounds are known a little ahead, so each is made for
the very moment it will be seen, and is there before. In Kodi there is nothing left to do but to show it (stageoverlay.py).

  python3 stagepainter.py <where to put the pictures>

It is told on its input, as pickles: its options, what the room looks like, the film's sounds, its time. It answers with lines of JSON:
the pictures made, and which moment of the film the display shows, as the box's video chip tells it.

It makes those of the levels and of the plan of the objects too, in one's own views that have them (boards.py).
"""

import collections
import json
import math
import os
import pickle
import select
import shutil
import statistics
import struct
import subprocess
import sys
import tempfile
import threading
import time

import keptfiles

AHEAD = 0.34  # seconds of film the pictures are made ahead of the display
LEAST = 0.10  # seconds ahead one is made at least, be all of its moment known or not
SURE = 0.16  # seconds that have to be known after a moment to tell where all is, see path.HALF
TOGETHER = 3  # made at once: that costs less than one by one
SHORTEST = 1 / 31.0  # seconds between two, at least: more are not seen to be more
USUAL = 1 / 24.0  # and as long as the video's own pace is not known
SLOW = 0.040  # and where there is no room, only what goes with it: boards.LEVELS_EACH
PACES = (24000 / 1001, 24.0, 25.0, 30000 / 1001, 30.0, 48.0, 50.0, 60000 / 1001, 60.0)  # pictures a second, as videos have
FAR = 0.6  # seconds the display's time may be off Kodi's: further, it is of another count
NEWS = 0.25  # seconds between two times told, at least as often
PIPE = 1 << 20  # bytes that may wait for the process
# Pictures that wait at most: while Kodi stands still the film may go on, and each takes a megabyte of the box's memory, or five.
# Beyond, one of the middle goes: the first ones may just be given, and the last are the next to be shown.
MOST, MIDDLE = 36, 12
COUNT, SHOWN = "/sys/module/amvideo/parameters/toggle_count", "/sys/class/tsync/pts_video"


_files, _waiting = {}, None  # the pictures such processes have read since Kodi started; the one that waits, prepare(): (it, its folder)


def _start(directory):
    env = {name: value for name, value in os.environ.items() if not name.startswith("PYTHON")}
    process = subprocess.Popen([shutil.which("python3") or "/usr/bin/python3", os.path.abspath(__file__), directory],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0, env=env)
    os.set_blocking(process.stdin.fileno(), False)
    try:
        import fcntl
        fcntl.fcntl(process.stdin, 1031, PIPE)  # F_SETPIPE_SZ
    except (ImportError, OSError):
        pass
    return process


def _packed(news):
    data = pickle.dumps(news, 4)
    return struct.pack("<I", len(data)) + data


def prepare():
    """Have one wait for the next Painter, all it is likely to need read: that one draws in half the time."""
    global _waiting
    if _waiting and _waiting[0].poll() is None:
        return
    drop()
    directory = tempfile.mkdtemp(prefix="spatialvision-")
    _waiting = _start(directory), directory
    try:
        os.write(_waiting[0].stdin.fileno(), _packed({"warm": list(_files)}))
    except OSError:
        drop()


def drop():
    """None is to wait any more."""
    global _waiting
    if _waiting:
        (process, directory), _waiting = _waiting, None

        def end():
            try:
                process.stdin.close()
            except OSError:
                pass
            process.wait()  # it may be reading still
            process.stdout.close()
            shutil.rmtree(directory, ignore_errors=True)

        threading.Thread(target=end, name="spatialvision spare stage", daemon=True).start()


class Painter:
    """The process, as seen from Kodi: what it made is in `pictures`, [(film time, file)], to be read under `there`."""

    def __init__(self, how, options, log, beside=None):
        """`how`: stage.Stage's, None for no room; `options`: {"media", "room": scene.use_room()'s, "balls", "loudness", "points": the
        picture's for each of the skin's, "lines": the display's}; `beside`: boards.Boards's, and "parts": the names of its pictures that change."""
        self._log, self.gone, self.failed = log, False, ""
        self.there = threading.Condition()
        self.pictures = collections.deque()
        self.beside = {name: collections.deque() for name in (beside or {}).get("parts", ())}  # the same of each of those
        self.stills = {}  # {name: its picture} of what does not move
        self.others = [0, 0.0]  # how many of those were made, and the seconds that took
        self.line = None  # (film time, when it was shown on the monotonic clock, seconds between two pictures)
        self.held = None  # the film time it stands still at, while it does
        self.made, self.cost = 0, 0.0
        self._late = {}  # {its place: [whether Kodi was given one since, those of before a seek]}
        self._era, self._fresh, self._events, self._last, self._at = 0, True, [], None, 0.0
        global _waiting
        if _waiting and _waiting[0].poll() is None:
            (self._proc, self._dir), _waiting = _waiting, None
        else:
            self._dir = tempfile.mkdtemp(prefix="spatialvision-")
            self._proc = _start(self._dir)
        self._send({"options": options, "how": how, "beside": beside})
        self._thread = threading.Thread(target=self._listen, name="spatialvision stage", daemon=True)
        self._thread.start()

    def restart(self, sought):
        """All it was told has changed; after a seek, the pictures made so far are of no use either."""
        self._fresh = True
        if sought:
            self._era += 1
            with self.there:
                for kind, row in ((None, self.pictures), *self.beside.items()):
                    # Kodi may be loading one of them, or be about to be given it: without the file nothing would be seen there.
                    late = self._late.setdefault(kind, [False, []])
                    if late[0]:  # it was given one since: none of those of before is wanted any more
                        for file in late[1]:
                            self._leave(file)
                        late[1] = []
                    late[0] = False
                    late[1] += [file for _, file in row]
                    row.clear()
                self.line = self.held = None

    def rest(self):
        """Nothing is wanted until it is told something."""
        self.restart(True)
        self._events = []
        self._send({"rest": True})

    def hear(self, events):
        self._events.extend(events)

    def tell(self, scene, now, at, held, look):
        """What is new; `now` is the film's time at `at`, on the monotonic clock; `look`: what may change of the room."""
        what = held, look, self._era, now if held else None  # held, it may go on by one picture, or back
        if not self._fresh and not self._events and what == self._last and (held or at - self._at < NEWS):
            return
        news = {"era": self._era, "seen": now, "at": at, "held": held, "look": look}
        if self._fresh:
            news["scene"] = scene  # all it has heard is in there
        elif self._events:
            news["events"] = self._events
        self._fresh, self._events, self._last, self._at = False, [], what, at
        self._send(news)

    def _send(self, news):
        data = _packed(news)
        try:
            if os.write(self._proc.stdin.fileno(), data) != len(data):
                raise BlockingIOError
        except OSError as err:
            if not self.gone:
                self._log("the scene's process stopped: %s" % err)
            self.gone = True

    def _listen(self):
        for line in self._proc.stdout:
            told = json.loads(line)
            if "log" in told:
                self._log(told["log"])
                continue
            if "none" in told:
                self.failed = told["none"]
                break
            if "files" in told:
                _files.update(dict.fromkeys(told["files"]))
                continue
            with self.there:
                if "still" in told:
                    self.stills[told["still"]] = os.path.join(self._dir, told["file"])
                    continue
                if told["era"] != self._era:
                    self._leave(told.get("file"))
                    continue
                if "line" in told:
                    self.line, self.held = told["line"], told["held"]
                if "file" in told:
                    if "board" in told:
                        self.others[0], self.others[1] = self.others[0] + 1, self.others[1] + told["took"]
                    else:
                        self.made, self.cost = self.made + 1, self.cost + told["took"]
                    row = self.beside[told["board"]] if "board" in told else self.pictures
                    row.append((told["when"], os.path.join(self._dir, told["file"])))
                    if len(row) > MOST:
                        self._leave(row[MIDDLE][1])
                        del row[MIDDLE]
                self.there.notify_all()
        with self.there:
            self.gone = True
            self.there.notify_all()

    def _leave(self, file):
        if file:
            keptfiles.leave(os.path.join(self._dir, file))

    def _drop(self, row, count):
        """Under `there`: the first so many are of no use any more."""
        for _ in range(count):
            self._leave(row.popleft()[1])

    def shown(self, file, kind=None):
        """Kodi has that one: those before it can go. It may still be loading it itself."""
        with self.there:
            row = self.pictures if kind is None else self.beside[kind]
            names = [each for _, each in row]
            if file in names:
                self._drop(row, max(0, names.index(file) - 1))
                late = self._late.get(kind)
                if late and late[0]:
                    del self._late[kind]
                    for each in late[1]:
                        self._leave(each)
                elif late:
                    late[0] = True

    def close(self):
        with self.there:
            self.gone = True
            self.there.notify_all()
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


class Display:
    """Which moment of the film is on the display, as the box's video chip tells it: it counts the pictures it shows, and
    knows the time of each. Kodi tells that time a sixth of a second late, about."""

    KEPT, CALM = 9, 12  # looks it goes by; pictures between two looks once that is known well
    CLOSE = 0.004  # seconds before a picture is due that it is waited for
    SOON = 0.25  # seconds by which it is known, if ever

    def __init__(self, count=COUNT, shown=SHOWN):
        self._files = []
        try:
            self._files = [os.open(path, os.O_RDONLY) for path in (count, shown)]
        except OSError:
            pass
        self.forget()

    def forget(self):
        self._offsets = collections.deque(maxlen=self.KEPT)  # film time less the monotonic clock's, at each look
        self._pairs = collections.deque(maxlen=40)  # (count, film time)
        self.every = None  # seconds between two pictures of the video
        self._known, self._since = False, time.monotonic()  # whether that time is known, and since when it is looked for
        self._due = 0.0
        self.still = False  # whether the film stands still, be Kodi's word for it still to come
        self._count, self._came = None, time.monotonic()  # the last picture seen, and when that was first
        self._odd = 0  # times in a row it was not where it was thought to be

    def watch(self):
        """A glance, now and then, whether it goes on as it is known to: a film that is held, or that leaves pictures out,
        is seen at once."""
        told, now = self.read(), time.monotonic()
        if told is None or not self._known:
            return
        every = self.every or USUAL
        if told[0] != self._count:
            self._count, self._came = told[0], now
        self.still = now - self._came > 3.2 * every
        late = self.at(now) - told[1] if self._offsets else 0.0
        self._odd = 0 if self.still or -0.006 < late < every + 0.010 else self._odd + 1
        if self._odd > 1:
            self._odd, self._due = 0, now

    def read(self):
        """(how many it has shown, the film time of the one it shows), or None."""
        told = []
        for file in self._files:
            try:
                os.lseek(file, 0, 0)
                told.append(int(os.read(file, 40), 0))
            except (OSError, ValueError):
                return None
        return (told[0], told[1] / 90000.0) if told else None

    def at(self, moment):
        """The film's time at that moment, None if it is not known."""
        return moment + statistics.median(self._offsets) if self._known and self._offsets else None

    def coming(self, now):
        """Whether it is about to be known."""
        return bool(self._files) and not self._known and now - self._since < self.SOON

    def wait(self, now):
        """Seconds until it is worth another look: none are lost waiting for nothing."""
        return max(0.0, self._due - self.CLOSE - now)

    def look(self):
        """See the next picture come: it takes some thousandths of a second once their pace is known."""
        first = self.read()
        if first is None:
            self._due = time.monotonic() + 1.0
            return
        before, end = time.monotonic(), time.monotonic() + (0.012 if self.every else 0.06)
        while True:
            time.sleep(0.0006)
            now = time.monotonic()
            told = self.read()
            if told is None or now > end:
                self._missed(now)
                return
            if told[0] != first[0]:
                break
            before = now
        if now - before < 0.004:  # else this process was held up, and that tells nothing
            offset = told[1] - (before + now) / 2
            if self._offsets and abs(offset - statistics.median(self._offsets)) > 0.012:
                self._offsets.clear()  # the film was held, or sought
                self._pairs.clear()
            self._offsets.append(offset)
            self._pairs.append(told)
            self._known = True
            (count, when), (last, then) = self._pairs[0], self._pairs[-1]
            if last > count and then > when:  # the times told are in thousandths of a second: so few do not tell it well
                every = (then - when) / (last - count)
                usual = 1.0 / min(PACES, key=lambda pace: abs(pace * every - 1.0))
                self.every = usual if abs(usual / every - 1.0) < 0.03 else every
        pace = self.every or USUAL
        self._due = now + pace * (1 if len(self._offsets) < self.KEPT else self.CALM)

    def _missed(self, now):
        """None came when one was due: its pace is another, or it stands still."""
        self.every = None
        self._due = now + 0.05


_read = {}


def _picture(path):
    """One of the add-on's pictures, read once."""
    if path not in _read:
        import stage
        _read[path] = stage.read_png(path)
    return _read[path]


def _warm(files):
    """Nothing is to be drawn yet: what takes long is done beforehand."""
    import dome, gpu, heatstage, sheet, stage  # noqa: E401, F401
    for path in files:
        try:
            _picture(path)
        except (OSError, ValueError):
            pass


class _Desk:
    """The process itself: what it was told, and what it has made."""

    def __init__(self, options, directory, say):
        import scene as s
        self._s, self._say, self._dir, self._options = s, say, directory, options
        s.use_room(*options["room"])
        s.set_ball_colours(options["balls"])
        s.set_speaker_colours(options["loudness"])
        self._display = Display(*options.get("display", ()))
        self._stage = self._sheet = self._scene = self._boards = None
        self._era, self._seen, self._at, self._held, self._look = None, 0.0, 0.0, False, {}
        self._last = None  # the film time of the last picture made
        self._still = None  # and of the one made for a film that stands still
        self._told = None  # what was last said of the film's time
        self._number, self._files = 0, keptfiles.Files(directory)
        self._busy = time.monotonic()  # when there was last a picture to make, or nothing to make one of

    def hear(self, news):
        if "how" in news:
            if news.get("beside"):
                self._begin_beside(news["beside"])
            if news["how"]:
                self._begin(news["how"])
            return
        if "rest" in news:
            self._scene = self._era = self._last = None
            self._files.clear()
            return
        if "scene" in news:
            self._scene = news["scene"]
            if self._boards:
                self._boards.hears(self._scene)
        elif "events" in news and self._scene:
            self._scene.feed(collections.deque(news["events"]))
        if news["era"] != self._era or news["held"] != self._held or news["look"] != self._look or "scene" in news:
            self._last = self._still = self._told = None
        if news["era"] != self._era:
            self._display.forget()
        self._era, self._seen, self._at, self._held, self._look = (news[name] for name in ("era", "seen", "at", "held", "look"))

    def _begin(self, how):
        import stage
        began, media = time.monotonic(), self._options["media"]
        self._stage = stage.of(how)
        files = {name: os.path.join(media, self._s.room_file(media, name)) for name in self._stage.files()}
        pictures = {name: _picture(path) for name, path in files.items()}
        _read.clear()  # the chip has them next
        self._points = self._options["points"]
        self._sheet = self._stage.sheet(self._points, pictures)
        self._sheet.files = self._files
        self._display.forget()
        self._say(files=list(files.values()))
        self._say(log="scene in one picture: %d x %d, %d parts, ready in %.2f s" % (
            self._sheet.wide, self._sheet.high, len(self._stage.items), time.monotonic() - began))

    def _begin_beside(self, beside):
        import boards
        began = time.monotonic()
        self._boards = boards.Boards(beside, self._options["media"], self._options["lines"], self._files)
        for name, file in self._boards.still(self._new):
            self._say(still=name, file=os.path.basename(file))
        self._say(log="beside the scene: %s, ready in %.2f s" % (" and ".join(kind for kind, _ in beside["boards"]), time.monotonic() - began))

    def _new(self, name=""):
        """Where the next picture goes."""
        self._number += 1
        return os.path.join(self._dir, "%s%d.dds" % (name, self._number - 1))

    # ---- the film's time
    def _film(self, now):
        """The film's time on the display at that moment, and whether the video chip told it."""
        kodi = self._seen + (0.0 if self._held else now - self._at)
        if self._held or self._display.still:
            told = self._display.read()
            film = told and told[1]
        else:
            film = self._display.at(now)
        late = self._look.get("offset", 0.0)
        if film is None or abs(film + late - kodi) > FAR:
            return kodi, False
        return film + late, True

    # ---- the pictures
    def work(self):
        """Make those that are wanted next, if any; seconds until there is something to do."""
        scene, now = self._scene, time.monotonic()
        if scene is None or not (self._sheet or self._boards):
            self._busy = now
            return 0.02
        if not self._held and self._display.coming(now):
            return 0.005  # made for Kodi's time, the first ones would be late
        if not self._held:
            self._display.watch()
        film, sure = self._film(now)
        if not scene.complete():
            scene.advance(film)  # else it knows of nothing yet, after a seek
        if not scene.complete():
            self._idle(now)
            return 0.02
        every = self._display.every or USUAL
        step = every * (max(1, round(SHORTEST / every + 0.4)) if self._sheet else math.ceil(SLOW / every - 0.05))
        if self._held or self._display.still:
            if self._still is None or abs(film - self._still) > 0.01:  # it may have gone on by one more
                self._still = film
                self._tell(film, now, step, film)
                self._make([film], True)
            return 0.05 if self._held else 0.004
        if self._still is not None:  # it goes on
            self._still = self._last = None
        self._tell(film, now, step, None, sure)
        # From the one that is seen after the next to come, on the video's own beat.
        first = film + 2 * every if self._last is None else max(self._last + step, film + every)
        if sure:
            beat = self._beat(film, now)
            first = beat + round((first - beat) / every) * every
            if self._last is not None and first <= self._last + 0.4 * step:
                first += every
        until = max(film + LEAST, min(film + AHEAD, scene.known - SURE))
        whens = []
        while first <= until and len(whens) < TOGETHER:
            whens.append(first)
            first += step
        if len(whens) < TOGETHER and (not whens or whens[0] - film > 3.5 * step):
            self._idle(now)
            return min(0.016, max(0.004, (whens[0] if whens else first) + (TOGETHER - 1) * step - film - AHEAD))
        self._make(whens)
        return 0.0

    def _idle(self, now):
        """Say why no picture has been made for a while."""
        if now - self._busy < 3.0:
            return
        self._busy = now
        film, sure = self._film(now)
        self._say(log="no picture of the scene for 3 s: at %.2f%s, Kodi's %.2f, known to %.2f, last %s, all told %s" % (
            film, "" if sure else " as Kodi tells", self._seen, self._scene.known, self._last and round(self._last, 2), self._scene.complete()))

    def _beat(self, film, now):
        """The film time of one of the video's own pictures."""
        return self._display._pairs[-1][1] + self._look.get("offset", 0.0)

    def _tell(self, film, now, step, held, sure=False):
        """Say what the film's time is, if it is not where it was said to be."""
        if self._told:
            was, at, pace, still = self._told
            if still == held and abs(was + (0.0 if held is not None else now - at) - film) < 0.002 and abs(pace - step) < 0.0005:
                return
        self._told = film, now, step, held
        self._say(era=self._era, line=(film, now, step), held=held)

    def _make(self, whens, held=False):
        look = self._look
        began = self._busy = time.monotonic()
        if self._boards and self._sheet:
            self._sheet._glass.use()
        for when, quads in zip(whens, self._stage.quads(self._scene, whens, look.get("alone", False), look.get("high", True)) if self._sheet else ()):
            file = self._new()
            self._sheet.draw(quads, self._points)
            self._sheet.write(file)
            now = time.monotonic()
            self._say(era=self._era, when=when, file=os.path.basename(file), took=round(now - began, 4))
            began = now
        for when in whens if self._boards else ():
            for name, file in self._boards.make(when, self._new, held):
                now = time.monotonic()
                self._say(era=self._era, when=when, board=name, file=os.path.basename(file), took=round(now - began, 4))
                began = now
        self._last = whens[-1]

    def rest(self, seconds):
        """Seconds to wait, at most `seconds`; the video chip is looked at meanwhile when it is worth it."""
        if self._held or self._era is None:
            return seconds
        now = time.monotonic()
        wait = self._display.wait(now)
        if wait <= 0.0:
            self._display.look()
            return 0.0
        return min(seconds, wait)


def _say(**what):
    os.write(1, json.dumps(what, separators=(",", ":")).encode() + b"\n")


def main(directory):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import fastcores
    from filters import Missing
    fastcores.keep_to()
    left = b""
    try:
        desk, wait = None, 0.1
        while True:
            if select.select([0], [], [], desk.rest(wait) if desk else None)[0]:
                told = os.read(0, PIPE)
                if not told:
                    raise BrokenPipeError
                left += told
                while len(left) >= 4:
                    size = 4 + struct.unpack("<I", left[:4])[0]
                    if len(left) < size:
                        break
                    news, left = pickle.loads(left[4:size]), left[size:]
                    if "warm" in news:
                        _warm(news["warm"])
                        continue
                    if "options" in news:
                        desk = _Desk(news["options"], directory, _say)
                    desk.hear(news)
            if desk:
                wait = desk.work()
    except BrokenPipeError:  # Kodi is gone, or wants it gone: if it went down, nobody else takes away what was made
        shutil.rmtree(directory, ignore_errors=True)
    except Missing as err:
        _say(none=str(err))
    except Exception as err:  # noqa: BLE001 - told in Kodi's log
        _say(none="%s: %s" % (type(err).__name__, err))


if __name__ == "__main__":
    main(*sys.argv[1:])