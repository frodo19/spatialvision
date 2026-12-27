"""How much light Dolby Vision's second layer adds to the picture, in a process of its own.

  python3 secondlayer.py <where the film is, as JSON (web.Server.film())>

The copy of the picture that the box's decoder keeps (capture.py) has the first layer only. In a film with a full second
layer (FEL), what is played is made of both: its bright places may be half as bright again. The box could not decode the
second layer of every picture beside the film, but it need not: within a scene, what it adds depends on how light a point
is, next to nothing else. So one picture of each scene is decoded here in both layers, read from the film ahead of its
turn, and what is told is how much is to be added to each brightness (Scene.light()). The mean light so found is right
within 1 %, the highest within some.

What is played is made of the first layer once the curve told with each picture went over it. So its light is told twice: for that
copy, curve and second layer together (Scene.light()); and for the picture the box plays without its second layer, which has been
through its curve (Scene.upper(), for layer.py).

It is told the film's clock on its input, a line of JSON each time: [the film's time, when that was, whether it is held],
as clock.Told has it; and answers with a line for each scene: when it begins, in seconds of the film, and its light. Kodi's
side is Lights: what draws the analysis over the video has it from there (picture.py), and the web page. Those that draw it ask
Second what is added to the picture shown then.
"""

import base64
import collections
import ctypes
import json
import os
import queue
import shutil
import struct
import subprocess
import sys
import threading
import time

import hevc

AHEAD = 8.0  # seconds of the film looked at before their turn
STEP = 0.5  # seconds from a picture that needs no other to the moment from which the next one is looked for
FRESH = 6.0  # seconds after which a scene is looked at once more: it may have other lights by then
JUMP = 1.5  # seconds by which the clock is off once the film was sought
EVERY = 4  # one point in so many of the second layer's lines, and of its columns: 130 000 points of a picture
LEVELS = 256  # brightnesses the light is told for, evenly from black to the PQ curve's end
UNIT = 8192.0  # steps told for the whole of that curve
RARE = 12  # points of a brightness that are too few to tell what is added to it by themselves
BLACK, WHITE = 64, 940  # a video's own numbers, of 1023
LIKE = 0.02  # of the PQ curve: a scene whose lightest point and mean light are told as no further from the last one's is the same


class Unknown(Exception):
    pass


# ---- its instructions


class _Told(hevc._Bits):
    def se(self):
        value = self.ue()
        return (value + 1) // 2 if value & 1 else -(value // 2)

    def fixed(self, bits):
        """A number told as its whole part and `bits` bits of the rest, as parts of 1."""
        whole = self.se()
        return whole + self.u(bits) / (1 << bits)


def read(unit):
    """What a unit of instructions says of the picture's light: ("curves": all of them, as they are told, "lights": the
    scene's darkest, lightest and mean, or None, "luma": [(from, up to, the numbers of its curve)] of a point's first number,
    "add": (offset, slope, threshold, most) of the second layer's). None if there is no second layer, or if it goes on with
    what the last one said."""
    b = _Told(hevc._plain(unit[2:]))
    if b.u(8) != 25:
        raise Unknown("another kind of instructions")
    b.u(6)
    form = b.u(11)
    b.u(8)
    if not b.u(1) or form & 0x700:
        return None  # nothing of its layers
    b.u(1)
    if b.u(2):
        raise Unknown("another kind of numbers")
    bits = b.ue()
    b.u(3)
    first, second = b.ue() + 8, (b.ue() & 255) + 8
    b.ue()
    b.u(5)
    if b.u(1):
        return None
    more = b.u(1)
    if b.u(1):
        return None
    begun = b.at
    b.ue(), b.ue(), b.ue()
    knots = []
    for _ in range(3):
        at, places = 0, []
        for _ in range(b.ue() + 2):
            at += b.u(first)
            places.append(at)
        knots.append(places)
    b.u(3), b.u(first), b.u(first)
    b.ue(), b.ue()
    luma = []
    for channel, places in enumerate(knots):
        for after, end in zip(places, places[1:]):
            if b.ue() == 0:
                order = b.ue() + 1
                if order == 1 and b.u(1):
                    raise Unknown("another kind of curve")
                curve = [b.fixed(bits) for _ in range(order + 1)]
            elif channel == 0:
                raise Unknown("another kind of curve")
            else:
                order, curve = b.u(2) + 1, None
                [b.fixed(bits) for _ in range(1 + 7 * order)]
            if channel == 0:
                luma.append((after, end, curve))
    added = [(b.u(second), *(b.ue() + b.u(bits) / (1 << bits) for _ in range(3))) for _ in range(3)]
    offset, most, slope, threshold = added[0]
    return {"curves": (luma, added), "lights": _lights(b) if more else None, "luma": luma, "bits": (first, second), "add": (offset, slope, threshold, most)}


