"""The room's sound as a map of heat, worked out a dozen times a second without numpy.

In a film without objects each speaker heats the floor from where it is to the listener, the
louder the hotter. What two neighbours play alike is heard from in between: that phantom image heats
the floor there, and no more where the two are. In one with objects the room is full of dots, which
light up where an object goes by.

No Kodi import here: the tests share it. The tables are made by tools/make_heat.py.
"""

import array
import functools
import json
import math
import os
import struct
import zlib

from scene import FALL, MAX_OBJECTS, SILENT_DB, SPEAKERS, lifted

# From how loud it is to how it looks: (dB, opacity, colour). Below the first one there is none.
COLOURS = {
    "green": ((-50.0, 0.0, (20, 92, 50)), (-40.0, 0.23, (24, 112, 60)), (-30.0, 0.47, (86, 206, 92)),
              (-22.0, 0.72, (255, 214, 60)), (-14.0, 0.84, (255, 138, 30)), (-7.0, 0.9, (255, 42, 40))),
    "weather": ((-52.0, 0.0, (22, 44, 150)), (-44.0, 0.40, (30, 72, 205)),
                (-34.0, 0.58, (32, 190, 232)), (-25.0, 0.70, (70, 220, 92)),
                (-15.0, 0.81, (255, 226, 52)), (-6.0, 0.9, (255, 50, 40))),
    # "Néon", soft, as the colours one may choose (colours.CHOICES): cyan for the quiet sounds (bright, so that
    # they show), then indigo, darker so that the two are told apart, magenta, a light pink, the room's white;
    # each about as much of the way (heat.js has it too).
    "neon": ((-52.0, 0.0, (40, 205, 235)), (-44.0, 0.50, (40, 205, 235)),
             (-34.0, 0.62, (80, 88, 225)), (-25.0, 0.72, (200, 92, 190)),
             (-15.0, 0.82, (226, 156, 214)), (-6.0, 0.9, (240, 244, 250))),
}


def palette(colours):
    """The (dB, opacity, colour) stops of a palette: "green", "weather" or "neon", or ["custom", numbers of
    colours.CHOICES] for one of one's own colours, with the stops of "green"."""
    if isinstance(colours, (list, tuple)) and len(colours) == 2 and colours[0] == "custom":
        import colours as chosen

        return chosen.heat_palette(chosen.numbers(",".join(map(str, colours[1])), 2, 4, chosen.HEAT_FIRST),
                                   COLOURS["green"])
    return COLOURS.get(colours, COLOURS["weather"]) if isinstance(colours, str) else COLOURS["weather"]


# In a film without objects, how opaque the floor is at SILENT_DB, and where the palette begins: what the
# meters show is seen there too.
FAINTEST = (0.04, 0.16)


def shown(colours, look="sheet"):
    """The stops of that map: those of the palette; of the floor's, they begin where a speaker is first seen, and its meter's bar
    begins: at SILENT_DB, faint."""
    stops = palette(colours)
    if look not in ("sheet", "balls"):
        return stops
    (level, _, _), *rest = stops
    least, faint = FAINTEST
    return ((SILENT_DB, least, rest[0][2]), (level, faint, rest[0][2]), *rest)


def seen(stops, level):
    """(opacity, colour) of something that loud."""
    for (low, faint, dull), (high, strong, bright) in zip(stops, stops[1:]):
        if level <= high:
            break
    part = min(1.0, max(0.0, (level - low) / (high - low)))
    return faint + (strong - faint) * part, [a + (b - a) * part for a, b in zip(dull, bright)]


GREY, FAINT = (96, 108, 122), 0.6  # what a ball is like where nothing is heard: colour, opacity
MOMENTS = 20  # see scene.MOMENT: those in which two levels have to rise and fall together

# Two speakers play the same sound if how much louder one is than the other stays as it is: the spread of
# that, dB, for a phantom image to begin, and to be all there.
SPREAD = (2.2, 1.2)
BOTH = (-60.0, 8)  # told by the moments both are louder than that, of which there have to be so many
TOGETHER = (0.3, 0.6)  # and how alike they rise and fall, if both do so by more than MOVES
MOVES = 0.5  # dB
SIDE = 0.5  # how much of it is heard in between one in front and one at the side or behind: less clearly so
EASE = 3.0  # how fast that share changes: all of it in a third of a second, so that nothing flickers


def _between(*pair):
    return tuple(SPEAKERS.index((x, y, 0.0)) for x, y in pair)


CENTRE = SPEAKERS.index((0.0, 1.0, 0.0))
FRONT = _between((-1.0, 1.0), (1.0, 1.0))
NEIGHBOURS = (
    FRONT, _between((-1.0, 1.0), (0.0, 1.0)), _between((0.0, 1.0), (1.0, 1.0)),
    _between((-1.0, 1.0), (-1.0, 0.0)), _between((1.0, 1.0), (1.0, 0.0)),
    _between((-1.0, 0.0), (-1.0, -1.0)), _between((1.0, 0.0), (1.0, -1.0)),
    _between((-1.0, -1.0), (1.0, -1.0)),
)


BASS = SPEAKERS.index((0.5, 1.0, 0.0))  # which of them plays it


def _power(level_db):
    return 10.0 ** (level_db / 10.0)


def _same(one, other):
    """0 to 1: whether two speakers play the same sound, by their levels, dB moment by moment: a sound between
    the two is louder in one than in the other by as much all along. What merely begins or ends with
    another does not stay so."""
    seen = [(a, b) for a, b in zip(one, other) if a > BOTH[0] and b > BOTH[0]]
    count = len(seen)
    if count < BOTH[1]:
        return 0.0
    mean, means = sum(a for a, _ in seen) / count, sum(b for _, b in seen) / count
    seen = [(a - mean, b - means) for a, b in seen]
    spread = math.sqrt(sum((a - b) ** 2 for a, b in seen) / count)
    most, least = SPREAD
    part = min(1.0, max(0.0, (most - spread) / (most - least)))
    square, squares = sum(a * a for a, _ in seen) / count, sum(b * b for _, b in seen) / count
    if part and min(square, squares) > MOVES ** 2:
        least, most = TOGETHER
        alike = sum(a * b for a, b in seen) / count / math.sqrt(square * squares)
        part *= min(1.0, max(0.0, (alike - least) / (most - least)))
    return part


