"""Sounds that grow (« Taille des objets »): which of the film's points play one large sound together, and how far it reaches.

The films seen so far tell no size of their objects: a sound that grows is shared out among more and more points, each
playing the same, louder or quieter. So their levels rise and fall together, and nothing else's do for long. Over a moment
around each film time, two points are one sound if the difference between their levels hardly moves while the levels do.

What is told of it: the points that are in it, how much of its power each has, and how strong its halo is. Where it is and
how large follows from where these are (in_room(), on_dome()): the middle of them, and how far around it they are spread.

No Kodi import here, and no numpy: a box does this ten times a second, for some thousandths of a second each time.
"""

import collections
import functools
import math
import operator
from operator import mul

EVERY = 0.1  # seconds between two looks
SAMPLE = 0.05  # seconds between two of the levels looked at
SIDE = 12  # of them on each side of the moment
COUNT = 2 * SIDE + 1
NOW = 3  # and on each side for how loud it is at that moment
FLOOR = -65.0  # dB: what is quieter counts as that
HEARD = -50.0  # dB from which a point is looked at
SOME = 10  # levels above FLOOR there have to be
STEADY = 1.5  # dB: levels that move less than that tell nothing
APART, STAYS_APART = 1.7, 2.4  # dB the difference may move, to become one sound and to stay one
ALIKE, STAYS_ALIKE = 0.93, 0.85  # and how alike they have to be, 1 at most
LEAST = 3  # points: two may be a sound between two places, as in stereo
BELOW, STAYS_BELOW = 20.0, 26.0  # dB under its loudest one, at most: what is quieter is nothing of it one could hear
LASTS = 1.0  # seconds it has to last to be shown
PAUSE = 0.6  # seconds it may be silent, between two words
SOFT = 0.3  # seconds on each side over which it comes, goes and changes
WORDS, LITTLE = 1.0, 0.02  # and over which what is louder still counts, by that much: at the end of a word, where its last
# few points die away, it stays what the word was
HOLD = 0.4  # and over which its halo's light is steady
KEPT = 1.5  # seconds remembered
MOST = 8  # looks taken at once: where it begins, the film is known seconds ahead already

# At one film time: {object: how much of it is in the large sound, 0 to 1}, {object: its part of the sound's power}, how
# much of the large sound there is by now, 0 to 1, and the dB its halo is as strong as.
Large = collections.namedtuple("Large", "parts shares there level")


def _dot(a, b):
    return sum(map(mul, a, b))


@functools.lru_cache(maxsize=512)
def _curves(heard):
    """(which of the levels these are, a straight line and a bent one through that many), each 1 long and across the others:
    what a sound's slow course is made of. `heard`: a bit for each level."""
    kept = [k for k in range(COUNT) if heard >> k & 1]
    count, found = len(kept), []
    for line in ([float(k) for k in kept], [float(k * k) for k in kept]):
        mean = sum(line) / count
        line = [v - mean for v in line]
        for other in found:
            part = _dot(line, other)
            line = [v - part * o for v, o in zip(line, other)]
        long = math.sqrt(_dot(line, line))
        found.append([v / long for v in line])
    return (operator.itemgetter(*kept), *found)


class _Sound:
    """A point's levels around one moment, but for those left out: what is left of them beside their slow course."""

    __slots__ = ("rest", "slope", "bend", "own", "all")

    def __init__(self, levels, heard):
        pick, slope, bend = _curves(heard)
        levels = pick(levels)
        mean, self.slope, self.bend = sum(levels) / len(levels), _dot(levels, slope), _dot(levels, bend)
        self.rest = [v - mean - self.slope * s - self.bend * b for v, s, b in zip(levels, slope, bend)]
        self.own = _dot(self.rest, self.rest)
        self.all = self.own + self.slope ** 2 + self.bend ** 2