def _lights(b):
    """The scene's darkest point, its lightest and its mean light, on the PQ curve; None where they are not told."""
    b.ue(), b.ue(), b.ue()
    b.u(9 * 16 + 3 * 32 + 9 * 16 + 3 * 16 + 32 + 11 + 24 + 10)
    count = b.ue()
    b.at += -b.at % 8
    for _ in range(count):
        size, level, at = b.ue(), b.u(8), b.at
        if level == 1:
            return tuple(b.u(12) / 4095 for _ in range(3))
        b.at = at + 8 * size
    return None


def alike(one, other):
    """Whether what two units say (read()) is of the same scene."""
    if one["lights"] is None or other["lights"] is None:  # their curves may tell each picture a little otherwise
        return one["curves"] == other["curves"]
    return all(abs(a - b) <= LIKE for a, b in zip(one["lights"], other["lights"]))


# ---- one picture that needs no other


class _Frame(ctypes.Structure):
    """The first members of FFmpeg's AVFrame, the same in all its versions."""

    _fields_ = [("data", ctypes.c_void_p * 8), ("line", ctypes.c_int * 8), ("more", ctypes.c_void_p), ("wide", ctypes.c_int), ("high", ctypes.c_int)]


class _Packet(ctypes.Structure):
    _fields_ = [("buf", ctypes.c_void_p), ("pts", ctypes.c_int64), ("dts", ctypes.c_int64), ("data", ctypes.c_void_p), ("size", ctypes.c_int)]


class Decoder:
    """FFmpeg's, which Kodi plays videos with."""

    def __init__(self):
        import filters

        p, i, s = ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p
        try:
            self._ff = ff = filters._library()
            for name, gives, takes in (
                    ("avcodec_find_decoder_by_name", p, (s,)), ("avcodec_alloc_context3", p, (p,)), ("avcodec_open2", i, (p, p, p)),
                    ("avcodec_free_context", None, (p,)), ("avcodec_send_packet", i, (p, p)), ("avcodec_receive_frame", i, (p, p)),
                    ("av_packet_alloc", p, ()), ("av_new_packet", i, (p, i)), ("av_packet_unref", None, (p,)), ("av_opt_set", i, (p, s, s, i)),
                    ("av_frame_alloc", p, ()), ("av_frame_unref", None, (p,))):
                function = getattr(ff, name)
                function.restype, function.argtypes = gives, takes
        except (filters.Missing, AttributeError):
            raise Unknown("no libavcodec")
        self._codec = ff.avcodec_find_decoder_by_name(b"hevc")
        if not self._codec:
            raise Unknown("no such decoder")
        self._packet, self._frame = p(ff.av_packet_alloc()), p(ff.av_frame_alloc())

    def lines(self, picture, each):
        """(how wide, how high, a function that gives one line of it) of a picture's brightnesses, one point in `each`."""
        ff = self._ff
        context = ctypes.c_void_p(ff.avcodec_alloc_context3(self._codec))
        try:
            # The last filter over the picture would change it by a step or two: it takes a third of the time.
            for name, value in ((b"threads", b"1"), (b"skip_loop_filter", b"all")):
                ff.av_opt_set(context, name, value, 0)
            if ff.avcodec_open2(context, self._codec, None) < 0 or ff.av_new_packet(self._packet, len(picture)) < 0:
                raise Unknown("the decoder does not take this")
            ctypes.memmove(_Packet.from_address(self._packet.value).data, picture, len(picture))
            done = ff.avcodec_send_packet(context, self._packet)
            ff.av_packet_unref(self._packet)
            if done < 0 or ff.avcodec_send_packet(context, None) < 0 or ff.avcodec_receive_frame(context, self._frame) < 0:
                raise Unknown("the decoder gave nothing")
            frame = _Frame.from_address(self._frame.value)
            wide, high, step, data = frame.wide, frame.high, frame.line[0], frame.data[0]
            if step < 2 * wide:
                raise Unknown("not 10 bits a point")
            found = [memoryview(ctypes.string_at(data + line * step, 2 * wide)).cast("H")[::each].tolist() for line in range(0, high, each)]
            ff.av_frame_unref(self._frame)
            return wide, high, found
        finally:
            ff.avcodec_free_context(ctypes.byref(context))


