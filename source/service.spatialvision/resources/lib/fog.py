"""A fog as warm as what the speakers and the objects play, in the room of the classic view.

The fog is a picture of 160 x 100 that shows how loud it is all over the room: a sum of pictures
made beforehand, one for each of PLACES, under a soft smoke that drifts. The louder, the thicker
and the hotter; a sound shows as loud as its meter says, wherever it is, from the faintest the meters
show on. All without numpy: the dots of a picture are one large number, or bytes.

No Kodi import here. The table is made by tools/make_fog.py.
"""

import array
import collections
import functools
import json
import math
import struct
import zlib

import scene as s
from heat import EASE, FULL, MOMENTS, _chunk, _shared, _windows, palette, unpack
from scene import SILENT_DB

CUBE = 0.075  # what is at ear height is that high, see scene.lifted()
# Where the sounds whose pictures are made beforehand are, in the room shown: what is between some of
# them is shared out among those (heat.js has them too).
STOPS, HEIGHTS = (-1.0, -0.6, -0.3, 0.0, 0.3, 0.6, 1.0), (0.0, 0.5, 1.0)
PLACES = [(x, y, z) for z in HEIGHTS for y in STOPS for x in STOPS]

# The fog on 160 x 100, how loud it is on 80 x 50: all of it is soft.
WIDE, HIGH = s.PANEL_W // 4, s.PANEL_H // 4
CELLS, DOTS = WIDE // 2 * HIGH // 2, WIDE * HIGH

PEAK = 16  # bits of the brightest dot of a place's picture
UNIT, LOW = 0.35, -72.0  # dB from one level to the next, and those of the first
SMOKE_BIAS, TINT_BIAS = 3.0, 2.0  # dB added to what may be below 0
A_STEP = 0.03  # one step of an opacity, which is told by its logarithm
LEAST_SEEN = (-4.0, -2.2, -1.2)  # the least of these: by how loud, how thick, how far inside the room
# How opaque it is, by how loud, dB: from the faintest sound the meters show on, but thin there.
SEEN = ((SILENT_DB, 0.0), (-60.0, 0.03), (-50.0, 0.11), (-40.0, 0.32), (-30.0, 0.52), (-20.0, 0.68),
        (-10.0, 0.80), (-5.0, 0.86))
CAP = (-4.5, 1.5)  # dB of the hottest colour, and how softly it is reached
LEVELS = 201  # those a cell may have: with its smoke and tints on top, it still fits in a byte
CLEAR = 0.02  # less opaque than that is none at all
DRIFTS = (2.25, -1.5)  # cells a second the smoke goes to the right
PHASES = 16  # steps it takes from one cell to the next: at 24 pictures a second it moves in each

RISES = 0.06  # seconds in which it gets most of the way to something louder
FALLS = 80.0  # dB a second, once that is over
LONGEST = 0.1  # seconds: how loud it is, is told in steps no longer than that
RUN_UP = 0.8  # seconds before the first picture from which on it is told


def _between(value, stops):
    """Interpolate in ((value, result), ...)."""
    for (low, a), (high, b) in zip(stops, stops[1:]):
        if value <= high:
            break
    return a + (b - a) * min(1.0, max(0.0, (value - low) / (high - low)))


def _steps(function):
    """What to make of each byte."""
    return bytes(min(255, max(0, int(function(k) + 0.5))) for k in range(256))


def _number(dots):
    return int.from_bytes(dots, "little")


class Speakers:
    """How loud it is at each of the places: each sound where it is heard, as loud as its meter says. What two
    neighbours play alike is heard from in between, and no more from the two (heat._shared)."""

    def __init__(self, room=None, bass=None):
        """`bass`: where the bass is heard from, None for the room's subwoofers."""
        self._mix = room is None  # the original mix: each sound where the film has it (scene.Mix)
        self._room = room or s.Mix()
        self._spots = {number: bass if bass and number in self._room.subs else place for number, place in enumerate(self._room.places)}
        self._pairs = self._room.neighbours(wide=True)
        self._aims = set(self._room.aims)
        self.levels = [SILENT_DB] * len(PLACES)  # dB
        self._parts, self._looks = {}, collections.deque(maxlen=MOMENTS)  # see heat._shared()
        self._drawn = {}  # see _places()

    def step(self, scene, when, seconds):
        room, powers, played = self._room, [1e-9] * len(PLACES), [0.0] * len(self._spots)
        for index in scene.objects:
            level, place = scene.level(index, when), scene._source(index, when)
            if level <= SILENT_DB or not place:
                continue
            power = 10.0 ** (level / 10.0)
            alone = None if place is s.SUBWOOFER else one_speaker(room, self._aims, place)
            if place is s.SUBWOOFER or alone:
                for number, part in (alone,) if alone else room.lows:
                    played[number] += part * power
            else:
                for at, part in self._places(place):
                    powers[at] += power * part
        self._looks.append([10.0 * math.log10(each) if each > 1e-10 else -100.0 for each in played])
        for place, level in _shared(self._looks, self._spots, self._pairs, self._parts, EASE * seconds).values():
            power = 10.0 ** (level / 10.0)
            for at, part in _room_parts(*(round(each, 2) for each in place)):
                powers[at] += power * part
        up, fall = 1.0 - math.exp(-seconds / RISES), FALLS * seconds
        self.levels = [max(SILENT_DB, now + (level - now) * up if level > now else max(level, now - fall))
                       for now, level in zip(self.levels, [10.0 * math.log10(power) for power in powers])]

    def _places(self, place):
        """[(number of a place, part of the power)] of a sound that Atmos has there."""
        found = self._drawn.get(place)
        if found is None:
            found = _spread([(self._room.drawn(*place), 1.0)] if self._mix else self._room.heard_from(*place))
            if len(self._drawn) >= 8192:
                self._drawn.clear()
            self._drawn[place] = found
        return found


