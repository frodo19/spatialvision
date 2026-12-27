"""Put aside what Kodi reads of a streamed film as soon as it is there.

Its buffer is of 20 MB, and a fast line renews all of it within a fifth of a second while Kodi fills its queues, as it does
after a seek or once another audio track is chosen. Who tells the sound apart shares its process with all that is done with
that sound, and is held up for longer than this at times: what was overwritten meanwhile was a hole. So a process of its own
does nothing but copy what is new to memory both of them have, in large pieces, and it is gone through from there, after.
"""

import collections
import heapq
import mmap
import os
import select
import struct
import time

from tapread import Overtaken

PIECE = 2 << 20  # bytes a piece is of at most
PIECES = 64  # put aside at most: what comes then waits in Kodi's buffer, as long as it is there
SOME = 16  # the same while the box has no memory to spare
BACK = 2 << 20  # bytes kept behind what was last asked for: a reader goes back to where something begins
EVERY = 0.015  # seconds between two looks
FIRST = 0.5  # seconds a buffer just found is waited for

# What the copying process is told: BUFFER, a number for it, where it is (0: none any more); FREE, which piece, 0.
TOLD = struct.Struct("<cIq")
BUFFER, FREE = b"B", b"F"
# And what it says: which of these, the number of the buffer, from where in the file, up to where, which piece.
SAID = struct.Struct("<cIqqi")
ANEW, LOW, COPIED, GONE = b"A", b"L", b"C", b"G"


