"""Kodi's playback time, made smooth.

Kodi renews the time it tells add-ons five times a second only. Taken as it
is, the objects would move in steps of 200 ms, and 100 ms late on average.
"""

import collections

HOLD = 0.35  # seconds without a new time after which playback is held: a pause
JUMP = 1.0  # seconds further than playback can have gone: a seek
SLIP = 0.1  # seconds by which the time told in a pause may differ from where it was stopped
OFF = 0.3  # seconds between the estimate and a new time that call for a fresh start
# How a clock's `paused` may be told, besides True: the film goes on by a few pictures or back while it is held (steps.py), and
# each time told is right, however near the last; and it is on its way to another place: nothing told meanwhile means anything.
STEPPED, AWAY = 2, 3


class Display:
    """The film's time by the picture on the display, as the box's video chip tells it: Kodi tells it a sixth of a second
    late, about, and what is drawn over the film would come as late."""

    SHOWN = "/sys/class/tsync/pts_video"
    FAR = 0.6  # seconds it may be off Kodi's: further, it is of another count, as on some discs
    KEPT = 1.0  # seconds of looks it goes by: the one made just after a picture came is right, the others are late

    def __init__(self, path=SHOWN):
        self._looks, self._held = collections.deque(), False
        try:
            self._file = open(path)
        except OSError:
            self._file = None  # not on this box

    def read(self):
        """The time of the picture that is on the display, by the chip's own count, None if it is not told."""
        if self._file is None:
            return None
        try:
            self._file.seek(0)
            return int(self._file.read(40).strip(), 0) / 90000.0
        except (OSError, ValueError):
            return None

    def right(self, now, at, held, sought=False):
        """The film's time at `at`, `now` being what Kodi makes of it."""
        told = self.read()
        if told is None:
            return now
        if sought or held or self._held:
            self._looks.clear()
        self._held = held
        self._looks.append((at, told - at))
        while at - self._looks[0][0] > self.KEPT:
            self._looks.popleft()
        film = told if held else at + max(offset for _, offset in self._looks)
        return film if abs(film - now) < self.FAR else now


class Seen:
    """Such a clock, FilmClock or DiscClock, set right by the display: always, or only while the film is held (`still`), when the
    very picture that is there counts."""

    def __init__(self, clock, display, still=False):
        self._clock, self._display, self._still, self._now = clock, display, still, None

    @property
    def held(self):
        return self._clock.held

    def update(self, told, at, paused=False):
        now, sought = self._clock.update(told, at, paused)
        if paused == AWAY and self._now is not None:
            return self._now, False
        if self.held or not self._still:
            now = self._display.right(now, at, self.held, sought)
        self._now = now
        return now, sought


class Told:
    """What another process is told of such a clock, FilmClock or DiscClock: only what it does not know by itself."""

    EVERY, OFF = 1.0, 0.03  # seconds between two times told, and by how much it has to be off to be told at once
    HELD = 0.004  # the same while the film is held: one picture further is told

    def __init__(self, clock):
        self._clock, self._last, self._at = clock, None, 0.0

    @property
    def last(self):
        """What was told last, as news() has it."""
        return self._last

    def news(self, told, at, paused):
        """(the film's time, when that was, whether it is held), None if that is known already."""
        now, sought = self._clock.update(told, at, paused)
        held, last = self._clock.held, self._last
        if last and not sought and held == last[2] and at - self._at < self.EVERY:
            if abs(now - (last[0] if held else last[0] + at - last[1])) < (self.HELD if held else self.OFF):
                return None
        self._last, self._at = (now, at, held), at
        return self._last


class FilmClock:
    def __init__(self):
        self._told = None  # the last time Kodi gave
        self._told_at = 0.0  # when it was first seen, on the caller's own clock
        self._asked_at = 0.0
        self._offset = 0.0  # film time minus the caller's clock
        self._still = None  # the film time it was paused at, while it is
        self._resumed = False  # and no new time given since
        self._stepped = False  # whether the time told in this pause is right, however near the last
        self.held = False  # paused, or waiting for data

    def update(self, told, at, paused=False):
        """Take Kodi's time `told`, read at `at`; return (film time, sought).

        `paused` is what Kodi has signalled. Without that, a pause still shows
        by the time standing still, only later.
        """
        if self._told is None:
            self._told, self._told_at, self._asked_at = told, at, at
            self._offset = told - at
            self._still = told if paused else None
            self.held = bool(paused)
            return told, False
        if paused:
            return self._paused(told, at, paused)
        self._stepped = False
        if self._still is not None:  # goes on from where it stood
            self._offset = self._still - at
            self._told_at, self._still, self._resumed = at, None, True

        sought = False
        if told != self._told:
            moved = told - self._told
            sought = moved < -0.1 or moved > at - self._asked_at + HOLD + JUMP
            held = at - self._told_at > HOLD
            offset = told - at
            drift = offset - self._offset
            if sought or held or self._resumed or abs(drift) > OFF or drift > 0:
                # A new time is only ever seen late, by up to one look, so the
                # one seen soonest, which gives the largest offset, is right.
                self._offset = offset
            else:
                self._offset += 0.05 * drift
            self._told, self._told_at, self._resumed = told, at, False
        self._asked_at = at
        self.held = at - self._told_at > HOLD
        return min(at + self._offset, self._told + HOLD), sought

    def _paused(self, told, at, how):
        if self._still is None:
            self._still = min(at + self._offset, self._told + HOLD)
        self.held, sought = True, False
        if how == AWAY:
            self._asked_at, self._stepped = at, True
            return self._still, False
        if how == STEPPED:
            # Further on by some pictures, all goes on; at any before, it is as after a seek. The first one told is no step:
            # until then, where it stood was not known as well.
            moved = told - self._still
            sought = moved > JUMP or moved < (-0.001 if self._stepped else -OFF - SLIP)
            self._still, self._stepped = told, True
        elif told != self._told:
            sought = abs(told - self._still) > OFF + SLIP
            if abs(told - self._still) > SLIP:
                self._still = told
        self._told, self._asked_at = told, at
        return self._still, sought