class Run:
    """How loud it is at each of the places, from one film time to the next."""

    def __init__(self, room=None, bass=None):
        self._how = room, bass
        self.restart()

    def restart(self):
        """What was heard so far is over: the film was sought."""
        self._at, self._speakers = None, Speakers(*self._how)

    def at(self, scene, when):
        """[dB] at that film time."""
        if self._at is None or not 0.0 <= when - self._at <= RUN_UP:
            self.restart()
            self._at = when - RUN_UP
        count = max(1, math.ceil((when - self._at) / LONGEST - 0.01))
        seconds = (when - self._at) / count
        for _ in range(count if seconds > 0.0 else 0):
            self._at += seconds
            self._speakers.step(scene, self._at, seconds)
        self._at = when
        return self._speakers.levels


def one_speaker(room, aims, place):
    """(speaker, part of the power) if what comes from there is a channel that one speaker of that room plays
    alone, else None: only that may be the same sound as a neighbour's (heat._shared). `aims`: room.aims."""
    if place in aims or _speaker_at(place):
        shares = room.shares(*place)
        if len(shares) == 1:
            return shares[0]
    return None


def _spread(parts):
    """[(number of a place, part of the power)] of these [(place as shown, part)]."""
    found = {}
    for place, share in parts:
        for at, part in _room_parts(*place):
            found[at] = found.get(at, 0.0) + share * part
    return list(found.items())


@functools.lru_cache(maxsize=4096)
def _room_parts(x, y, z):
    """[(number of a place, part of the power)] of something in between some of PLACES."""
    return [((c * len(STOPS) + j) * len(STOPS) + i, wx * wy * wz) for c, wz in _on(z, HEIGHTS)
            for j, wy in _on(y, STOPS) for i, wx in _on(x, STOPS) if wx * wy * wz > 1e-4]


def _on(value, stops):
    """[(stop, part)] of a value between two of these."""
    value = min(stops[-1], max(stops[0], value))
    for k, (low, high) in enumerate(zip(stops, stops[1:])):
        if value <= high:
            part = (value - low) / (high - low)
            return [(k, 1.0 - part), (k + 1, part)]


@functools.lru_cache(maxsize=1024)
def _speaker_at(place):
    """The speaker that Atmos has there, if there is one."""
    return next((spot for spot in s.SPEAKERS[:-1] if math.dist(spot, place) < 0.1), None)


def _mean(one, other, size):
    """Half of each of two numbers made of bytes."""
    return (one & other) + (((one ^ other) & _even(size)) >> 1)


@functools.lru_cache(maxsize=16)
def _even(size):
    return _number(b"\xfe" * size)


def larger(dots, wide):
    """Twice as wide and as high, straight in between."""
    count = len(dots)
    out = bytearray(2 * count)
    out[0::2] = dots
    out[1::2] = _mean(_number(dots), _number(dots[1:] + dots[-1:]), count).to_bytes(count, "little")
    out, wide = bytes(out), 2 * wide
    between = _mean(_number(out), _number(out[wide:] + out[-wide:]), 2 * count).to_bytes(2 * count, "little")
    return b"".join([part for at in range(0, 2 * count, wide) for part in (out[at : at + wide], between[at : at + wide])])


def _png(planes):
    """A picture of the fog, from its red, green, blue and opacity. Not packed: it is only 64 KB,
    and Kodi reads it at once, as this makes it."""
    dots = bytearray(len(planes[0]) * 4)
    for k, plane in enumerate(planes):
        dots[k::4] = plane
    size = WIDE * 4
    rows = b"".join([part for at in range(0, len(dots), size) for part in (b"\0", dots[at : at + size])])
    return _BEGIN + _chunk(b"IDAT", zlib.compress(rows, 0)) + _END


_BEGIN = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", WIDE, HIGH, 8, 6, 0, 0, 0))
_END = _chunk(b"IEND", b"")


