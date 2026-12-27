"""The picture of the video as this box decoded it, before anything is done to it for the display.

Amlogic's chips can copy the picture being shown to a program, smaller, as bytes: /dev/amvideocap0. Its
values are those of the video itself: in HDR, each is a brightness of its own (the PQ curve), and that is
what the picture's analysis measures (analysis.py).

The copy needs a picture that is not compressed. The decoders of most videos keep nothing else (H.264, MPEG-2...). Those of
HEVC and VP9 keep none by default: told to with double_write_mode, they keep a smaller one beside the one shown, which stays
whole: half as wide and as high with 5 (1920 x 1080 of a 4K video: as many points as its colours have), a quarter with 3. They
look at that setting when a video starts, never after, and the box forgets it when it restarts. Decoder writes it as the
service begins, and puts back what was there when Kodi stops.

The reading itself is done by the processes that need it, the web page's (web.py) and the one that draws
over the video (picturepainter.py), one at a time (Camera). Each picture of the video is read once, as it is
shown, whatever the video's pace (Follow): the chip counts them.
"""

import atexit
import collections
import contextlib
import functools
import json
import math
import os
import re
import struct
import tempfile
import threading
import time
import weakref

import ending
import straight

DEVICE = "/dev/amvideocap0"
# Those that have to be told, whose copy was tried. VP9's could not follow with 5: 9 pictures a second, whatever the video.
DECODERS = {"amvdec_h265": 5, "amvdec_vp9": 3}
TOLD = ("hevc", "hvc1", "hev1", "h265", "dvh", "vp9", "vp09")  # what they decode, as Kodi calls it
PARAMETER = "/sys/module/%s/parameters/double_write_mode"
ASKED = (3, 5)  # what this add-on has ever asked for
# The copies that are read: SHARP where the picture is shown as large as the video. Larger ones, Kodi has no time to show at the
# video's pace.
SMALL, SHARP = (960, 540), (1440, 810)
SHOWN = "/sys/class/video/axis", "/sys/class/video/device_resolution"  # where the video is on the display, and how large that is
WAIT = 500  # milliseconds a copy may take
LIKELY = {"pq": 230}  # the highest number to expect, some 4000 nits: for more, the copy is taken again, see Camera.take()
SHARED = 10  # seconds after somebody had to wait for the device, before one keeps it again
NEAR = 45  # how much lower a number beside such a one may be, for both to be the picture's
TOP, MANY = 3, 50  # how much lower than the highest those are that are looked at; one point in how many is too many for a mistake
MEMORY = "/sys/class/codec_mm/codec_mm_dump"  # what the chip keeps of its memory for videos, and for whom
LOST = 4  # copies whose memory is kept for nothing, at most, see Camera
# What the copy is made with: a video's colours are told as one brightness and two differences, and the chip
# makes red, green and blue of them by the numbers of standard video, whatever the video. See analysis.fix().
MATRIX = "601"
COUNT = "/sys/module/amvideo/parameters/toggle_count"  # how many pictures the chip has shown
PACE = 0.04  # seconds between two that are read, where they are not counted
STAYS = 0.12  # seconds without another one, at least, after which the one shown is there to stay


# Boxes without that chip (LibreELEC on a PC): Kodi's own picture, xbmc.RenderCapture, taken inside Kodi by Grabber (livecapture.py) and
# left in a folder for the processes that read it. What Kodi shows is the video's own numbers there too (PQ for HDR10, HDR10+ and HLG,
# the display's for the others), in red, green and blue exactly, so nothing is set right (MATRIX None). Dolby Vision is the exception:
# Kodi leaves its own colours (IPT) in what it shows, which cannot be measured (picturefacts.why_not).
LIVE = not os.path.exists(DEVICE) and not any(os.path.exists(PARAMETER % name) for name in DECODERS)
LIVE_DIR = os.path.join("/dev/shm" if os.path.isdir("/dev/shm") else tempfile.gettempdir(), "spatialvision-live")
if LIVE:
    MATRIX = None