def whole(units):
    """A picture's units as a stream has them."""
    return b"".join(b"\0\0\0\1" + unit for unit in units)


# ---- what is added


class Scene:
    """Some pictures of one."""

    def __init__(self, told):
        self.told = told  # what its last picture said
        self._size = 1 << told["bits"][0]  # steps from nothing to the last number of the first layer
        self._count, self._added = [0] * self._size, [0.0] * self._size  # by that number: how many points have it, what they get in all
        self._many, self._upper = [0] * self._size, [0.0] * self._size  # the same by what its curve makes of it, and of the second layer alone

    def add(self, told, first, second):
        """A picture of it: what it says, and the lines of each layer, at the same places."""
        self.told = told
        pairs = collections.Counter()  # how many points have that number in the first layer, that one in the second
        for one, other in zip(first, second):
            pairs.update(zip(one, other))
        offset, slope, threshold, most = told["add"]
        curves, half = {}, {}
        for (one, other), points in pairs.items():
            if other not in half:
                far = other - offset
                sign = (far > 0) - (far < 0)
                half[other] = 0.5 * max(-2 * most, min(2 * most, (2 * far - sign) * slope + 2 * sign * threshold))
            if one not in curves:
                curve = next((curve for since, until, curve in told["luma"] if since <= one < until), told["luma"][-1][2])
                x = one / self._size
                curves[one] = min(1.0, max(0.0, sum(k * x ** power for power, k in enumerate(curve)))) - x
            self._count[one] += points
            self._added[one] += points * (half[other] + curves[one])
            curved = min(self._size - 1, max(0, one + round(curves[one] * self._size)))
            self._many[curved] += points
            self._upper[curved] += points * half[other]

    def light(self):
        """What to add to each of LEVELS brightnesses, on the PQ curve, in UNITs."""
        return self._levels(self._count, self._added)

    def upper(self):
        """The same where the curve is in the picture already."""
        return self._levels(self._many, self._upper)

    def _levels(self, count, added):
        size = self._size
        # A brightness that few points have is told with those beside it, one that none has as between the nearest.
        means, last = {}, size - 1
        for one in range(last + 1):
            if count[one]:
                reach = 0
                while reach < 6 and sum(count[max(0, one - reach) : one + reach + 1]) < RARE:
                    reach += 1
                around = slice(max(0, one - reach), one + reach + 1)
                means[one] = sum(added[around]) / sum(count[around])
        if not means:
            raise Unknown("a picture without points")
        seen, moved, following = sorted(means), [], 0
        for one in range(last + 1):
            while following < len(seen) and seen[following] < one:
                following += 1
            before, after = seen[max(0, following - 1)], seen[min(following, len(seen) - 1)]
            part = (one - before) / (after - before) if after > before and before <= one <= after else 0.0
            moved.append(size * (means[after] if one >= after else means[before] + part * (means[after] - means[before])))
        told, k = [], size / 1024
        for level in range(LEVELS):
            at = (BLACK + (WHITE - BLACK) * level / (LEVELS - 1)) * k
            low = int(at)
            value = moved[low] + (at - low) * (moved[low + 1] - moved[low])
            told.append(max(-32768, min(32767, round(value / k / (WHITE - BLACK) * UNIT))))
        return told