def _shared(looks, places, pairs, parts, change):
    """{speaker, or two: (place, dB)} of the speakers of `places` {number: place} at the last of these moments,
    each with all speakers' dB. What two neighbours play alike is heard once, from where a mixing desk panned it
    to be as loud in each (a quarter of a turn from the one to the other), and no more from the two.

    `parts` keeps how much of it that is, by pair, which changes by `change` at most: so nothing flickers."""
    powers = [_power(level) for level in looks[-1]]
    alike, whole = [], dict.fromkeys(places, 0.0)
    for a, b, between in pairs:
        least, part = min(powers[a], powers[b]), 0.0
        if least >= 1e-6 and (between is None or powers[between] <= least / 2):  # else that one is heard there
            part = _same([look[a] for look in looks], [look[b] for look in looks])
        was = parts.get((a, b), 0.0)
        part = parts[a, b] = min(was + change, max(was - change, part))
        if part > 0.05 and least > 1e-7:
            alike.append((a, b, part))
            whole[a] += part
            whole[b] += part
    left, found = {number: powers[number] for number in places}, {}
    for a, b, part in alike:
        part /= max(1.0, whole[a], whole[b])  # no more than there is
        if places[a][1] != places[b][1]:
            part *= SIDE
        pa, pb = part * powers[a], part * powers[b]
        left[a] -= pa
        left[b] -= pb
        way = math.atan(math.sqrt(pb / pa)) * 2.0 / math.pi
        place = tuple(p + (q - p) * way for p, q in zip(places[a], places[b]))
        found[a, b] = place, 10.0 * math.log10(pa + pb)
    for number, power in left.items():
        if power > 1e-7:
            found[number] = places[number], 10.0 * math.log10(power)
    return found


def _heard(looks, parts, change):
    """_shared() in the original mix: today's speakers on the floor, and those side by side."""
    return _shared(looks, {number: (x, y) for number, (x, y, height) in enumerate(SPEAKERS) if not height},
                   [(a, b, CENTRE if (a, b) == FRONT else None) for a, b in NEIGHBOURS], parts, change)


def _heard_room(looks, room, pairs, parts, change):
    """The same in the listener's room (scene.Layout.for_heat()): its speakers on the floor and its
    subwoofers, where they stand, and what two neighbours of them play alike."""
    return _shared(looks, {number: room.places[number][:2] for number, kind in enumerate(room.kinds)
                           if kind in ("floor", "sub")}, pairs, parts, change)


class Sources:
    """What is heard, and from where. It falls like the meters, once it is over (scene.FALL)."""

    def __init__(self, room=None, bass=None):
        """`bass`: where that of the original mix is heard from, None for the subwoofer it has on the floor."""
        self._bass = bass
        self._last, self._at = {}, 0.0
        self._parts = {}  # see _shared()
        self._room = room
        self._pairs = room and room.neighbours(high=False, wide=True)

    def at(self, when, looks):
        """[(place, power)] at that film time."""
        change = EASE * max(0.0, when - self._at)
        found = (_heard(looks, self._parts, change) if self._room is None else
                 _heard_room(looks, self._room, self._pairs, self._parts, change))
        if self._bass and BASS in found:
            found[BASS] = self._bass, found[BASS][1]
        cooled = FALL * max(0.0, when - self._at)
        for which, (place, level) in self._last.items():
            place, now = found.get(which, (place, SILENT_DB))
            if level - cooled > now:
                found[which] = place, level - cooled
        self._last, self._at = found, when
        return [(place, _power(level)) for place, level in found.values()]


def _chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


@functools.lru_cache(maxsize=1024)
def _blank(size):
    """So many times 0, as a part of what _packed() makes."""
    packer = zlib.compressobj(1, zlib.DEFLATED, -15)
    return packer.compress(bytes(size)) + packer.flush(zlib.Z_FULL_FLUSH)


def _packed(before, dots, after):
    """The same as zlib.compress() of these dots between so many times 0, which takes no time."""
    packer = zlib.compressobj(1, zlib.DEFLATED, -15)
    middle = packer.compress(dots) + packer.flush(zlib.Z_FULL_FLUSH)
    check = zlib.adler32(bytes(after), zlib.adler32(dots, zlib.adler32(bytes(before))))
    return b"\x78\x01" + _blank(before) + middle + _blank(after) + b"\x03\x00" + struct.pack(">I", check)


def unpack(data):
    """What a table's file has after its first line (tools/make_heat.py, make_fog.py): packed with xz, or as
    before, half as well, with zlib."""
    if data[:6] == b"\xfd7zXZ\0":
        import lzma

        return lzma.decompress(data)
    return zlib.decompress(data)


def _where(about):
    """Where in the panel a picture belongs, in its pixels: left, top, width, height. One made for another room seen from
    the same place (tools: "made", its focal length and its centre) is as much larger or smaller as that room is drawn."""
    spot = tuple(about[name] * about["dot"] for name in ("left", "top", "wide", "high"))
    if "made" not in about:
        return spot
    import scene

    focal, across, down = about["made"]
    k = scene._FOCAL / focal
    return (scene._CENTRE_X + k * (spot[0] - across), scene._CENTRE_Y + k * (spot[1] - down), k * spot[2], k * spot[3])


def box(path):
    """The same, told by its table."""
    with open(path, "rb") as file:
        about = json.loads(file.readline())
    if "wide" not in about:  # the fog's: all over the panel of the room it was made for
        import scene

        about.update(left=0, top=0, wide=scene.PANEL_W, high=scene.PANEL_H, dot=1)
    return _where(about)