class Copier:
    """What the copying process does with the buffer, `ring`: `say` is called with a SAID, `room` tells of memory to spare."""

    def __init__(self, ring, store, say, room):
        self._ring, self._store, self._say, self._room = ring, memoryview(store), say, room
        self.told(BUFFER, 0, 0)

    def told(self, kind, number, at):
        if kind == FREE:
            heapq.heappush(self._free, number)
            return
        self._ring.at, self._number = at or None, number
        self._free = list(range(PIECES))  # nobody reads what there was of another buffer
        self._piece, self._filled = None, 0  # the one being filled
        self._low = self._to = None  # from where on the buffer has the film, and up to where it is copied

    def _tell(self, kind, first=0, last=0, piece=-1):
        self._say(SAID.pack(kind, self._number, first, last, piece))

    def _start(self, place):
        if self._filled:  # it is given back by who reads it
            self._piece, self._filled = None, 0
        self._to = place
        self._tell(ANEW, place, place)

    def copy(self):
        """Put aside what is new."""
        ring = self._ring
        if ring.at is None:
            return
        part = ring.look()
        if not part:
            ring.at = None  # until told of another one, be it at the very same place
            self._tell(GONE)
            return
        low, high = part
        if self._to is None:
            self._start(low)
        elif not low <= self._to <= high:
            # A seek, or Kodi was quicker all the same: then what is first there is about to go, too.
            self._start(low + ring.size // 8 if self._to < low and high - low > ring.size // 2 else low)
        if low != self._low:
            self._low = low
            self._tell(LOW, low)
        while self._to < high and self._has_piece():
            size = min(PIECE - self._filled, high - self._to)
            at = self._piece * PIECE + self._filled
            copied = ring.into(self._store[at : at + size], self._to)
            now = ring.look()
            if not now or copied < size or now[1] < self._to + size:
                return  # it went back meanwhile: seen with the next look
            if now[0] > self._to:  # overwritten meanwhile
                high = now[1]
                self._start(min(high, now[0] + ring.size // 8))
                continue
            self._tell(COPIED, self._to, self._to + size, self._piece)
            self._filled += size
            self._to += size

    def _has_piece(self):
        if self._piece is None or self._filled == PIECE:
            if not self._free or PIECES - len(self._free) >= SOME and not self._room():
                return False
            self._piece, self._filled = heapq.heappop(self._free), 0
        return True


def _copy(copier, told):
    """That process: until who it copies for is gone."""
    try:
        os.setpriority(os.PRIO_PROCESS, 0, 0)  # it does little, but that at once
    except OSError:  # not allowed to
        pass
    os.set_blocking(told, False)
    while True:
        try:
            orders = os.read(told, TOLD.size * 256)
            if not orders:
                return
            for order in TOLD.iter_unpack(orders):
                copier.told(*order)
        except BlockingIOError:
            pass
        copier.copy()
        time.sleep(EVERY)


class Shelf:
    """Looks like the buffer, a tap.Ring, to who goes through it. For one thread, but for look() at another buffer."""

    _at, _number, _gone = None, 0, False  # the buffer in use, the number it was given, whether it is none any more
    _tell_to = _said_by = None  # pipes to and from the process that copies, if there is one

    def __init__(self, *what):
        self._store, self._heard = None, 0  # what it copies to, and of which buffer it last said something
        self._parts = collections.deque()  # [from where in the file, up to where, which piece], one after the other
        self._from = self._to = self._low = 0  # what they are of the file, and from where on it is in the buffer itself
        super().__init__(*what)

    def begin(self, ring, room):
        """Have a process copy, that looks at the buffer with `ring`. While there are no threads: it is a fork of this one."""
        self._store = mmap.mmap(-1, PIECES * PIECE)
        told, tell = os.pipe()
        said, say = os.pipe()
        if not os.fork():
            try:
                os.close(tell)
                os.close(said)
                nothing = os.open(os.devnull, os.O_RDWR)  # what goes in and out here is the other's
                os.dup2(nothing, 0)
                os.dup2(nothing, 1)
                _copy(Copier(ring, self._store, lambda what: os.write(say, what), room), told)
            finally:
                os._exit(0)
        os.close(told)
        os.close(say)
        os.set_blocking(said, False)
        self._tell_to, self._said_by = tell, said

    def close(self):
        self._alone()
        super().close()

    def _alone(self):
        """Go on without that process: looking at the buffer itself."""
        for each in (self._tell_to, self._said_by):
            if each is not None:
                os.close(each)
        self._tell_to = self._said_by = None
        self._parts.clear()
        self._from = self._to = 0

    def copied(self):
        return self._tell_to is not None

    def _tell(self, kind, number, at=0):
        try:
            os.write(self._tell_to, TOLD.pack(kind, number, at))
        except OSError:
            self._alone()

    def _news(self, wait=0.0):
        """What the other process said since, SAIDs one after the other."""
        if wait:
            select.select([self._said_by], [], [], wait)
        try:
            news = os.read(self._said_by, SAID.size * 512)
        except BlockingIOError:
            return b""
        if not news:
            self._alone()
        return news

    @property
    def at(self):
        return self._at

    @at.setter
    def at(self, place):
        if place == self._at and not self._gone:  # else Kodi may have put another one at the very same place
            return
        self._at, self._gone = place, False
        self._number += 1
        self._parts.clear()
        self._from = self._to = self._low = 0
        if self.copied():
            self._give_back(SOME, PIECES - SOME)
            self._tell(BUFFER, self._number, place or 0)

    def _give_back(self, piece, count=1):
        """The memory of pieces that are needed only now and then."""
        if piece >= SOME and hasattr(mmap, "MADV_REMOVE"):
            try:
                self._store.madvise(mmap.MADV_REMOVE, piece * PIECE, count * PIECE)
            except OSError:
                pass

    def _free(self):
        piece = self._parts.popleft()[2]
        self._give_back(piece)
        self._tell(FREE, piece)

    def _hear(self, wait=0.0):
        for kind, number, first, last, piece in SAID.iter_unpack(self._news(wait)):
            if number != self._number:
                continue  # of a buffer no more in use: its pieces are free by now
            self._heard = number
            if kind == COPIED:
                if self._parts and self._parts[-1][2] == piece:
                    self._parts[-1][1] = last
                else:
                    self._parts.append([first, last, piece])
                self._to = last
            elif kind == LOW:
                self._low = first
            elif kind == ANEW:
                while self._parts and self.copied():
                    self._free()
                self._from = self._to = first
            elif kind == GONE:
                self._gone = True

    def look(self, at=None):
        """(from, up to), as tap.Ring.look(): of what is put aside, and what is still there before it."""
        if at in (None, self._at) and self.copied():
            self._hear()
            end = time.monotonic() + FIRST
            while self._heard != self._number and self.copied() and time.monotonic() < end:
                self._hear(FIRST / 10)
            if self.copied():
                return None if self._gone or self._heard != self._number else (min(self._from, self._low), self._to)
        return super().look(at)

    def data(self, position, count):
        if self._from <= position < self._to:
            while len(self._parts) > 1 and self._parts[0][1] <= position - BACK:
                self._free()
                if not self.copied():
                    raise Overtaken
                self._from = self._parts[0][0]
            end, found = min(position + count, self._to), []
            for first, last, piece in self._parts:
                if first >= end:
                    break
                if last > position:
                    at = piece * PIECE - first
                    found.append(self._store[at + max(first, position) : at + min(last, end)])
            return found[0] if len(found) == 1 else b"".join(found)
        found, there = self.left(position, count)
        if not there or there[0] > position:
            raise Overtaken
        return found

    def left(self, position, count):
        """As tap.Ring.left(): of the buffer itself, not of what is put aside."""
        return super().data(position, count) if super().look() else b"", super().look()