class DiscClock:
    """The same for a Blu-ray, whose time Kodi tells ahead of the picture.

    By how much is known all along the disc (bluray.Leads), and changes every
    second. But it goes with what Kodi reads, some seconds ahead of the picture,
    and nothing tells how many, nor whether it reads the second video of Dolby
    Vision: what makes the times told agree best is taken.
    """

    BACK, FORTH = -1.0, 2.0  # seconds from the picture's time a told one may be, else it was a seek
    USUAL = 0.5  # seconds it is taken to be ahead while that is not known
    WINDOW = 8.0  # seconds of told times looked at together
    APART = 0.5  # seconds between two that are kept, unless they differ
    AGAIN = 0.5  # seconds between two such looks
    READ = [step * 0.25 for step in range(41)]  # seconds Kodi may be reading ahead

    def __init__(self, leads):
        self._leads = leads
        self._told = None
        self._told_at = 0.0
        self._offset = 0.0  # film time minus the caller's clock
        self._seen = []  # (when, told time minus the caller's clock), the recent ones
        self._read = 4.0  # seconds Kodi is taken to be reading ahead
        self._way = 0  # which of the leads are taken to be the right ones
        self._looked_at = 0.0
        self._still = None  # the film time it was paused at, while it is
        self._stepped = False  # as FilmClock's
        self.held = False

    def update(self, told, at, paused=False):
        """Like FilmClock's."""
        if self._told is not None and paused in (STEPPED, AWAY):
            return self._paused(told, at, paused)
        new, sought, self._stepped = told != self._told, False, False
        if self._told is None:
            self._begin(told, at, paused)
        elif paused and self._still is None:
            self._still = self._now(at)
        elif not paused and self._still is not None:  # goes on from where it stood
            self._offset, self._seen = self._still - at, []
            self._still, self._told_at, new = None, at, False
        if new and self._told is not None:
            now = self._now(at) if self._still is None else self._still
            if not self.BACK < told - now < self.FORTH:
                sought = True
                self._begin(told, at, paused)
            elif self._still is None:
                self._take(told - at, at)
        if new:
            self._told, self._told_at = told, at
        self.held = bool(paused) or at - self._told_at > HOLD
        now = max(0.0, self._now(at) if self._still is None else self._still)
        self._leads.now = now
        return now, sought

    def _paused(self, told, at, how):
        """As FilmClock's, by how far the time told went."""
        if self._still is None:
            self._still = self._now(at)
        self.held, sought = True, False
        if how == STEPPED:
            moved = told - self._told
            sought = moved > JUMP or moved < (-0.001 if self._stepped else -OFF - SLIP)
            self._still, self._told, self._told_at = max(0.0, self._still + moved), told, at
        self._stepped, self._leads.now = True, self._still
        return self._still, sought

    def _begin(self, told, at, paused):
        leads = self._leads.at(told)
        now = told - (leads[self._way] if leads else self.USUAL)
        self._offset, self._still = now - at, now if paused else None
        self._seen = [] if paused else [(at, told - at)]

    def _now(self, at):
        return min(at, self._told_at + HOLD) + self._offset

    def _take(self, offset, at):
        seen = self._seen
        if not seen or at - seen[-1][0] >= self.APART or abs(offset - seen[-1][1]) > 0.05:
            seen.append((at, offset))
        if at - self._looked_at < self.AGAIN:
            return
        self._looked_at = at
        self._seen = seen = [each for each in seen if at - each[0] < self.WINDOW]
        best = None
        for read in self.READ:
            leads = [self._leads.at(when + self._offset + read) for when, _ in seen]
            if None in leads:
                continue
            for way in (0, 1):
                right = sorted(offset - lead[way] for (_, offset), lead in zip(seen, leads))
                middle = right[len(right) // 2]
                # As good as another: what is nearest to the last choice is taken.
                apart = sum(abs(each - middle) for each in right) / len(right)
                apart += 0.002 * abs(read - self._read) + 0.005 * (way != self._way)
                if best is None or apart < best[0]:
                    best = apart, read, way, middle
        if best:
            _, self._read, self._way, self._offset = best