class _Moment:
    """The points heard around one moment: together() tells whether two of them are one sound then."""

    def __init__(self):
        self._levels, self._heard, self._sounds, self.loud = {}, {}, {}, {}

    def add(self, index, levels):
        most = max(levels[SIDE - NOW : SIDE + NOW + 1])
        if most > HEARD:
            heard = sum(1 << k for k, level in enumerate(levels) if level > FLOOR)
            if heard.bit_count() >= SOME:
                self.loud[index], self._levels[index], self._heard[index] = most, levels, heard

    def _sound(self, index, heard):
        found = self._sounds.get((index, heard))
        if found is None:
            found = self._sounds[index, heard] = _Sound(self._levels[index], heard)
        return found

    def together(self, a, b, were):
        """`were`: whether they were a moment ago. Only when both are heard counts, and not the silence between two words."""
        heard = self._heard[a] & self._heard[b]
        count = heard.bit_count()
        if count < SOME:
            return were
        a, b = self._sound(a, heard), self._sound(b, heard)
        rest = _dot(a.rest, b.rest)
        both = rest + a.slope * b.slope + a.bend * b.bend
        if a.all + b.all + 2.0 * both < 4.0 * count * STEADY ** 2:
            return were
        apart, alike = (STAYS_APART, STAYS_ALIKE) if were else (APART, ALIKE)
        return a.own + b.own - 2.0 * rest < count * apart ** 2 and both > alike * math.sqrt(a.all * b.all)


