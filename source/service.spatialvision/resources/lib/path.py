"""An object's way through the room, as one smooth line.

Atmos keeps positions on a grid, 62 steps from wall to wall and 15 from the floor to the ceiling, so a glide comes as a
staircase: the slower it is, the longer each stair. The film is decoded ahead of the picture, so the steps to come are
known. On each axis, the moment of a step is when the object is halfway between two places of the grid: the line goes
through these points, at an even pace from one to the next, and comes to rest at the place itself once no step follows.
So it is never further than half a step from what the film says, but where it moves on by many at once.

The mean over a moment before and after now then rounds its corners off. A sudden move stays sudden, and happens when
it should; one put elsewhere is there at once.
"""

import bisect
import math

GRID = (2 / 62.0, 2 / 62.0, 1 / 15.0)  # the steps of each axis, in the room's units
HALF = 0.16  # seconds averaged on each side of now
NEAR = 0.06  # about as far as rounding a corner off may bring it from the line: 3 % of the room's width
EASE = 0.8  # seconds it takes for half a step, coming to rest or setting off: two steps further apart are two moves
SUDDEN = 0.12  # and at least for a long one
STEP = 0.07  # seconds between two positions up to which they make one steady move
BEFORE, AFTER, LOOK = 1.0, 0.2, 0.1  # seconds looked at around a film time, and between two looks
JUMP = 0.5  # a step longer than this is an object put elsewhere, not moving there


class _Line:
    """One axis of one stretch without a jump: straight from each of `times` to the next, still before and after."""

    def __init__(self, when, value, grid):
        self.times, self.values = [when], [value]
        self._grid, self._held, self._since = grid, value, when
        self._rests = False  # whether the last point is where it comes to rest, unless a step follows

    def turn(self, when, value):
        """The film has it there from then on."""
        step = value - self._held
        if not step:
            return
        times, values = self.times, self.values
        half = min(abs(step), self._grid) / 2
        there = value - math.copysign(half, step)
        far = abs(step) - half
        soon = max(SUDDEN, EASE * min(1.0, self._grid / 2 / far))
        long = when - self._since
        if self._rests:
            if long < soon + EASE:
                times.pop()
                values.pop()
                if long > soon and far > 1.6 * self._grid:  # it is not on its way yet
                    times.append(when - soon)
                    values.append(values[-1] + (self._held - values[-1]) * (long - soon) / EASE)
            elif long > soon + EASE:
                times.append(when - soon)
                values.append(self._held)
        elif long > soon:
            times.append(when - soon)
            values.append(self._held)
        times += when, when + EASE
        values += there, value
        self._held, self._since, self._rests = value, when, True

    def at(self, now):
        times, values = self.times, self.values
        after = bisect.bisect_right(times, now)
        if not after:
            return values[0]
        if after == len(times):
            return values[-1]
        start, value = times[after - 1], values[after - 1]
        return value + (values[after] - value) * (now - start) / (times[after] - start)

    def mean(self, start, end):
        times, values = self.times, self.values
        at = bisect.bisect_right(times, start)
        last = bisect.bisect_left(times, end)
        if at == last and (not at or at == len(times)):
            return values[0] if not at else values[-1]
        when, value, total = start, self.at(start), 0.0
        for k in range(at, last):
            total += (times[k] - when) * (value + values[k])
            when, value = times[k], values[k]
        return (total + (end - when) * (value + self.at(end))) / (2 * (end - start))

    def forget(self, before):
        done = min(bisect.bisect_right(self.times, before), len(self.times) - 1) - 1
        if done > 0:
            del self.times[:done], self.values[:done]


class Path:
    def __init__(self):
        self._times = []  # each position below holds from this film time on
        self._places = []
        self._jumped = []  # whether it was put there at once
        self._cut = False
        self._begins, self._lines = [], []  # from when on each stretch without a jump is, and its line on each axis

    def add(self, when, position):
        places = self._places
        jumped = self._cut or not places or math.dist(position, places[-1]) > JUMP
        self._cut = False
        self._times.append(when)
        places.append(position)
        self._jumped.append(jumped)
        if jumped:
            self._begins.append(when)
            self._lines.append([_Line(when, value, grid) for value, grid in zip(position, GRID)])
        else:
            for line, value in zip(self._lines[-1], position):
                line.turn(when, value)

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
        before -= HALF
        done = bisect.bisect_left(self._times, before) - 1
        if done > 0:
            del self._times[:done], self._places[:done], self._jumped[:done]
        done = bisect.bisect_left(self._begins, before) - 1
        if done > 0:
            del self._begins[:done], self._lines[:done]
        for line in self._lines[0] if self._lines else ():
            line.forget(before)

    def jumps(self, start, end):
        """The film times in between at which it is put elsewhere at once."""
        first = bisect.bisect_right(self._times, start)
        last = bisect.bisect_left(self._times, end)
        return [self._times[k] for k in range(first, last) if self._jumped[k]]

    def at(self, now):
        """The position at film time `now`, None before the first is known."""
        if not self._times or now < self._times[0]:
            return None
        begins = self._begins
        here = max(0, bisect.bisect_right(begins, now) - 1)
        lines = self._lines[here]
        # Never average across a jump; shrink both sides alike, so that the mean stays centred on now.
        half = min(HALF, now - begins[here]) if self._jumped[0] or here else HALF
        if here + 1 < len(begins):
            half = min(half, begins[here + 1] - now)
        exact = tuple(line.at(now) for line in lines)
        if half < 0.001:
            return exact
        mean = tuple(line.mean(now - half, now + half) for line in lines)
        off = math.dist(mean, exact)
        if off < 0.2 * NEAR:
            return mean
        keep = NEAR * math.tanh(off / NEAR) / off
        return tuple(e + (m - e) * keep for m, e in zip(mean, exact))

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