class Seeker:
    """The scenes of a film, each looked at once in both layers."""

    def __init__(self, pictures, decoder):
        """`pictures`: Pictures, or Streamed."""
        self.pictures, self._decoder = pictures, decoder
        self._scene, self._since, self.none = None, 0.0, 0  # the last one, when it was looked at; pictures without a second layer

    def after(self, start):
        """(when the first picture that needs no other is shown, from `start` or just before; the light of its scene, both ways, or
        None if it is known already). None where the film ends."""
        first = self.pictures.after(start)
        if first is None:
            return None
        when, _, picture = first
        layer, told = getattr(picture, "beside", None) or (None, b"")
        told = told and read(told)
        if not told or not layer or not layer[2]:
            self.none += 1
            return when, None
        scene = self._scene
        if scene is None or not alike(scene.told, told):
            scene = Scene(told)
        elif abs(when - self._since) < FRESH:
            return when, None
        stream = self.pictures.film.stream
        heads = [unit for units in stream._units.values() for unit in units]
        wide, high, second = self._decoder.lines(whole(hevc.split(layer[2])), EVERY)
        wide_, high_, one = self._decoder.lines(whole(heads + [unit for unit in hevc.split(picture)]), EVERY * (stream.header.wide // wide))
        if len(one) != len(second) or len(one[0]) != len(second[0]):
            raise Unknown("layers that do not go together")
        scene.add(told, one, second)
        self._scene, self._since = scene, when
        return when, (scene.light(), scene.upper())

    def sought(self):
        """The film goes on elsewhere."""
        self._scene = None
        self.pictures.sought()


def packed(light):
    return base64.b64encode(struct.pack("<%dh" % len(light), *light)).decode()


def unpacked(told):
    """The same as parts of the PQ curve."""
    data = base64.b64decode(told)
    return [value / UNIT for value in struct.unpack("<%dh" % (len(data) // 2), data)]


class Second:
    """What Dolby Vision's second layer adds, by when a picture was shown."""

    def __init__(self):
        self._scenes, self._clock = [], None

    def hear(self, news):
        """`news`: {"lights": Lights.scenes, or its uppers, "clock": Lights.clock}, or one of both."""
        if "lights" in news:
            known = {packed: light for _, packed, light in self._scenes}
            self._scenes = [(when, packed, known.get(packed) or unpacked(packed)) for when, packed in news["lights"]]
        self._clock = news.get("clock", self._clock)

    def light(self, at):
        """For the one shown then; None if that is not known, or if there is none."""
        if not self._scenes or not self._clock:
            return None
        seen, since, held = self._clock
        when = seen if held else seen + at - since
        return next((light for begins, _, light in reversed(self._scenes) if begins < when + 0.02), None)


# ---- the process


class Clock:
    """The film's, as Kodi tells it."""

    def __init__(self):
        self._told, self._news = None, queue.Queue()
        threading.Thread(target=self._listen, daemon=True).start()

    def _listen(self):
        try:
            with open(0, "rb", closefd=False) as heard:  # not sys.stdin, see picturepainter._listen()
                for line in heard:
                    self._news.put(json.loads(line))
        except (OSError, ValueError):
            pass
        self._news.put(None)

    def now(self, wait=0.0):
        """Its time, None until it is told; `wait`: seconds for something new, at most. EOFError once Kodi is gone."""
        try:
            while True:
                news = self._news.get(timeout=wait) if wait else self._news.get_nowait()
                if news is None:
                    raise EOFError
                self._told, wait = news, 0.0
        except queue.Empty:
            pass
        if self._told is None:
            return None
        told, at, held = self._told
        return told if held else told + time.monotonic() - at


def _say(**what):
    os.write(1, json.dumps(what, separators=(",", ":")).encode() + b"\n")


def follow(pictures, clock, say):
    """Tell each scene's light, the next ones before their turn, until EOFError."""
    seeker, looked, last = Seeker(pictures, Decoder()), None, 0.0  # up to where the film was looked at; the clock's last time
    while True:
        now = clock.now()
        while now is None:
            now = clock.now(1.0)
        if looked is None or now < last - JUMP or now > looked + JUMP:
            looked = now  # it was sought
            seeker.sought()
            say(anew=1)
        last = now
        if looked > now + AHEAD:
            clock.now(min(1.0, looked - now - AHEAD))
            continue
        try:
            found = seeker.after(looked)
        except hevc.Unknown as err:
            if not getattr(err, "again", False):
                raise
            found = None  # what is streamed is not there yet
            seeker.pictures.sought()
        if found is None:
            clock.now(2.0)
            looked = max(looked, now)  # as far as it goes
            continue
        when, light = found
        if light:
            say(at=round(when, 3), light=packed(light[0]), upper=packed(light[1]))
        elif seeker.none > 5 and seeker._scene is None:
            raise Unknown("no second layer in it")
        looked = max(looked, when) + STEP


class Pictures:
    """Those of a file that need no other, or of a Blu-ray's."""

    def __init__(self, film):
        self.film = film

    def after(self, start):
        """The first from there on, or just before, as film.Given tells it: (when it is shown, True, its bytes). None at the end."""
        return next(self.film._from_first(start), None)

    def sought(self):
        """The next one asked for is elsewhere."""


class Streamed:
    """The same of what Kodi streams, from its memory (tapfilm.py): they are gone through as they come."""

    def __init__(self, streamed):
        self._streamed, self._going, self.film = streamed, None, None

    def after(self, start):
        if self._going is None:
            self.film = self._streamed.at(start)
            self._going = self.film._from_first(0.0)
        for when, alone, data in self._going:
            if alone and when > start - STEP:
                return when, alone, data
        self._going = None
        return None

    def sought(self):
        self._going = None


def main(where):
    try:
        os.nice(10)
    except (AttributeError, OSError):
        pass
    import film

    where, clock = json.loads(where), Clock()
    try:
        if "pid" in where:
            import tapfilm

            follow(Streamed(tapfilm.Streamed(where, clock.now, lambda text: None, sparse=True)), clock, _say)
        with film.open_told(where) as source:
            follow(Pictures(film.Film(source)), clock, _say)
    except (EOFError, BrokenPipeError):
        pass
    except Exception as err:  # noqa: BLE001 - told in Kodi's log
        try:
            _say(log="picture analysis, second layer: %s: %s" % (type(err).__name__, err if isinstance(err, (Unknown, hevc.Unknown)) else ""))
        except OSError:
            pass


# ---- in Kodi


class Lights:
    """That process, as long as someone wants what it tells, and what it told of the film that plays."""

    BEHIND = 5.0  # seconds after which a scene that is over is forgotten

    def __init__(self, log):
        self._log, self._lock = log, threading.Lock()
        self._what = self._proc = self._door = self._clock = None
        self.clock = None  # the film's, as clock.Told has it
        self.scenes, self.uppers, self.number = [], [], 0  # [[when it begins, its light]], [[when, its upper one]], and how often that changed

    def follow(self, path, told, paused, open_it, buffer, codec, disc):
        """What plays, as web.Web.film() is told it, again and again."""
        import film
        from clock import Display, FilmClock, Seen, Told

        what = path, film.kind_of(codec), disc and disc.playlist
        if what != self._what:
            self.stop()
            self._what, self._clock = what, Told(Seen(disc and disc.clock or FilmClock(), Display()))  # to the very picture: each scene has its own light
            where, self._door = film.place_of(path, what[1], open_it, buffer(path) if what[1] else 0, disc)
            if where and what[1] == "hevc":
                env = {name: value for name, value in os.environ.items() if not name.startswith("PYTHON")}
                self._proc = subprocess.Popen(self.PYTHON() + [os.path.abspath(__file__), json.dumps(where)], stdin=subprocess.PIPE,
                                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)
                threading.Thread(target=self._listen, args=(self._proc,), name="spatialvision-layer", daemon=True).start()
        news = self._clock.news(told, time.monotonic(), paused)
        if news:
            self.clock = news
            self._tell(news)

    @property
    def likely(self):
        """Whether what is added is known, or may still be; None as long as nobody asked for it."""
        return None if self._what is None else bool(self.uppers or self._proc and self._proc.poll() is None)

    @staticmethod
    def PYTHON():
        return [shutil.which("python3") or "/usr/bin/python3"]

    def _tell(self, news):
        if self._proc:
            try:
                self._proc.stdin.write(json.dumps(news).encode() + b"\n")
                self._proc.stdin.flush()
            except (OSError, ValueError):
                pass  # it is gone, and said why

    def _listen(self, proc):
        for line in proc.stdout:
            try:
                told = json.loads(line)
            except ValueError:  # cut short: it was stopped while it told it
                break
            if "log" in told:
                self._log(told["log"])
                continue
            with self._lock:
                if proc is not self._proc:
                    return
                if "anew" in told:
                    if not self.scenes:
                        continue
                    self.scenes, self.uppers = [], []
                else:
                    seen, since, held = self.clock
                    now = seen if held else seen + time.monotonic() - since
                    old = [when for when, _ in self.scenes if when < told["at"]]
                    over = max((k for k, when in enumerate(old) if when < now - self.BEHIND), default=0)
                    self.scenes, self.uppers = (each[over : len(old)] + [[told["at"], told[name]]] for each, name in ((self.scenes, "light"), (self.uppers, "upper")))
                self.number += 1
        with self._lock:  # it only stops by itself when it cannot go on: its last scene is not what comes next
            if proc is not self._proc:
                return
            if self.scenes:
                self.scenes, self.uppers, self.number = [], [], self.number + 1
        self._log("picture analysis: the second layer is not measured any more")

    def stop(self):
        """Nobody wants it any more, or something else plays."""
        with self._lock:
            proc, self._proc = self._proc, None
            if self.scenes:
                self.scenes, self.uppers, self.number = [], [], self.number + 1
        self._what = None
        if self._door:
            self._door.close()
            self._door = None
        if proc:
            for end in (proc.stdin.close, proc.kill):
                try:
                    end()
                except OSError:
                    pass
            threading.Thread(target=proc.wait, daemon=True).start()


if __name__ == "__main__":
    main(*sys.argv[1:])
