"""An object's way through the room, as one smooth line.

Atmos keeps positions on a grid, 1/31 of the room apart, so a slow glide comes
as a staircase. The film is decoded ahead of the picture, so the steps to come
are known too: the mean over as much time after as before now turns the stairs
into a slope, without lagging behind the sound.

It also rounds off the corners of a quick move, so the result is held close to
what the film says: a sudden move stays sudden, and happens when it should.
"""

import bisect
import math

HALF = 0.16  # seconds averaged on each side of now
NEAR = 0.06  # at most this far from the film's own position: 3 % of the room's width
STEP = 0.07  # seconds between two positions up to which they make one steady move
BEFORE, AFTER, LOOK = 1.0, 0.2, 0.1  # seconds looked at around a film time, and between two looks
JUMP = 0.5  # a step longer than this is an object put elsewhere, not moving there


class Path:
    def __init__(self):
        self._times = []  # each position below holds from this film time on
        self._places = []
        self._jumped = []  # whether it was put there at once
        self._cut = False

    def add(self, when, position):
        places = self._places
        jumped = self._cut or not places or math.dist(position, places[-1]) > JUMP
        self._cut = False
        self._times.append(when)
        places.append(position)
        self._jumped.append(jumped)

    def cut(self):
        """Whatever comes next is another sound: no line from here to there."""
        self._cut = True

    def swings(self, whens):
        """How far it goes from where it was, around each of these film times, in order.

        That is from a second before it to a moment after. Being put elsewhere is not going there.
        """
        looks = []  # (film time, place, how often it was put elsewhere by then)
        for k in range(math.floor((whens[0] - BEFORE) / LOOK), math.ceil((whens[-1] + AFTER) / LOOK) + 1):
            at = bisect.bisect_right(self._times, k * LOOK) - 1
            if at >= 0:
                looks.append((k * LOOK, self._places[at], sum(self._jumped[1 : at + 1])))
        found = []
        for when in whens:
            most, first, put = 0.0, None, None
            for at, place, jumps in looks:
                if when - BEFORE <= at <= when + AFTER:
                    if jumps != put:
                        first, put = place, jumps
                    most = max(most, math.dist(first, place))
            found.append(most)
        return found

    def forget(self, before):
        """Drop what no time from `before` on depends on."""
        done = bisect.bisect_left(self._times, before - HALF) - 1
        if done > 0:
            del self._times[:done], self._places[:done], self._jumped[:done]

    def jumps(self, start, end):
        """The film times in between at which it is put elsewhere at once."""
        first = bisect.bisect_right(self._times, start)
        last = bisect.bisect_left(self._times, end)
        return [self._times[k] for k in range(first, last) if self._jumped[k]]

    def at(self, now):
        """The position at film time `now`, None before the first is known."""
        times, places = self._times, self._places
        here = bisect.bisect_right(times, now) - 1
        if here < 0:
            return None
        first = max(0, bisect.bisect_right(times, now - HALF) - 1)
        last = bisect.bisect_left(times, now + HALF)
        if last - first == 1:
            return places[here]

        # Never average across a jump; shrink both sides alike, so that the
        # mean stays centred on now.
        half = HALF
        for k in range(first, last):
            if self._jumped[k]:
                half = min(half, abs(now - times[k]))
        if half < 0.001:
            return places[here]

        start, end = now - half, now + half
        x = y = z = 0.0
        for k in range(first, last):
            since = times[k] if k > 0 and times[k] > start else start
            until = times[k + 1] if k + 1 < len(times) and times[k + 1] < end else end
            if until > since:
                weight = until - since
                px, py, pz = places[k]
                x, y, z = x + weight * px, y + weight * py, z + weight * pz
        mean = (x / (2 * half), y / (2 * half), z / (2 * half))

        told = self.told(now, here)
        off = math.dist(mean, told)
        if off <= NEAR:
            return mean
        keep = NEAR / off
        return tuple(t + (m - t) * keep for m, t in zip(mean, told))

    def told(self, now, here=None):
        """The film's own position, unsmoothed."""
        times, places = self._times, self._places
        if not times:
            return None
        if here is None:
            here = max(0, bisect.bisect_right(times, now) - 1)
        after = here + 1
        if after == len(times) or self._jumped[after] or times[after] - times[here] > STEP:
            return places[here]
        part = (now - times[here]) / (times[after] - times[here])
        return tuple(a + (b - a) * part for a, b in zip(places[here], places[after]))