class Swell:
    """Follows a scene.Scene: at() for each picture, in order."""

    def __init__(self):
        self._levels = collections.defaultdict(lambda: collections.deque(maxlen=COUNT))  # by object
        self._sampled = None  # the last film time these are of, in SAMPLEs
        self._linked = set()  # the pairs that are one sound by now
        self._steps = collections.deque()  # [number, {object: power} or None, dB, whether it is shown]
        self._last = None  # the last step with one, while it may still go on
        self._asked = -1e9

    # ---- finding them
    def _sample(self, scene, until):
        """The levels up to that one of the SAMPLEs."""
        first = until - COUNT + 1 if self._sampled is None else max(self._sampled + 1, until - COUNT + 1)
        for index, told in scene._means.items():
            mine, at = self._levels[index], 0
            for k in range(first, until + 1):
                when = k * SAMPLE + 1e-6
                while at < len(told) and told[at][0] <= when:
                    at += 1
                mine.append(max(FLOOR, told[at - 1][1]) if at else FLOOR)
        self._sampled = until

    def _found(self, scene, when):
        """({object: power}, dB) of the large sound at that film time, None if there is none."""
        moment = _Moment()
        for index, levels in self._levels.items():
            if len(levels) == COUNT and scene._beds.get(index) is None:
                moment.add(index, list(levels))
        loud = moment.loud
        left, best, linked = sorted(loud, key=lambda index: -loud[index]), None, set()
        while len(left) >= LEAST:
            head = left.pop(0)
            own = [head]
            for index in list(left):
                pair = (min(head, index), max(head, index))
                were = pair in self._linked
                if loud[head] - loud[index] < (STAYS_BELOW if were else BELOW) and moment.together(head, index, were):
                    linked.add(pair)
                    own.append(index)
                    left.remove(index)
            # The channels alone are the room's speakers: at least one of its points is an object.
            if len(own) >= LEAST and any(not scene.stands_for(index, when) for index in own):
                powers = {index: 10.0 ** (loud[index] / 10.0) for index in own}
                worth = sum(powers.values())
                if self._last and self._goes_on(self._last[1], powers):
                    worth *= 100.0
                if best is None or worth > best[0]:
                    best = worth, powers, loud[head]
        self._linked = linked
        return best and best[1:]

    @staticmethod
    def _goes_on(before, now):
        """Whether these are the same sound: the points that had half of its power are still in it, or have half of it now."""
        both = before.keys() & now.keys()
        return sum(before[index] for index in both) * 2.0 >= sum(before.values()) or (
            sum(now[index] for index in both) * 2.0 >= sum(now.values()))

    def _follow(self, scene, when, until):
        """Look at each moment up to that film time, from `when` on at first."""
        number = self._steps[-1][0] + 1 if self._steps else int(max(scene._first, when) / EVERY)
        until = min(until, (number + MOST) * EVERY)
        while number * EVERY <= until:
            self._sample(scene, int(round(number * EVERY / SAMPLE)) + SIDE)
            found = self._found(scene, number * EVERY)
            step = [number, *(found or (None, -100.0)), False]
            self._steps.append(step)
            last = self._last
            if last and (number - last[0]) * EVERY > PAUSE + EVERY / 2:
                last = self._last = None
            if found:
                goes_on = last and self._goes_on(last[1], found[0])
                if goes_on:
                    for each in self._between(last[0], number):  # a pause between two words
                        each[1], each[3] = last[1], last[3]
                    self._began = min(self._began, last[0])
                else:
                    self._began = number
                step[3] = bool(goes_on and last[3])
                if not step[3] and (number - self._began + 1) * EVERY >= LASTS:
                    for each in self._between(self._began - 1, number + 1):
                        each[3] = each[1] is not None and each[0] * EVERY > self._asked + SOFT  # not what was told already
                self._last = step
            number += 1

    def _between(self, first, last):
        return [each for each in self._steps if first < each[0] < last]

    # ---- telling them
    def at(self, scene, when):
        """The Large sound at that film time, None if there is none. The film has to be known a little further."""
        if scene._first is None:
            return None
        self._follow(scene, when, min(scene.known - SIDE * SAMPLE - 0.02, max(when + LASTS + SOFT + HOLD, scene.known - 1.0)))
        self._asked = max(self._asked, when)
        steps = self._steps
        while steps and steps[0][0] * EVERY < when - KEPT:
            steps.popleft()
        parts, shares, there, whole, loud = collections.defaultdict(float), collections.defaultdict(float), 0.0, 0.0, 0.0
        for number, powers, _, shown in steps:
            weight = _hann(number * EVERY - when, SOFT)
            whole += weight
            if shown:
                there += weight
                weight += LITTLE * _hann(number * EVERY - when, WORDS)
                total = weight * sum(powers.values())
                loud += total
                for index, power in powers.items():
                    parts[index] += total
                    shares[index] += weight * power
        if there <= 0.0:
            return None
        there /= whole
        for index in [index for index in shares if scene.paths[index].at(when) is None]:
            del parts[index], shares[index]
        if not shares:
            return None
        near = [each for each in steps if abs(each[0] * EVERY - when) < SOFT + HOLD]
        total, level, weights = sum(shares.values()), 0.0, 0.0
        for number, _, _, _ in near:  # as loud as it gets around then: no flicker from one word to the next
            weight = _hann(number * EVERY - when, HOLD)
            if weight > 0.0:
                level += weight * max((each[2] for each in near if each[3] and abs(each[0] - number) * EVERY <= SOFT), default=-100.0)
                weights += weight
        return Large({index: there * part / loud for index, part in parts.items()},
                     {index: share / total for index, share in shares.items()}, there, level / weights)


def _hann(off, side):
    return 0.5 + 0.5 * math.cos(math.pi * off / side) if abs(off) < side else 0.0


# ---- the globe around it
GLOBE = "globe"  # in place of a picture's name, among what stage.py tells is drawn: what globe.py is then told
# It is round whatever the sound's shape, and its middle is the ball's, however near a wall that is: it may go through that one, by
# OVER at the most. The least it reaches is ROOM times the ball's size, so that this one is whole in it; the most, with points spread
# as far as WIDEST, half as much as the room is high; in between, as that to the power GROWS.
ROOM, WIDEST, GROWS, OVER = 0.95, 1.35, 1.2, 0.25
FAINT, FULL = 0.04, 0.3  # how far the points are spread where the globe begins to be seen, and where all of it is
LOUD = 0.8  # as light as a speaker that opaque, and all of it is seen
LOW, HIGH = 0.2, 0.8  # up to that height it has the colour of a ball at ear height, from that one on of one at the ceiling
# Its lines: the circles at these degrees above and below its middle, that one stronger; so many upright ones, evenly turned.
CIRCLES, UPRIGHT = (-50, -25, 0, 25, 50), 6


