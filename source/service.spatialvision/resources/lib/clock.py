"""Kodi's playback time, made smooth.

Kodi renews the time it tells add-ons five times a second only. Taken as it
is, the objects would move in steps of 200 ms, and 100 ms late on average.
"""

HOLD = 0.35  # seconds without a new time after which playback is held: a pause
JUMP = 1.0  # seconds further than playback can have gone: a seek
SLIP = 0.1  # seconds by which the time told in a pause may differ from where it was stopped
OFF = 0.3  # seconds between the estimate and a new time that call for a fresh start


class FilmClock:
    def __init__(self):
        self._told = None  # the last time Kodi gave
        self._told_at = 0.0  # when it was first seen, on the caller's own clock
        self._asked_at = 0.0
        self._offset = 0.0  # film time minus the caller's clock
        self._still = None  # the film time it was paused at, while it is
        self._resumed = False  # and no new time given since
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
            self.held = paused
            return told, False
        if paused:
            return self._paused(told, at)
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

    def _paused(self, told, at):
        if self._still is None:
            self._still = min(at + self._offset, self._told + HOLD)
        sought = False
        if told != self._told:
            sought = abs(told - self._still) > OFF + SLIP
            if abs(told - self._still) > SLIP:
                self._still = told
        self._told, self._asked_at = told, at
        self.held = True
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
        self.held = False

    def update(self, told, at, paused=False):
        """Like FilmClock's."""
        new, sought = told != self._told, False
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
        self.held = paused or at - self._told_at > HOLD
        now = max(0.0, self._now(at) if self._still is None else self._still)
        self._leads.now = now
        return now, sought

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