def where(look, path):
    """Where in the panel the pictures of that map belong, `path` being its table: the fog's, all over it. Those
    of the comets: where the room's dots are, and as far beyond as the glow of a comet goes that is at a speaker in
    a corner of the room drawn (scene.use_room()), those on a wall up high included."""
    if look != "dots":
        return box(path)
    import scene

    if scene.VIEW == "default":
        left, top, wide, high = box(path)
    else:  # no table of its own: only what is worked out here
        left, top, wide, high = scene._CENTRE_X, scene._CENTRE_Y, 0, 0
    right, bottom = left + wide, top + high
    for x in (-1.0, 1.0):
        for y in (-1.0, 1.0):
            for z in (0.0, 1.0):
                across, down, near = scene.project(*lifted(x, y, z, Comets.CUBE))
                size = Comets.HEAD * scene._FOCAL_MADE / scene._DISTANCE * near  # its head's, as in Comets._see()
                reach = math.ceil(max(1.0, Comets.HALO) * size) + 3  # its tail, as wide next to it, has the wider glow
                left, right = min(left, math.floor(across) - reach), max(right, math.ceil(across) + reach)
                top, bottom = min(top, math.floor(down) - reach), max(bottom, math.ceil(down) + reach)
    left, top = max(0, left), max(0, top)
    return left, top, min(scene.PANEL_W, right) - left, min(scene.PANEL_H, bottom) - top


class _Picture:
    """A picture in the room. Its dots, and the 0 each row of a PNG begins with, are numbers of
    the palette."""

    def __init__(self, path, colours="green", room=None):
        """`room`: the listener's, scene.Layout.for_heat(), to show the sound as it plays it; None for the
        original mix, in today's room."""
        self._room = room
        with open(path, "rb") as file:
            self._about = json.loads(file.readline())
            self._table = unpack(file.read())
        wide, high = self._about["wide"], self._about["high"]
        self._row, self._size = wide + 1, (wide + 1) * high
        self._paint(colours)
        self.restart()

    def _paint(self, colours):
        """Its colours: the palette, and the PNG's beginning that has them."""
        self._colours = self._stops(colours)
        self._low, self._high = self._colours[0][0], self._colours[-1][0]  # dB
        self.__dict__.pop("_step", None)  # Sheet's, of the palette before
        made, opacities = bytearray(), bytearray()
        for opacity, colour in self._palette():
            made += bytes(map(round, colour))
            opacities.append(round(255 * opacity))
        self._begin = b"\x89PNG\r\n\x1a\n" + _chunk(
            b"IHDR", struct.pack(">IIBBBBB", self._about["wide"], self._about["high"], 8, 3, 0, 0, 0)
        ) + _chunk(b"PLTE", bytes(made)) + _chunk(b"tRNS", bytes(opacities))

    def _stops(self, colours):
        return palette(colours)

    def recolour(self, colours):
        """Other colours from the next picture on, all that was heard kept: the live preview of the window
        "Apparence de la heatmap" (showcase.py)."""
        self._paint(colours)
        self._drawn = None  # Balls and Dots make a picture again only once it is not the same

    def _look(self, level):
        """(opacity, colour) of something that loud."""
        return seen(self._colours, level)

    def _png(self, dots):
        return self._begin + _chunk(b"IDAT", zlib.compress(dots, 1)) + _chunk(b"IEND", b"")

    def _palette(self):
        """Yield (opacity, colour) of each, the first one being seen through."""
        raise NotImplementedError

    def restart(self):
        """What was heard so far is over: the film was sought."""
        raise NotImplementedError

    def at(self, scene, when):
        """The picture for that film time, None if it is not known yet what is heard then."""
        raise NotImplementedError


class _Stamped(_Picture):
    """One made of many small pictures, drawn beforehand for each colour, the far ones first."""

    def __init__(self, *how, **more):
        super().__init__(*how, **more)
        self._stamps = []  # of each thing, by colour: (its first pixel, where in the table, wide, high)

    def _draw(self, dots, steps, which, without=b"\0"):
        for thing in which:
            start, *table = self._stamps[thing][steps[thing]]
            for at, pixels in self._rows(*table, without):
                at += start
                dots[at : at + len(pixels)] = pixels

    @functools.lru_cache(maxsize=8192)
    def _rows(self, at, wide, high, without):
        """[(how far from the first pixel, pixels)] of it, but for those at its edge."""
        rows = []
        for down in range(high):
            row = self._table[at + down * wide : at + (down + 1) * wide]
            pixels = row.lstrip(without)
            if pixels:
                rows.append((down * self._row + wide - len(pixels), pixels.rstrip(without)))
        return rows


class _Flat(_Picture):
    """One of the floor, for a film without objects."""

    def _stops(self, colours):
        return shown(colours)

    def restart(self):
        self._sources = Sources(self._room)

    def at(self, scene, when):
        scene.weigh(when)
        looks = scene.looks(when, MOMENTS)
        if scene.weighed < when or not looks:  # a moment later there is more
            return None
        return self.png(self._sources.at(when, looks))

    def png(self, sources):
        """The picture for these [(place, power)]."""
        raise NotImplementedError

    def _weights(self, sources):
        """How loud it is at each of some places along the walls."""
        count = self._about["places"]
        weights = [0.0] * count
        for place, power in sources:
            first, part = divmod(_along(place) * count, 1.0)
            weights[int(first) % count] += power * (1.0 - part)
            weights[(int(first) + 1) % count] += power * part
        return weights


def _along(place):
    """How far round the walls from the front left corner on, clockwise: 0 to 1."""
    reach = max(map(abs, place)) or 1.0
    x, y = (each / reach for each in place)
    return (1.0 + x if y == 1.0 else 3.0 - y if x == 1.0 else 5.0 - x if y == -1.0 else 7.0 + y) / 8.0


FULL = 14  # bits of a picture's brightest dot
WINDOWS = (8, 12, 16, 20, 24)


@functools.lru_cache(maxsize=None)
def _windows(bits, low, step, count):
    """How to tell the colours, that many, of numbers of 32 bits that stand for a power times
    2 ** (FULL + bits): from which level on, and how many dB each.

    Looked at through windows of 8 bits: what each makes of them, and where to believe the one
    below instead, as it sees less than 4 of them.
    """
    found = []
    for shift in WINDOWS:
        steps, below = bytearray(256), bytearray(256)
        for each in range(256):
            if each < 16 and shift != WINDOWS[0]:
                below[each] = 255
            else:
                level = 10.0 * math.log10((each + 0.5) * 2.0 ** (shift - FULL - bits))
                steps[each] = min(count - 1, max(0, round((level - low) / step)))
        found.append((bytes(steps), bytes(below)))
    return found