def available():
    """Whether this box has what it takes: the device, and a decoder that can be told; or, without them, Kodi that takes pictures."""
    if LIVE:
        try:
            import xbmc
            return hasattr(xbmc, "RenderCapture")
        except ImportError:
            return os.path.isdir(LIVE_DIR)  # the processes of this add-on have no xbmc: the service has made the folder
    return os.path.exists(DEVICE) and any(os.path.exists(PARAMETER % name) for name in DECODERS)


def _read(path):
    with open(path) as file:
        return file.read().strip()


def _write(path, text):
    with open(path, "w") as file:
        file.write(text)


class Decoder:
    """The decoder's setting, as seen from Kodi: told to keep a copy, then put back as it was."""

    def __init__(self, folder, log):
        self._kept = os.path.join(folder, "decoder.json")  # {decoder: what was there before}
        self._log = log
        self.since = None  # since when videos have the copy, on the monotonic clock: those started after it
        self._told = None

    def _before(self):
        try:
            with open(self._kept, encoding="utf-8") as file:
                return {name: int(value) for name, value in json.load(file).items() if name in DECODERS}
        except (OSError, ValueError, AttributeError):
            return {}

    def want(self, on):
        """Tell the decoders to keep a copy, or put back what they had. Said once, and whenever it changes."""
        if on == self._told or LIVE:
            return
        self._told = on
        try:
            (self._ask if on else self._give_back)()
        except (OSError, ValueError) as err:
            self.since = None
            self._log("picture analysis: the decoder's setting cannot be changed: %s" % err)

    def _ask(self):
        before, changed = self._before(), []
        for name in DECODERS:
            path = PARAMETER % name
            if not os.path.exists(path):
                continue
            now = int(_read(path))
            if now != DECODERS[name]:
                if name not in before or now not in ASKED:  # else this add-on asked for that itself, in another version
                    before[name] = now
                changed.append(name)
        if changed:
            os.makedirs(os.path.dirname(self._kept), exist_ok=True)
            with open(self._kept + ".new", "w", encoding="utf-8") as file:  # first, should Kodi stop meanwhile
                json.dump(before, file)
            os.replace(self._kept + ".new", self._kept)
            for name in changed:
                _write(PARAMETER % name, str(DECODERS[name]))
            self._log("picture analysis on: the decoder keeps a copy of the picture from the next video on")
        # Already so: by an older start of this add-on, or by whoever owns the box.
        self.since = time.monotonic() if changed else 0.0

    def _give_back(self):
        self.since = None
        before = self._before()
        for name, value in before.items():
            path = PARAMETER % name
            if os.path.exists(path) and int(_read(path)) in ASKED:
                _write(path, str(value))
                self._log("picture analysis off: the decoder's setting put back to %d" % value)
        if before:
            os.remove(self._kept)
        with contextlib.suppress(OSError):
            os.remove(Camera.HANDED)

    def ready(self, began):
        """Whether the video started at that moment has a copy (None: it was there before this add-on)."""
        if self.since is None:
            return False
        return self.since == 0.0 if began is None else began >= self.since


def told_to(codec):
    """Whether the copy of such a video has to be asked for before it starts."""
    return not LIVE and codec.lower().startswith(TOLD)