class Fog:
    """All of it: the pictures of one film time after the other."""

    def __init__(self, path, colours="green", room=None):
        """`room`: the listener's, scene.Layout.for_heat(), to show the sound as it plays it; None for the
        original mix, in today's room."""
        self._room = room
        with open(path, "rb") as file:
            about = json.loads(file.readline())
            table = memoryview(unpack(file.read()))
        take = _Taker(table)
        self._kernels = [
            _number(array.array("I", array.array("H", bytes(take(CELLS * 2)))).tobytes()) for _ in PLACES
        ]
        self._tint = _number(take(CELLS))
        self._smoke = [[bytes(take(CELLS)) for _ in range(PHASES)] for _ in DRIFTS]
        # What of it is within the room: one table is for all the frames of a room seen in another view (tools/make_fog.py)
        masks = {frame: bytes(take(DOTS)) for frame in about.get("masks", ("",))}
        mask = masks.get("raised" if s.TALL and s.FRAME == "wide" else s.FRAME) or next(iter(masks.values()))
        self._inside = _number(bytes(255 if each else 0 for each in mask))
        self._mask = _number(mask)
        self._tables(palette(colours))
        self.restart()

    def _tables(self, colours):
        """What each byte is turned into, on its way to a colour and an opacity."""
        def soft(level):  # the louder, the hotter, all the way up the palette
            return CAP[0] - CAP[1] * math.log1p(math.exp((CAP[0] - level) / CAP[1]))
        bias = 2 * SMOKE_BIAS + TINT_BIAS
        self._capped = _steps(lambda k: (soft(k * UNIT + LOW - bias) - LOW) / UNIT)
        thick = round(-LEAST_SEEN[1] / A_STEP)  # the fog is as thick as usual all over
        self._seen = bytes(min(255, each + thick) for each in _steps(
            lambda k: (math.log(max(1e-9, _between(k * UNIT + LOW, SEEN))) - LEAST_SEEN[0]) / A_STEP))
        def opaque(k):
            part = math.exp(k * A_STEP + sum(LEAST_SEEN))
            return 255 * min(0.88, part) if part >= CLEAR else 0
        self._opaque = _steps(opaque)
        self._inks = inks(colours)

    def restart(self):
        """What was heard so far is over: the film was sought."""
        self._run = Run(self._room)

    def recolour(self, colours):
        """Other colours from the next picture on, all that was heard kept (showcase.py)."""
        self._inks = inks(palette(colours))

    def at(self, scene, when):
        """The picture for that film time; None if nothing is known then."""
        if not scene.complete():
            return None
        return self._fog(when, self._run.at(scene, when))

    def _fog(self, when, levels):
        powers = [10.0 ** (level / 10.0) for level in levels]
        bits = 31 - PEAK - math.ceil(math.log2(sum(powers)))  # so that no sum is too large
        weights = [round(power * 2.0 ** bits) if power > 1.1e-7 else 0 for power in powers]  # SILENT_DB is 1e-7
        total = sum(kernel * weight for kernel, weight in zip(self._kernels, weights) if weight)
        numbers = {0: total.to_bytes(CELLS * 4, "little"), 4: (total >> 4).to_bytes(CELLS * 4, "little")}
        loud = 0
        windows = _windows(bits + PEAK - FULL, LOW, UNIT, LEVELS)
        for shift, (steps, below) in zip((8, 12, 16, 20, 24), windows):
            seen = numbers[shift % 8][shift // 8 :: 4]
            loud &= _number(seen.translate(below))
            loud |= _number(seen.translate(steps))
        loud += self._tint
        for planes, speed in zip(self._smoke, DRIFTS):
            loud += _drifted(planes, round(speed * PHASES * when))
        loud = loud.to_bytes(CELLS, "little").translate(self._capped)
        seen = _number(larger(loud.translate(self._seen), WIDE // 2)) + self._mask
        opaque = (seen & self._inside).to_bytes(DOTS, "little").translate(self._opaque)
        loud = larger(loud, WIDE // 2)
        return _png([loud.translate(ink) for ink in self._inks] + [opaque])


def inks(colours):
    """What each level of the fog is turned into, its red, green and blue, by the palette's stops: also the
    colours of the preview of the appearance window (colourwindow.py)."""
    stops = [(level, colour) for level, _, colour in colours]
    return [_steps(lambda k, c=c: _between(k * UNIT + LOW, [(low, colour[c]) for low, colour in stops]))
            for c in range(3)]


class _Taker:
    """One part of the table after the other."""

    def __init__(self, table):
        self._table, self.at = table, 0

    def __call__(self, size):
        self.at += size
        return self._table[self.at - size : self.at]


def _drifted(planes, steps):
    """That smoke, moved to the right by so many steps, see PHASES."""
    cells, step = divmod(steps, PHASES)
    plane, wide = planes[step], WIDE // 2
    cut = -cells % wide
    return _number(b"".join([part for at in range(0, CELLS, wide)
                             for part in (plane[at + cut : at + wide], plane[at : at + cut])]))
