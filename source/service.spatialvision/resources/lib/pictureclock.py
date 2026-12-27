"""When each picture of the analysis is given to Kodi, so that they go on over the video as the video's own do.

Kodi takes a change from an add-on once for each picture its interface draws, for a few milliseconds: one given just
too late waits for the next time, and then two come at once. So each is shown a fixed time (Clock.delay) after its
picture of the video was: long enough for nearly all of them to be ready, and such that each is asked for halfway
between two of these moments.
"""

import cmath
import collections
import math
import re

MODE = "/sys/class/display/mode"  # as "2160p24hz"


def frame(path=MODE):
    """Seconds between two pictures of the display, None if the box does not tell."""
    try:
        with open(path) as file:
            told = re.search(r"([\d.]+)hz", file.read())
        return 1 / float(told.group(1))
    except (OSError, AttributeError, ValueError, ZeroDivisionError):
        return None


class Clock:
    KEPT, EACH = 72, 12  # pictures it goes by, and between two looks at them
    LATE = 0.04  # parts of them that may not be ready in time
    MOST = 0.2  # seconds of delay, at most
    FIRST = 6  # pictures that tell nothing: the windows were being made meanwhile

    def __init__(self, frame=None):
        self.frame, self.delay = frame, 0.1
        self._ready = collections.deque(maxlen=self.KEPT)  # how long after its picture of the video each was there
        self._taken = collections.deque(maxlen=self.KEPT)  # and Kodi took it
        self._new, self._first = 0, self.FIRST

    def ready(self, after):
        if self._first:
            self._first -= 1
            return
        self._ready.append(after)
        self._new += 1

    def taken(self, after):
        if not self._first:
            self._taken.append(after)

    def settle(self):
        """The delay, looked at again now and then."""
        if self._new < self.EACH:
            return self.delay
        self._new = 0
        ready = sorted(self._ready)
        need = min(self.MOST, ready[-1 - int(len(ready) * self.LATE)] + 0.004)
        best = self._between(need)
        # Another delay shows one picture twice, or none: only for one that is right for good.
        sooner = best < self.delay - 0.005 and len(ready) == self.KEPT
        if need > self.delay or sooner or self._off(best) > 0.2:
            self.delay = best
            if sooner:
                self._ready.clear()
        return self.delay

    def _phase(self):
        """When in the display's pictures Kodi takes them, from 0 to 1; None if they do not go with the video's."""
        if not self.frame or len(self._taken) < self.EACH:
            return None
        whole = sum(cmath.exp(2j * math.pi * after / self.frame) for after in self._taken) / len(self._taken)
        return cmath.phase(whole) / (2 * math.pi) % 1 if abs(whole) > 0.6 else None

    def _between(self, need):
        """The first delay after `need` that is halfway between two of those moments."""
        phase = self._phase()
        if phase is None:
            return need
        return need + ((phase - 0.5) * self.frame - need) % self.frame

    def _off(self, best):
        """How far the delay is from such a one, in the display's pictures."""
        return abs(((self.delay - best) / self.frame + 0.5) % 1 - 0.5) if self._phase() is not None else 0.0