def kept(codec, points):
    """How wide and high the copy is that the decoder keeps: `points`, those of the video, None if they are not known."""
    if LIVE:
        return None
    part = 4 if codec.lower().startswith("vp") else 2 if told_to(codec) else 1
    return points and (points[0] // part, points[1] // part)


def colours_of(codec, points):
    """How many colours across and down that copy has, if they are to be had as they are (straight.py pair()); else None. The chip
    makes lines of so many times 32 points only, and far too few of them at once stop it for seconds."""
    there = kept(codec, points)
    if not there or not told_to(codec) or points[1] % 4 or there[0] % 64:
        return None
    across, down = there[0] // 2, there[1] // 2
    return (across, down) if 720 <= across <= SMALL[0] and 320 <= down <= SMALL[1] else None


def size_of(codec, points):
    """How large a copy is worth reading."""
    if LIVE:
        return SMALL
    there = kept(codec, points)
    return SHARP if there and there[0] > SMALL[0] else SMALL


# How many points across and lines down the colours of a SHARP copy in the video's own numbers are further than its brightness, in
# those of the colours (straight.py pair()). Measured with a test pattern, on a box as this add-on is for: the chip's scaler leaves
# some of them out before it begins.
SET = 0.75, 0.7


# The same where the colours are as the decoder's own copy has them, colours_of(); and how much too high both are, blue and red,
# of 255: that copy is made of four points at a time, and at each step what lies between two numbers becomes the higher one, so
# more yet where the chip's scaler comes after. Against the films' own ten bits, with four of them: a little less than on average,
# where as many points are taken for further than they are as for less far.
SET_OWN, HIGHER_OWN, HIGHER = (-0.12, 0.0), (0.35, 0.2), (0.6, 0.3)


def _further(size, there):
    """The same for planes(), in whole ones of the colours' across, of the brightness's down: what may be left out. `there`: the copy it
    is made from, of which a colour is two by two points."""
    across, down = 2 * there[0] / size[0], there[1] / size[1]
    return int(across > 1.5 and abs(across - 2) > 0.01), 0 if size[1] * 10 // there[1] == 10 else round(1.22 / down + 0.65)


def placed():
    """Where the video is on the display: (left, top, wide, high) in parts of it; None if that is not told, or is all of it."""
    try:
        left, top, right, bottom = map(int, _read(SHOWN[0]).split())
        wide, high = map(int, _read(SHOWN[1]).lower().split("x"))
        place = left / wide, top / high, (right + 1 - left) / wide, (bottom + 1 - top) / high
    except (OSError, ValueError, ZeroDivisionError):
        return None
    if min(place[2:]) <= 0 or place == (0, 0, 1, 1):
        return None
    return tuple(round(part, 5) for part in place)


def _ask_in(number, size=4):
    return (1 << 30) | (size << 16) | (ord("V") << 8) | number


_CAMERAS = weakref.WeakSet()


@atexit.register
def _end():
    ending.already()
    for camera in list(_CAMERAS):
        camera.end()


class Camera:
    """Takes the picture shown now, `wide` x `high` (wide in steps of 32), as bytes: blue, green, red of each
    point, 0 to 255. One at a time for the whole box: whoever else wants one waits for its turn.

    It has to: opened twice at once, the device gives what was never copied, and loses the memory of one of the
    two, 24 MB of the 400 or so there are for videos, until the box restarts. So each waits for its turn before
    opening it. Another program may still do it at the same moment (Kodi's own screenshots, what lights the back of a
    display): then this one lets it pass, and when too much was lost, nothing is read any more.

    Who takes all those of the video and large ones (`keep`), and is alone to want it, keeps it open from one to the next, until the video stops (leave()): at each opening the box finds that memory anew, where the numbers of others may
    still come from its caches, over the copy: with a film, in one copy out of three. Who has to wait says so (WANTED), and
    then each opens it for a single picture.

    Two that want the same picture of the video read it once: who has read one leaves it for the other (HANDED). Not one
    larger than SMALL: leaving it would take as long as reading it.

    `own`: the video's own numbers instead, black at 16 and white at 235: a brightness for each point, then how blue and how red
    two by two of them are. Not every box gives those: see `able`. The colours are put where the brightness is, but for a small one
    only if it is known how wide and high the decoder's own copy is, `there` (kept()); if `raw` they are as far from there as `set`
    tells: whoever draws them puts them there better, between two of them. `higher`: how much too high both are, for who needs to
    know. `colours`: how many of them, where they are to be as the decoder has them (colours_of()).

    `device` may be a file of such pictures, one after the other: for the tests on a PC."""

    HANDED = os.path.join("/dev/shm" if os.path.isdir("/dev/shm") else tempfile.gettempdir(), "spatialvision-picture")
    WANTED = HANDED + "-wanted"
    _HEAD = struct.Struct("<8sHHq")  # what it is, how wide and high, its number by the chip's count

    # Those that are not too high, of each kind of numbers.
    _likely = {curve: bytes(range(highest + 1)) for curve, highest in LIKELY.items()}
    _bright = {curve: bytes(range(16 + highest * 219 // 255 + 1)) for curve, highest in LIKELY.items()}

    def __init__(self, wide, high, device=DEVICE, own=False, keep=False, there=None, raw=False, colours=None):
        self.wide, self.high, self.own = wide, high, own
        self._device = device or DEVICE
        self._live = LIVE and not own and (not device or device == DEVICE)
        self.real = self._real = self._device.startswith("/dev/") and not LIVE
        # A small one in two copies would have fewer colours than the chip is to be asked for: far too few at once stop it for seconds.
        self._paired, self.asked = own and wide >= SHARP[0], lambda: None  # straight.py's
        self.colours = tuple(colours) if colours and self._paired and raw and self._real else None
        self.set, self.higher = ((SET_OWN, HIGHER_OWN) if self.colours else (SET, HIGHER)) if raw and self._real else ((0.0, 0.0), (0.0, 0.0))
        self._first = (0, 0) if raw or not self._real else tuple(map(round, SET)) if self._paired else _further((wide, high), there) if there else (0, 0)
        self.size = wide * high + 2 * self.colours[0] * self.colours[1] if self.colours else wide * high * 3 // (2 if own else 1)
        self._beat = Beat() if own and self._real else None
        self._lock, self._number, self._held = threading.Lock(), 0, None
        self._straight = straight.Straight(_ask_in) if self._real else None
        self._shared, self._keep = self._real and wide <= SMALL[0] and not own, keep
        self.error, self.count, self.handed = "", None, False
        self.took = 0.0  # seconds the last one took to be read, once it was its turn
        self._open = self._place = None  # the device kept open, as (it, the file that is locked meanwhile), and its memory
        _CAMERAS.add(self)
        self._again = 0  # how many pictures more that one is believed to be still the same, where the chip does not tell its name

    def take(self, curve=None, count=None, last=None):
        """The picture, or None when there is none to be had: no video, or one of which no copy is kept.

        A few points in a row of a copy may not be the video's but anything at all, left there by what used that memory
        before (64 bytes or more): they would be the lightest of the picture. So a number too high for its `curve`
        (analysis.KINDS) is only believed if one above or below it is about as high, or if a second copy has one too.

        `count`: the number of the picture shown now, and `last` that of the last one had, by the chip's count (Beat):
        one read by another process since then is as good. Then `count` says which this is, `handed` whether it was."""
        with ending.whole(), self._lock:
            self.count, self.handed = count, False
            try:
                with self._turn():
                    shared = self._shared and not self._open
                    data = count is not None and shared and self._found(count, last)
                    if not data:
                        get, began = self._copy if self._real else self._seen if self._live else self._next, time.monotonic()
                        data = get()
                        if not data and self._straight and self._straight.mixed:  # the video went on meanwhile: that one, then
                            began = time.monotonic()
                            data = get()
                        self.took = time.monotonic() - began
                        if curve in LIKELY and self._odd(data, curve):
                            data = get()
                        if count is not None and self._beat and self._straight.of is not None:
                            self.count = self._straight.of
                        if count is not None and shared and len(data) == self.size:
                            self._leave(count, data)
                self.error = ""
            except OSError as err:
                data, self.error = None, str(err)
        return data if data and len(data) == self.size else None

    @property
    def able(self):
        """Whether this box gives the video's own numbers, as far as it is known."""
        return not self._real or self._straight.on

    def _odd(self, data, curve):
        if self.own:
            data = data[: self.wide * self.high]
        likely = (self._bright if self.own else self._likely)[curve]
        high = b"" if data.isascii() else data.translate(None, likely)
        if not high:
            return False
        # The highest of them are enough: they make the picture's peak. A lot of them are its own, as in a test pattern.
        top = next(value for value in range(255, 0, -1) if value in high)
        most = max(len(likely), top - TOP)
        if len(high) - len(high.translate(None, bytes(range(most, 256)))) > len(data) // MANY:
            return False
        # Each has to have one beside it, a line up or down, that is nearly as high as those that are too high.
        line, marks = len(data) // self.high, data.translate(bytes(value >= most for value in range(256)))
        near, at = bytes(value >= len(likely) - NEAR for value in range(256)), marks.find(1)
        while at >= 0:
            start = at // line * line
            beside = [int.from_bytes(data[there : there + line].translate(near), "little") for there in (start - line, start + line) if there >= 0]
            mine = int.from_bytes(marks[start : start + line], "little")
            if mine & (beside[0] | beside[-1]) != mine:
                return True
            at = marks.find(1, start + line)
        return False

    @contextlib.contextmanager
    def _turn(self):
        if not self._real:
            yield
            return
        import fcntl

        if self._open and not self._keeps():
            self._close()
        if self._open:
            try:
                yield
            except OSError:
                self._close()
                raise
            return
        turn = open(__file__, "rb")  # the same file for all the processes of this add-on
        try:
            try:
                fcntl.flock(turn, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                with contextlib.suppress(OSError):
                    _write(self.WANTED, "")
                fcntl.flock(turn, fcntl.LOCK_EX)
            if self._keeps():
                self._open, turn = (self._opened(), turn), None
                self._empty()
            yield
        except OSError:
            self._close()
            raise
        finally:
            if turn:
                turn.close()

    def _keeps(self):
        """Whether the device may stay open: this box reads it straight.py's way, and nobody else has waited for it."""
        try:
            return self._keep and self._straight.on and abs(time.time() - os.stat(self.WANTED).st_mtime) > SHARED
        except OSError:
            return True

    def _empty(self):
        """Have all of that memory out of the caches: the device does it before it gives a copy."""
        import fcntl

        fcntl.ioctl(self._open[0], _ask_in(straight.MADE), WAIT)
        os.pread(self._open[0], 64, 0)

    def _close(self):
        (device, turn), self._open, self._place = self._open or (None, None), None, None
        if turn:
            with ending.whole():
                self._shut(device)
                turn.close()

    def _shut(self, device):
        self._straight.rest()
        os.close(device)

    def end(self):
        """The program ends: no more pictures. Not in the middle of one."""
        self._lock.acquire(timeout=0.5)  # never given back; whoever has it for longer waits for its turn
        self._close()

    def leave(self):
        """There is nothing to read for a while: whoever wants it may have it."""
        with self._lock:
            self._close()

    __del__ = _close

    def _found(self, count, last):
        """What another process has just read, if it is this picture, or the one before and not the last one had."""
        try:
            with open(self.HANDED, "rb", buffering=0) as file:
                kind, wide, high, its = self._HEAD.unpack(file.read(self._HEAD.size))
                if kind == b"picture1" and (wide, high) == (self.wide, self.high) and count - 1 <= its <= count and (last is None or its > last):
                    data = file.read(self.size)
                    self.count, self.handed = its, True
                    return data
        except (OSError, struct.error):
            pass
        return None

    def _leave(self, count, data):
        with contextlib.suppress(OSError):  # no place for it: the other one reads its own
            file = os.open(self.HANDED, os.O_WRONLY | os.O_CREAT, 0o600)
            try:
                os.write(file, bytes(self._HEAD.size))
                os.pwrite(file, data, self._HEAD.size)
                os.pwrite(file, self._HEAD.pack(b"picture1", self.wide, self.high, count), 0)
            finally:
                os.close(file)

    def _copy(self):
        device = self._open[0] if self._open else self._opened()
        try:
            name = self._its
            if self.own:
                size, now = (self.wide, self.high), self._beat.now
                get = functools.partial(self._straight.pair, colours=self.colours) if self._paired else self._straight.planes
                data = self._straight.on and get(device, *size, name, now, self.asked, self._first) or b""
            else:
                data = self._straight.on and self._straight.read(device, self.wide, self.high, name) or os.pread(device, self.size, 0)
        finally:
            if not self._open:
                self._shut(device)
        if self._open and (not data and not self._straight.mixed or not self._straight.on):
            self._close()  # it is another memory now, or not to be read so: anew the next time
        return data

    def _opened(self):
        import fcntl

        before, self._held = self._held, len(self._memories() or ())
        if self._held >= LOST:
            raise OSError("the memory of %d copies was lost: the box has to restart" % self._held)
        if before is not None and self._held > before:
            raise OSError("another program is reading the picture")
        device = os.open(self._device, os.O_RDWR)
        try:
            fcntl.ioctl(device, _ask_in(2), self.wide)
            fcntl.ioctl(device, _ask_in(3), self.high)
            fcntl.ioctl(device, _ask_in(5, 8), WAIT)
        except OSError:
            os.close(device)
            raise
        return device

    def _its(self):
        """The name of the only one there is now: this one's, and still the same if it is kept. Asked once the copy is being made."""
        now = self._memories()
        if now is None:  # then it goes by where the copy is, which takes a moment to find
            self._again -= 1
            if self._open and self._place and self._again > 0:
                return self._place
            now, self._again = [self._straight.place()], 24
        if len(now) != 1 or self._open and self._place not in (None, now[0]):
            return ""
        self._place = now[0]
        return now[0]

    @staticmethod
    def _memories():
        """The copies the chip keeps memory for now, each by the name of its place. None when it does not say: it only has room to
        tell the first forty of all it keeps, and Dolby Vision takes about as many."""
        try:
            told = _read(MEMORY)
            return re.findall(r"amvideocap[^\n]*?addr=(\w+)", told) or (None if "NOT END" in told else [])
        except OSError:
            return []  # this box does not tell

    def _seen(self):
        """The picture Kodi's own capture (livecapture.py) left for this size, once it is a newer one than the last: b"" after WAIT ms."""
        mark, name = os.path.join(LIVE_DIR, "want-%dx%d" % (self.wide, self.high)), os.path.join(LIVE_DIR, "frame-%dx%d" % (self.wide, self.high))
        try:
            os.makedirs(LIVE_DIR, exist_ok=True)
            with open(mark, "w"):
                pass  # wanted now: Grabber takes this size for a few seconds
        except OSError as err:
            raise OSError("no place for the pictures: %s" % err)
        end = time.monotonic() + WAIT / 1000
        while True:
            try:
                with open(name, "rb", buffering=0) as file:
                    kind, wide, high, its = self._HEAD.unpack(file.read(self._HEAD.size))
                    if kind == b"picture1" and (wide, high) == (self.wide, self.high) and its != self._number:
                        data = file.read(self.size)
                        with open(name, "rb", buffering=0) as again:  # whole, if the number is still the same
                            if self._HEAD.unpack(again.read(self._HEAD.size))[3] == its and len(data) == self.size:
                                self._number = its
                                return data
            except (OSError, struct.error):
                pass
            if time.monotonic() >= end:
                return b""
            time.sleep(0.01)

    def _next(self):
        with open(self._device, "rb") as file:
            wide, high, count = struct.unpack("<HHH", file.read(6))
            if (wide, high) != (self.wide, self.high):
                raise OSError("these pictures are %d x %d" % (wide, high))
            file.seek(6 + self._number % count * self.size)
            self._number += 1
            return file.read(self.size)


def own(size, device=None, colours=None):
    """What takes pictures of that size in the video's own numbers; None if there are none to be had now. `colours`: as for Camera."""
    if LIVE:
        return None
    camera = Camera(*size, device, True, True, raw=True, colours=colours)
    for _ in range(3):
        if camera.take() is not None:
            return camera
        if camera.error or not camera.able:
            break
        time.sleep(PACE)
    return None


class Beat:
    """How many pictures of the video the chip has shown so far: now() is None where it does not tell."""

    def __init__(self, path=COUNT):
        try:
            self._file = os.open(path, os.O_RDONLY)
        except OSError:
            self._file = None

    def now(self):
        try:
            return None if self._file is None else int(os.pread(self._file, 32, 0))
        except (OSError, ValueError):
            return None

    def close(self):
        if self._file is not None:
            os.close(self._file)
            self._file = None

    __del__ = close


class Follow:
    """The video's pictures, each read once, as soon as it is shown. Of a video whose pictures come faster than they can
    be read, one in two or in three, always as far apart (`step`). `every`: seconds between two of the video's, None as
    long as it is not known. `least`: one in how many at least, for who cannot do anything with more of them.

    A picture is counted a moment before the display has it: until then the device gives the one before. While the video goes on
    that is the one seen; once it is held, or goes on picture by picture, the last one is read again."""

    def __init__(self, camera, beat):
        self._camera, self._beat, self._sure, self._was = camera, beat, True, None  # the last: `every`, as last known
        self.every, self.step, self.least = None, 1, 1
        self._count, self._at, self._took, self._last = None, 0.0, 0.03, None
        self._marks = collections.deque(maxlen=200)  # (its number, when it was shown), of those seen at that very moment
        self._looks = collections.deque(maxlen=24)  # (its number, when it was seen) of the last ones, whenever that was

    def next(self, curve, wait):
        """(the picture, when it was shown, on the monotonic clock), or None: there was no other for `wait` seconds, or it
        could not be read (Camera.error)."""
        if self._beat.now() is None:
            return self._by_the_clock(curve, wait)
        self._was = self.every or self._was
        stays = wait if self._sure or not self._was else min(wait, max(STAYS, (self.step + 1.5) * self._was))
        count, at = self._await(stays)
        if count is None and not self._sure:
            self._sure = True
            data = self._camera.take(curve)
            return data and (data, self._at + 0.001)  # after that one
        if count is None:
            self._camera.leave()
            return None
        self._sure = False
        data = self._camera.take(curve, count, self._count)
        if data is not None and not self._camera.handed:
            self._took += 0.1 * (min(0.1, self._camera.took) - self._took)
        if data is not None and self._camera.count != count and self.every:
            at -= (count - self._camera.count) * self.every
        self._count, self._at = count if data is None else self._camera.count, at
        return data and (data, at)

    def through(self, camera):
        """Have the next ones read by that one: larger, or smaller, it takes another time."""
        self._camera.leave()
        self._camera, self._took, self.step = camera, 0.03, self.least
        if self.every:
            self._pace(self.every)

    def _await(self, wait):
        """(the number of the next one to read, when it was shown), or (None, None) after `wait` seconds without."""
        seen, looked = None, 0.0
        end = time.monotonic() + wait
        while True:
            before, count, now = time.monotonic(), self._beat.now(), time.monotonic()
            if self._count is None or count is None:
                return count, now
            if count < self._count or count >= self._count + self.step or now >= end:
                break
            due = self._at + self.step * self.every if self.every else now
            seen, looked = count, now
            time.sleep(max(0.001, min(due - now - 0.004, end - now)) if now < due + 0.1 else 0.008)
        if count == self._count:
            return None, None
        likely = self._at + (count - self._count) * self.every if self.every else now
        if count < self._count or now > likely + 0.05 + (self.every or 0):
            self._forget()  # it was held, or it is another one
            likely = now
        # Seen late or not, `gone` of them take that long, give or take one: with another pace than that, it has changed.
        self._looks.append((count, now))
        gone = count - self._looks[0][0]
        if gone >= 16:
            every = (now - self._looks[0][1]) / gone
            if not self.every or abs(every / self.every - 1) > 0.02 + 1.5 / gone:
                self._forget()
                self._pace(every)
                likely = now
        if seen == count - 1 and now - looked < 0.005 and now - before < 0.002:  # it came at this very moment: that tells it better
            likely = now
            self._marks.append((count, now))
            if self.every and len(self._marks) > 24:
                first, then = self._marks[-24]
                if abs((now - then) / (count - first) / self.every - 1) > 0.025:
                    self._marks = collections.deque(list(self._marks)[-24:], self._marks.maxlen)
            first, then = self._marks[0]
            if len(self._marks) > 12:
                every = (now - then) / (count - first)
                if not self.every or len(self._marks) > 48 or abs(every / self.every - 1) > 0.03:  # so few only tell another one
                    self._pace(every)
        return count, min(now, likely)

    def _forget(self):
        if not self._marks:  # twice: what was known of it is not right either
            self.every, self.step = None, self.least
        self._marks.clear()
        self._looks.clear()

    def _pace(self, every):
        step = max(self.least, math.ceil(self._took / every - 0.05))
        if step < self.step and self._took > step * every and self.every and abs(every / self.every - 1) < 0.03:
            step = self.step  # hardly enough time for more: as it is, rather than now one, now the other
        self.every, self.step = every, step

    def at_least(self, step):
        self.least = self.step = step
        if self.every:
            self._pace(self.every)

    def _by_the_clock(self, curve, wait):
        end = time.monotonic() + wait
        while True:
            now = time.monotonic()
            if now < self._at + PACE * self.least:
                time.sleep(self._at + PACE * self.least - now)
            self._at = time.monotonic()
            data = self._camera.take(curve)
            if data is None or data != self._last:
                self._last = data
                return data and (data, None)
            if time.monotonic() >= end:
                return None
            self._at -= PACE / 2  # it had not gone on yet: sooner