class Sheet(_Flat):
    """The whole floor, as hot at each place as all that is heard there makes it.

    For each of some places along the walls there is a picture of what a sound there does. The map
    is their sum, each times how loud it is: all dots at once, side by side in one large number.
    """

    STEPS = 64  # colours, once for each third of a dot that is to be seen
    FULL = 16  # bits of a picture's brightest dot, so that its faint edge is seen all round

    def __init__(self, *how, **more):
        super().__init__(*how, **more)
        size = self._size * 2
        self._pictures, end = [], self._about["places"] * size
        for at in range(0, end, size):
            dots = array.array("I", array.array("H", self._table[at : at + size]))
            self._pictures.append(int.from_bytes(dots.tobytes(), "little"))
        self._cover = int.from_bytes(self._table[end:], "little")
        self._table = None
        # The 0 each row of the PNG begins with stays so, however loud it is: else Kodi cannot read it.
        self._rows_open = int.from_bytes((b"\0" + b"\xff" * (self._row - 1)) * self._about["high"], "little")

    @functools.cached_property
    def _step(self):
        """dB from one colour to the next."""
        return (self._high - self._low) / (self.STEPS - 1)

    def _palette(self):
        for thirds in range(4):
            for step in range(self.STEPS):
                opacity, colour = self._look(self._low + step * self._step)
                yield opacity * thirds / 3 if step else 0.0, colour

    def png(self, sources):
        weights = self._weights(sources)
        if sum(weights) < 1e-7:  # SILENT_DB
            return self._png(bytes(self._size))
        bits = 31 - self.FULL - math.ceil(math.log2(sum(weights)))  # so that no sum is too large
        total = sum(picture * round(weight * 2.0 ** bits)
                    for picture, weight in zip(self._pictures, weights) if weight)
        size = 4 * self._size
        # Those that begin within a byte are got from numbers shifted by 4 bits.
        numbers = {0: total.to_bytes(size, "little"), 4: (total >> 4).to_bytes(size, "little")}
        dots = 0
        tell = _windows(bits + self.FULL - FULL, self._low, self._step, self.STEPS)
        for shift, (steps, below) in zip(WINDOWS, tell):
            seen = numbers[shift % 8][shift // 8 :: 4]
            dots &= int.from_bytes(seen.translate(below), "little")
            dots |= int.from_bytes(seen.translate(steps), "little")
        return self._png(((dots | self._cover) & self._rows_open).to_bytes(self._size, "little"))


class Balls(_Stamped, _Flat):
    """Balls all over the floor: small and grey where it is quiet, they grow and get hotter with
    what is heard there."""

    STEPS = 25  # sizes, and as many colours
    COLD, HOT = SILENT_DB, -7.0  # dB of the first and of the last
    LIT = 8.0  # dB above the first at which nothing of the grey is left
    MOST = 0.95  # how opaque they are then
    SHADES, DARKEST, SHINE = 6, 0.4, (0.16, 0.4)
    RIMS = (0.75, 0.3)  # how opaque a pixel is that one covers for the most part, or just touches
    RIM = 0.85  # how bright those are: hardly darker than the ball, no dark ring round it
    KINDS = SHADES + len(SHINE) + len(RIMS)  # of pixels of each colour: these, then the bright spot

    def __init__(self, *how, **more):
        super().__init__(*how, **more)
        at = 0
        for left, top, wide, high in self._about["balls"]:
            start, size = self._row * top + 1 + left, wide * high
            self._stamps.append([(start, at + step * size, wide, high) for step in range(self.STEPS)])
            at += size * self.STEPS
        # What a sound at each of the places along the walls does to each of them.
        table, count = array.array("H", self._table[at:]), len(self._stamps)
        self._heats = [[each / 65535.0 for each in table[first : first + count]]
                       for first in range(0, len(table), count)]
        self._drawn = None
        self._touched = bytes(range(0, self.STEPS * self.KINDS + 1, self.KINDS))

    def _palette(self):
        yield 0.0, (0, 0, 0)
        for step in range(self.STEPS):
            level = self.COLD + (self.HOT - self.COLD) * step / (self.STEPS - 1)
            lit = min(1.0, (level - self.COLD) / self.LIT)
            full = [a + (b - a) * lit for a, b in zip(GREY, self._look(level)[1])]
            seen = FAINT + (self.MOST - FAINT) * lit
            for shade in range(self.SHADES):
                bright = self.DARKEST + (1.0 - self.DARKEST) * shade / (self.SHADES - 1)
                yield seen, [each * bright for each in full]
            for white in self.SHINE:
                yield seen, [each + (255 - each) * white * lit for each in full]
            for opacity in self.RIMS:
                yield seen * opacity, [each * self.RIM for each in full]

    def png(self, sources):
        powers = [1e-9] * len(self._stamps)
        for weight, heats in zip(self._weights(sources), self._heats):
            if weight > 1e-8:
                powers = [power + weight * heat for power, heat in zip(powers, heats)]
        a_step = (self.HOT - self.COLD) / (self.STEPS - 1)
        steps = [min(self.STEPS - 1, max(0, round((10.0 * math.log10(power) - self.COLD) / a_step)))
                 for power in powers]
        if steps != self._drawn:
            dots = bytearray(self._size)
            # What they just touch is to be seen against the floor, but not against one behind.
            self._draw(dots, steps, range(len(steps)))
            self._draw(dots, steps, range(len(steps)), self._touched)
            self._drawn, self._last = steps, self._png(dots)
        return self._last


class Dots(_Stamped):
    """Small balls all over the room: grey, but where an object goes by they show how loud it is. Only the
    objects on their way (scene.moving()): those that stay where they are, and the bass, are not shown.

    They cool down as fast as the meters fall, so its way is seen behind it. Each is a circle of a few
    pixels, drawn beforehand for each colour and some distances; the far ones come first.
    """

    STEPS = 25  # colours, the first one being grey
    COLD, HOT = SILENT_DB, -7.0  # dB of the first and of the last
    LIT = 20.0  # dB above the first at which nothing of the grey is left
    SHADES, DARKEST, SHINE, RIMS = 6, 0.4, (0.16, 0.4), (0.37, 0.68)
    KINDS = SHADES + len(SHINE) + len(RIMS)  # of pixels of each colour: these, then the bright spot
    RIM = 0.5  # how bright those are that the circle covers in part

    COOLS = FALL  # dB a second
    AWAY = 100.0  # dB that are lost over half the room's width
    ROUND = 0.08  # of that width: so close to the object nothing is lost
    REACH = 0.23  # and no dot further than that lights up: only those round the object, however loud
    STRIDE, STRIDES = 0.12, 5  # how far it goes between two looks, and how many there are at most
    CUBE = 0.075  # what is at ear height is that high, see scene.lifted()

    def __init__(self, *how, **more):
        super().__init__(*how, **more)
        self._where = [each[:3] for each in self._about["dots"]]
        circles, at = [], 0  # by distance and colour: (radius, where in the table)
        for radii in self._about["circles"]:
            circles.append([])
            for radius in radii:
                circles[-1].append((radius, at))
                at += (2 * radius + 1) ** 2
        for _, _, _, across, down, near in self._about["dots"]:
            middle = self._row * down + 1 + across
            self._stamps.append([(middle - radius * (self._row + 1), at, 2 * radius + 1, 2 * radius + 1)
                                 for radius, at in circles[near]])
        empty = bytearray(self._size)
        self._draw(empty, [0] * len(self._stamps), range(len(self._stamps)))
        self._empty = bytes(empty)

    def _palette(self):
        yield 0.0, (0, 0, 0)
        for step in range(self.STEPS):
            level = self.COLD + (self.HOT - self.COLD) * step / (self.STEPS - 1)
            lit = min(1.0, (level - self.COLD) / self.LIT)
            full = [a + (b - a) * lit for a, b in zip(GREY, self._look(level)[1])]
            seen = FAINT + (1.0 - FAINT) * lit
            for shade in range(self.SHADES):
                bright = self.DARKEST + (1.0 - self.DARKEST) * shade / (self.SHADES - 1)
                yield seen, [each * bright for each in full]
            for white in self.SHINE:
                yield seen, [each + (255 - each) * white * lit for each in full]
            for opacity in self.RIMS:
                yield seen * opacity, [each * self.RIM for each in full]

    def restart(self):
        self._warm = [self.COLD] * len(self._about["dots"])
        self._at = self._drawn = None
        self._heard = {}

    def at(self, scene, when):
        if not scene.complete():
            return None
        since = self._at if self._at is not None and 0.0 <= when - self._at < 1.0 else when
        cooled, self._at = self.COOLS * (when - since), when
        warm = self._warm = [each - cooled for each in self._warm] if cooled else self._warm
        now = {}
        for index in scene.visible(when):
            part = scene.moving(index, when) if index < MAX_OBJECTS else 0.0
            if not part:  # only the sounds on their way
                continue
            level = scene.level(index, when) + 10.0 * math.log10(part)  # fading in as it sets off, out as it stops
            if level <= self.COLD:
                continue
            for place, ago in self._way(scene, index, since, when):
                hot = level - self.COOLS * ago
                for spot, lost in self._spots(place):
                    for dot, loss in self._around(*spot):
                        heat = hot - lost - loss
                        if not ago:  # where two are now, it is as loud as both
                            now[dot] = now.get(dot, 0.0) + _power(heat)
                        elif heat > warm[dot]:
                            warm[dot] = heat
        for dot, power in now.items():
            warm[dot] = max(warm[dot], 10.0 * math.log10(power))
        a_step = (self.HOT - self.COLD) / (self.STEPS - 1)
        steps = [0 if each <= self.COLD else min(self.STEPS - 1, round((each - self.COLD) / a_step))
                 for each in warm]
        if steps != self._drawn:
            dots = bytearray(self._empty)
            self._draw(dots, steps, [dot for dot, step in enumerate(steps) if step])
            self._drawn, self._last = steps, self._png(dots)
        return self._last

    def _way(self, scene, index, since, when):
        """[(place, seconds ago)] from where the object was the last time to where it is.

        In the room shown; but as Atmos has it, for the listener's room to tell where it is heard."""
        at = scene.place if self._room is None else lambda index, when: scene.paths[index].at(when)
        before, now = at(index, since), at(index, when)
        strides = min(self.STRIDES, math.ceil(math.dist(before or now, now) / self.STRIDE))
        for back in range(max(1, strides)):
            ago = (when - since) * back / max(1, strides)
            place = at(index, when - ago)
            yield tuple(round(each * 25.0) / 25.0 for each in place), ago

    def _spots(self, place):
        """[(place in the room shown, dB less than the object)] from where it is heard."""
        if self._room is None:
            return ((place, 0.0),)
        found = self._heard.get(place)
        if found is None:
            found = self._heard[place] = [
                (tuple(round(each * 25.0) / 25.0 for each in spot), -10.0 * math.log10(part))
                for spot, part in self._room.heard_from(*place)]
            if len(self._heard) > 8192:
                self._heard.clear()
        return found

    @functools.lru_cache(maxsize=256)
    def _around(self, x, y, z):
        """[(dot, dB lost up to there)] of those that a sound at that place may reach."""
        x, y, z = lifted(x, y, z, self.CUBE)
        there, found = (x, y * self._about["depth"], z * self._about["height"]), []
        for dot, place in enumerate(self._where):
            far = math.dist(there, place)
            loss = self.AWAY * max(0.0, far - self.ROUND)
            if far < self.REACH:
                found.append((dot, loss))
        least = min(loss for _, loss in found) if found else 0.0  # the nearest one shows all of it
        return [(dot, loss - least) for dot, loss in found]


def _comet_look(scene, index, when, part):
    """(x, y, z as shown, dB) of an object at that film time, rounded as the pages are told it, `part` of it being
    on its way (scene.moving()): it fades in as it sets off, and out as it stops. None if not heard."""
    level = scene.level(index, when) + 10.0 * math.log10(part)
    place = scene.place(index, when) if level > SILENT_DB else None
    if place is None:
        return None
    return round(place[0], 4), round(place[1], 4), round(place[2], 4), round(level, 1)


class Ways:
    """Where each object on its way was, RATE times a second on the film's own clock (film times k / RATE), over
    the last TAIL seconds: the tails of the comets. web.py tells the pages the same looks (from one of these), and
    heat.js keeps them just so, whenever each side makes its pictures."""

    RATE = 12  # looks a second
    TAIL = 1.2  # seconds kept

    def __init__(self, spare=0.0):
        self.spare = spare  # seconds it may be asked to go back, at most: it keeps the looks of that much more
        self.restart()

    def restart(self):
        self.kept = {}  # {index: [(k, x, y, z, dB)]}, the oldest first
        self.at = self.last = None  # the film time of the last call, and the last k looked at then
        self._parts = {}  # {index: how much of it is on its way} at that last look
        self.fresh = True  # whether the last call started anew

    def follow(self, scene, when):
        """Brought to that film time: ({index: (x, y, z, dB)} of those on their way then, {index: [(k, x, y, z,
        dB)]} of the looks new since the last time). After a seek, a long pause in the calls, or a step back (the
        film held at a time before the last one told, web.py), it starts anew (`fresh`), with the looks of the
        last TAIL seconds that the scene still knows. How much each is on its way then is that of the last look:
        worked out RATE times a second, no more. Nothing while not all of the scene is told, as Comets.at() is
        not called then."""
        if not scene.complete():
            self.fresh = False
            return {}, {}
        now = math.floor(when * self.RATE + 1e-6)
        fresh = self.at is None or not -self.spare <= when - self.at <= self.TAIL
        first = now - round((self.TAIL + self.spare) * self.RATE) + 1
        if fresh:
            self.restart()
        else:
            first = max(self.last + 1, first)
        self.fresh = fresh
        new = {}
        for k in range(first, now + 1):
            then, parts = k / self.RATE, {}
            for index in sorted(scene.visible(then)):
                part = scene.moving(index, then) if index < MAX_OBJECTS else 0.0
                found = part and _comet_look(scene, index, then, part)
                if found:
                    parts[index] = part
                    new.setdefault(index, []).append((k, *found))
            self._parts = parts
        heads, there = {}, scene.visible(when)
        for index, part in sorted(self._parts.items()):  # those seen at the last look
            found = index in there and _comet_look(scene, index, when, part)
            if found:
                heads[index] = found
        self.at, self.last = when, now if fresh else max(now, self.last)
        for index, looks in new.items():
            self.kept.setdefault(index, []).extend(looks)
        oldest = when - self.TAIL - self.spare
        for index in list(self.kept):
            looks = self.kept[index]
            if looks[0][0] / self.RATE < oldest:
                looks = [look for look in looks if look[0] / self.RATE >= oldest]
                if looks:
                    self.kept[index] = looks
                else:
                    del self.kept[index]
        return heads, new


def chains(kept, heads, when):
    """[[(x, y, z as shown, how wide of the room's width, how bright, 0 to 1, dB, whether the head)]] of each object, its way
    from the oldest look on (Ways): its tail goes back no further than a jump."""
    found, far = [], Comets.BREAK * Comets.BREAK
    body, end = Comets.BODY
    for index in sorted(set(kept) | set(heads)):
        way = [(when - look[0] / Ways.RATE, look[1:]) for look in kept.get(index, ())]
        way = [look for look in way if -1e-6 <= look[0] <= Ways.TAIL]  # not those it has kept to spare
        if index in heads:
            way.append((None, heads[index]))
        if not way:
            continue
        first = len(way) - 1
        while first > 0:
            (x, y, z, _), (a, b, c, _) = way[first - 1][1], way[first][1]
            if (x - a) * (x - a) + (y - b) * (y - b) + (z - c) * (z - c) > far:
                break
            first -= 1
        chain = []
        for age, (x, y, z, level) in way[first:]:
            if age is None:
                chain.append((x, y, z, Comets.HEAD, 1.0, level, True))
            else:
                part = min(1.0, max(0.0, age / Ways.TAIL))
                chain.append((x, y, z, body + (end - body) * part, Comets.BRIGHT * (1.0 - part) ** Comets.FADE, level, False))
        found.append(chain)
    return found


class Comets(_Picture):
    """The objects on their way (scene.moving()), as comets: a bright head where each is, its colour telling how
    loud it is, and a tail along where it went in the last Ways.TAIL seconds, thinner and fainter the older it is.
    Those that stay where they are, and the bass, are not shown; when nothing moves, nothing is.

    Each look at it (Ways), and the head, is a spot: along the tail, one every so many pixels, so that it is one
    line. A spot of the tail is a round of one brightness (1 to LEVELS), one in GLOWS in a wider, fainter glow;
    the head is a bright round in a soft glow. All the glows are drawn first, then all the rounds, each over
    those before: the tail grows brighter toward the head, so the brighter one shows where two meet, with no
    beads along it (the PNG has a palette, no light that adds up). Kodi's zoom softens their edges.
    """

    STEPS = 25  # colours
    COLD, HOT = SILENT_DB, -7.0  # dB of the first and of the last
    LIT, LEAST = 30.0, 0.35  # dB above the first from which on it is as opaque as its colour, and the least then
    LEVELS = 9  # of how bright a pixel is
    WHITE = 0.55  # how white the brightest is
    HEAD, CORE, GLOW = 0.085, 0.3, 0.45  # the head's glow, of the room's width; its bright core, of that; the glow
    BODY = (0.024, 0.007)  # how wide the tail is at the head, and at its end, of the room's width
    HALO, HAZE = 2.0, 0.3  # the glow round the young part of the tail: so many times as wide, as bright
    HAZY, GLOWS = 5, 2  # of the spots at least so bright, one in so many has it
    BRIGHT, FADE = 0.9, 1.1  # how bright the tail is at the head, of the head; and how fast that fades along it
    BREAK = 0.25  # a step longer than this between two looks: no tail beyond
    GAP, CLOSEST = 1.0, 2.0  # how far apart two spots of a tail are: of the smaller one's size, but so many pixels
    CUBE = 0.075  # what is at ear height is that high, see scene.lifted(), as heat.Dots
    TAIL, GLOWING, HEAD_SPOT = 0, 1, 2  # the kinds of spots: of the tail, with its glow or not; the head
    DOT = 1  # pixels of the panel that one of its picture is wide: Kodi stretches it, a soft light needs no more

    def __init__(self, path, colours="green", room=None):
        self._room = room  # the sound is shown where the film has it: the comets are the objects themselves
        left, top, wide, high = where("dots", path)  # Kodi stretches the picture over it
        self._about = {"left": left, "top": top, "wide": math.ceil(wide / self.DOT), "high": math.ceil(high / self.DOT)}
        self._across, self._down = self._about["wide"] / wide, self._about["high"] / high  # in a panel pixel
        self._row, self._size = self._about["wide"] + 1, (self._about["wide"] + 1) * self._about["high"]
        self._paint(colours)
        self.restart()
        # Of each colour: the number in the palette of each brightness.
        self._inks = [bytes(1 + (k - 1) * self.STEPS + colour if 1 <= k <= self.LEVELS else 0 for k in range(256))
                      for colour in range(self.STEPS)]
        self._made = {}  # the rows of each spot drawn so far: how bright each pixel is
        self._inked = {}  # and of each colour: its numbers in the palette
        self._seen = {}  # (x, y in the picture, its pixels for a size of the room's width, colour) of each look
        self._band = (0, self._size)

    def _palette(self):
        yield 0.0, (0, 0, 0)
        for k in range(1, self.LEVELS + 1):
            bright = k / self.LEVELS
            white = self.WHITE * max(0.0, (bright - 0.6) / 0.4) ** 1.5
            for step in range(self.STEPS):
                level = self.COLD + (self.HOT - self.COLD) * step / (self.STEPS - 1)
                seen = self.LEAST + (1.0 - self.LEAST) * min(1.0, (level - self.COLD) / self.LIT)
                yield seen * min(1.0, 1.15 * bright), [each + (255 - each) * white for each in self._look(level)[1]]

    def restart(self):
        self._ways = Ways()
        self._drawn = self._scene = None

    def at(self, scene, when):
        if not scene.complete():
            return None
        if scene is not self._scene:  # another film, or the same after a seek (painter.py): their ways start anew
            self._ways, self._scene = Ways(), scene
        heads, _ = self._ways.follow(scene, when)
        stamps = self.stamps(self._ways.kept, heads, when)
        if stamps != self._drawn:
            dots, top, bottom = bytearray(self._size), self._about["high"], 0
            for rounds in (False, True):
                top, bottom = self._draw(dots, stamps, rounds, top, bottom)
            self._band = (self._row * top, self._row * bottom) if top < bottom else (0, 0)
            self._drawn, self._last = stamps, self._png(dots)
        return self._last

    def _png(self, dots):
        """As _packed() would, but only the rows drawn on are packed: the rest is nothing (and less memory to set
        up, as it takes as long as packing those)."""
        first, end = self._band
        band, after = memoryview(dots)[first:end], self._size - end
        packer = zlib.compressobj(1, zlib.DEFLATED, -15, 1)
        middle = packer.compress(band) + packer.flush(zlib.Z_FULL_FLUSH)
        check = zlib.adler32(bytes(after), zlib.adler32(band, zlib.adler32(bytes(first))))
        packed = b"\x78\x01" + _blank(first) + middle + _blank(after) + b"\x03\x00" + struct.pack(">I", check)
        return self._begin + _chunk(b"IDAT", packed) + _chunk(b"IEND", b"")

    def stamps(self, kept, heads, when):
        """[(kind, x, y in half pixels of the picture, size in half pixels, how bright, colour)] of the spots to
        draw, in order: of each object its tail from its oldest look on, then its head."""
        made, rate, tail, gap, closest = [], Ways.RATE, Ways.TAIL, self.GAP, self.CLOSEST
        head, levels, (body, end), lit, fade = self.HEAD, self.LEVELS, self.BODY, self.LEVELS * self.BRIGHT, self.FADE
        seen, far_off, hazy, glows = self._seen, self.BREAK * self.BREAK, self.HAZY, self.GLOWS
        spot, glowing = self.TAIL, self.GLOWING
        for index in sorted(set(kept) | set(heads)):
            way = [(when - look[0] / rate, look[1:]) for look in kept.get(index, ())]
            if index in heads:
                way.append((None, heads[index]))
            first = len(way) - 1
            while first > 0:
                (x, y, z, _), (a, b, c, _) = way[first - 1][1], way[first][1]
                if (x - a) * (x - a) + (y - b) * (y - b) + (z - c) * (z - c) > far_off:
                    break
                first -= 1
            points = []
            for age, look in way[first:]:
                across, down, size, colour = seen.get(look) or self._see(look)
                if age is None:
                    points.append((across, down, head * size, levels, colour))
                else:
                    part = age / tail if age < tail else 1.0
                    points.append((across, down, (body + (end - body) * part) * size, lit * (1.0 - part) ** fade, colour))
            last, count = None, 0
            spots = points[:1] if len(points) > 1 else ()
            for x, y, size, bright, colour in spots:  # the first one, then those along the way
                one = (round(2.0 * x), round(2.0 * y), max(1, round(2.0 * size)), round(bright), round(colour))
                if one[3] >= 1:
                    made.append((spot, *one))
                    last = one
            gone = 0.0  # pixels along the tail since the last spot
            x, y, size, bright, colour = points[0]
            for a, b, wide, light, hue in points[1:]:
                far = math.sqrt((a - x) * (a - x) + (b - y) * (b - y))
                if far > 0.0:
                    step = max(closest, gap * min(size, wide))
                    along = max(0.0, step - gone)
                    while along < far:
                        part = along / far
                        one = (round(2.0 * (x + (a - x) * part)), round(2.0 * (y + (b - y) * part)),
                               max(1, round(2.0 * (size + (wide - size) * part))),
                               round(bright + (light - bright) * part), round(colour + (hue - colour) * part))
                        if one[3] >= 1 and one != last:
                            if one[3] >= hazy:
                                made.append((glowing if count % glows == 0 else spot, *one))
                                count += 1
                            else:
                                made.append((spot, *one))
                            last = one
                        along += step
                    gone = far - (along - step)
                x, y, size, bright, colour = a, b, wide, light, hue
            if way[-1][0] is None:  # the head: on whole pixels, as wide as an even number of them (fewer to make)
                made.append((self.HEAD_SPOT, 2 * round(x), 2 * round(y), 4 * max(1, round(size / 2.0)), levels,
                             round(colour)))
                continue
            one = (round(2.0 * x), round(2.0 * y), max(1, round(2.0 * size)), round(bright), round(colour))
            if one[3] >= 1 and one != last:  # where the tail ends
                made.append((glowing if one[3] >= hazy else spot, *one))
        return made

    def _see(self, look):
        """(x, y in pixels of the picture, its pixels for a size of the room's width, colour) of a look."""
        import scene

        if len(self._seen) > 8192:
            self._seen.clear()
        x, y, z, level = look
        across, down, near = scene.project(*lifted(x, y, z, self.CUBE))
        found = self._seen[look] = (
            (across - self._about["left"]) * self._across, (down - self._about["top"]) * self._down,
            scene._FOCAL_MADE / scene._DISTANCE * near * self._across,
            min(self.STEPS - 1, max(0, round((level - self.COLD) * (self.STEPS - 1) / (self.HOT - self.COLD)))))
        return found

    def _rows(self, key):
        """(how far it reaches, [(row, from where in it, its pixels: how bright each is)]) of a spot that large, in
        half pixels, half a pixel to the right and down or not (key: kind, size, how bright, those, `rounds`): its
        round (`rounds`), else its glow. A round, and the glow of the tail, is the same brightness all over."""
        found = self._made.get(key)
        if found is not None:
            return found
        if len(self._made) > 4096:
            self._made.clear()
        kind, size, bright, half_x, half_y, rounds = key
        radius, rows = size / 2.0, []
        if kind == self.HEAD_SPOT and not rounds:  # a soft glow: bright · GLOW · (1 - d² / radius²)², rounded
            reach, most = math.ceil(radius), bright * self.GLOW
            # Within each of these (d² less than it), so bright at least: rings, one inside the other.
            edges = [radius * radius * (1.0 - math.sqrt((level - 0.5) / most)) for level in range(1, math.floor(most + 0.5) + 1)]
            for down in range(-reach, reach + 1):
                dy, spans = down + 0.5, []
                for edge in edges:
                    if dy * dy >= edge:
                        break
                    half = math.sqrt(edge - dy * dy)
                    spans.append((math.floor(-0.5 - half) + 1, math.ceil(-0.5 + half) - 1))
                if spans and spans[0][0] <= spans[0][1]:
                    first, last = spans[0]
                    pixels = bytearray(last - first + 1)
                    for level, (a, b) in enumerate(spans, 1):
                        if a <= b:
                            pixels[a - first : b - first + 1] = bytes((level,)) * (b - a + 1)
                    rows.append((down + reach, first + reach, bytes(pixels)))
        elif rounds or kind == self.GLOWING:
            if rounds:
                inner = radius * self.CORE if kind == self.HEAD_SPOT else max(0.75, radius)
            else:
                inner, bright = radius * self.HALO, max(1, round(bright * self.HAZE))
            reach = math.ceil(inner)
            for down in range(-reach, reach + 1):
                dy = down + 0.5 - half_y / 2.0
                if dy * dy < inner * inner:  # the pixels whose middle is within: dx * dx + dy * dy < inner²
                    half = math.sqrt(inner * inner - dy * dy)
                    first = math.floor(half_x / 2.0 - 0.5 - half) + 1
                    last = math.ceil(half_x / 2.0 - 0.5 + half) - 1
                    if first <= last:
                        rows.append((down + reach, first + reach, bytes((bright,)) * (last - first + 1)))
        else:
            reach = 0
        found = self._made[key] = (reach, rows)
        return found

    def _ink(self, key):
        """(how far it reaches, [(where from its first pixel, up to where, its numbers in the palette)], [(row,
        from where in it, those numbers)]) of a spot's round or glow in a colour."""
        if len(self._inked) > 8192:
            self._inked.clear()
        *shape, colour = key
        reach, rows = self._rows(tuple(shape))
        ink, row = self._inks[colour], self._row
        rows = [(down, at, pixels.translate(ink)) for down, at, pixels in rows]
        found = self._inked[key] = (reach, [(row * down + at, row * down + at + len(pixels), pixels)
                                            for down, at, pixels in rows], rows)
        return found

    def _draw(self, dots, stamps, rounds, top, bottom):
        """Draw their rounds (`rounds`), else their glows; (top, bottom): the rows drawn on so far, and now."""
        wide, high, row, inked, tail = self._about["wide"], self._about["high"], self._row, self._inked, self.TAIL
        for kind, x, y, size, bright, colour in stamps:
            if kind == tail and not rounds:
                continue
            key = (kind, size, bright, x & 1, y & 1, rounds, colour)
            reach, rows, edges = inked.get(key) or self._ink(key)
            left, up = (x >> 1) - reach, (y >> 1) - reach
            if left >= 0 and up >= 0 and left + 2 * reach < wide and up + 2 * reach < high:
                start = row * up + 1 + left
                for first, end, pixels in rows:
                    dots[start + first : start + end] = pixels
                if up < top:
                    top = up
                if up + 2 * reach >= bottom:
                    bottom = up + 2 * reach + 1
                continue
            for down, at, pixels in edges:  # at the picture's edge: only what is within
                if 0 <= up + down < high:
                    first, end = max(0, -(left + at)), min(len(pixels), wide - (left + at))
                    if first < end:
                        start = row * (up + down) + 1 + left + at + first
                        dots[start : start + end - first] = pixels[first:end]
                        top, bottom = min(top, up + down), max(bottom, up + down + 1)
        return top, bottom


def maker(look, media, colours, room):
    """(What makes the pictures of that map, the speakers it shares the sound out among), for painter.py
    and for the live preview (showcase.py). `room`: the listener's speakers as the settings keep them
    (scene.Layout.kept()), to show the sound as they play it; None for the original mix, in
    today's room (the setting heat_original). The tables are those of the room drawn (scene.use_room())."""
    import scene

    layout = scene.Layout.read(*room).for_heat() if room else scene.Mix()
    room = layout if room else None
    table = lambda name: os.path.join(media, scene.room_file(media, name))  # noqa: E731
    if look == "fog":
        from fog import Fog

        return Fog(table("heat_fog.bin"), colours, room), layout
    kind = {"sheet": Sheet, "balls": Balls, "dots": Comets}[look]  # "dots": the setting's name from before the comets
    return kind(table("heat_%s.bin" % look), colours, room=room), layout
