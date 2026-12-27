"""What the readers of a streamed film share: going along with Kodi's buffer.

There is one for each kind of file, beside this one. All are tried, until one
finds that the film is of its kind.
"""

import time

WINDOW = 1 << 17  # bytes taken out of the buffer at once, at least


class Overtaken(Exception):
    """Kodi has put something else there meanwhile."""


class NotIt(Exception):
    """What is there is not what it was taken for."""


class Reader:
    """Follows the buffer, and puts aside what there is of sound in it.

    `_at` is how far it was gone through, None as long as it is not known where
    something begins. What a kind of file adds:

    - `_begin()` looks for such a place from `_searched` on, between `_low` and
      `_high`, and sets `_at` to it, or `_searched` to how far it got.
    - `_go_on()` passes what is all there from `_at` on, and moves `_at`.
    - `_lose()` also has to forget what does not hold anywhere else.
    - `lacks` names a part of the file that went by unseen if nothing can be told without it, one
      of tapmissed.PARTS, and `take()` is given it. Either may be for a moment only.
    """

    lacks = None
    window = WINDOW

    def __init__(self, ring, sound):
        self._ring, self._sound = ring, sound
        self._low = self._high = 0  # the part of the file that is there
        self._at = None  # how far it was gone through
        self._searched = 0  # how far a place to begin was looked for
        self._window = 0, b""
        self.moved = time.monotonic()  # when there last was something new
        self.missed = 0  # times Kodi was quicker
        self.found = False  # it is a film of this kind

    def forget(self):
        self._low = self._high = 0
        self._lose(0)

    def again(self, since=0):
        """Go through what is there once more, from that place in the file on: something put aside was dropped."""
        self._lose(max(self._low, since))

    def _lose(self, since):
        self._at, self._searched, self._window = None, since, (0, b"")

    def step(self):
        """Go through what is new; False when the buffer is gone."""
        part = self._ring.look()
        if part is None:
            return False
        low, high = part
        if high < self._high or low < self._low or low > self._high:
            self._lose(low)  # Kodi goes on somewhere else: a seek
            self._sound.cut(low)
        if high != self._high:
            self.moved = time.monotonic()
        self._low, self._high = part
        if self._at is not None and self._at < low:
            self._overtaken()
        try:
            if self._at is None:
                self._begin()
            if self._at is not None:
                self._go_on()
        except Overtaken:
            self._overtaken()
        except (IndexError, NotIt):
            self._lose((self._at or self._searched) + 1)
        return True

    def _overtaken(self):
        self.missed += 1
        self._lose(self._low + self._ring.size // 8)

    def _bytes(self, at, count):
        """Up to that many: fewer only where the buffer ends."""
        start, data = self._window
        count = min(count, self._high - at)
        if not start <= at <= at + count <= start + len(data):
            data = self._ring.data(at, min(max(count, self.window), self._high - at))
            now = self._ring.look()
            if now is None or now[0] > at or now[1] < at + len(data):  # the last: it went back meanwhile
                raise Overtaken
            self._window = start, data = at, data
        return data[at - start : at - start + count]

    def take(self, contents):
        raise NotImplementedError

    def _begin(self):
        raise NotImplementedError

    def _go_on(self):
        raise NotImplementedError