def spread(points, shares):
    """(the middle of these points, how far around it they are spread each way), each as much as its part of the sound."""
    middle = [sum(share * points[index][k] for index, share in shares.items()) for k in range(3)]
    return middle, [math.sqrt(sum(share * (points[index][k] - middle[k]) ** 2 for index, share in shares.items())) for k in range(3)]


def globe(off, size, most):
    """How far it reaches around a ball of that size, `most` at most."""
    least = ROOM * size
    return least + (most - least) * min(1.0, math.hypot(*off) / WIDEST) ** GROWS


def tone(high):
    """What is asked of scene.rgb() for a sound whose points are as high as that together: spread from the floor to the ceiling,
    it is no duller than the others."""
    return _eased((high - LOW) / (HIGH - LOW))


def _eased(part):
    part = min(1.0, max(0.0, part))
    return part * part * (3.0 - 2.0 * part)


def in_room(scene, large, when, cube, ball):
    """(where the one ball of a Large sound is in the room, as a scene's places, its globe's middle and how far it reaches, in the
    room's own units, how strong it is), with these cubes and a ball of that size in the room now drawn."""
    import scene as s

    middle, off = spread({index: scene.place(index, when) for index in large.shares}, large.shares)
    off = _drawn(off, cube)
    return (middle, *room_globe(middle, off, cube, ball), strength(off, large.there, s.heard(large.level)[0]))


def _drawn(off, cube):
    """How far points are spread in the scene, in the units of the room now drawn."""
    import scene as s

    rise = s.lifted(0.0, 0.0, 1.0, cube)[2] - s.lifted(0.0, 0.0, 0.0, cube)[2]  # what is as high as that is drawn less high
    return off[0], off[1] * s._DEPTH, off[2] * rise * s._HEIGHT


def room_globe(middle, off, cube, ball):
    """(its middle, how far it reaches) around what is at that place of the scene, `off` and these in the units of the room now drawn."""
    import scene as s

    units = 1.0, s._DEPTH, s._HEIGHT
    x, y, z = place = [a * b for a, b in zip(s.lifted(*middle, cube), units)]
    wide, deep, high = (a * b for a, b in zip(s.room_box(), units))
    size = ball * s._DISTANCE / s._FOCAL_MADE
    spare = min(wide - abs(x), deep - abs(y), z, high - z)  # as far as the nearest wall, the floor or the ceiling
    return place, max(ROOM * size, min(globe(off, size, high / 2.0), spare + OVER))


def farthest(cube, ball):
    """room_globe() of many, those that go the farthest out of the room now drawn among them: around sounds whose points are as far
    apart as they can be with such a middle, half of them against each wall."""
    steps = -1.0, -0.8, -0.6, -0.2, 0.2, 0.6, 0.8, 1.0
    return [room_globe((x, y, z), _drawn([math.sqrt(1.0 - x * x), math.sqrt(1.0 - y * y), math.sqrt(z * (1.0 - z))], cube), cube, ball)
            for x in steps for y in steps for z in (0.0, 0.25, 0.5, 0.9, 1.0) if max(abs(x), abs(y)) > 0.7 or z == 0.0]


def on_dome(scene, large, when):
    """The same around the head (dome.py): its place on the sphere, how high it is in the film's room, then as in_room()."""
    import dome
    import scene as s

    places = {index: scene.paths[index].at(when) for index in large.shares}
    middle, off = spread({index: dome.around(*place) for index, place in places.items()}, large.shares)
    # no wall to look after: the nearer the middle is to the sphere, the less far apart the points can be
    return (middle, sum(share * places[index][2] for index, share in large.shares.items()), middle,
            globe(off, dome.BALL * dome.DISTANCE / dome.FOCAL, 0.5), strength(off, large.there, s.heard(large.level)[0]))


def strength(off, there, light):
    """How strong the globe is drawn, 0 to 1: not at all around a sound at one place."""
    return _eased((math.hypot(*off) - FAINT) / (FULL - FAINT)) * there * min(1.0, light / LOUD)
