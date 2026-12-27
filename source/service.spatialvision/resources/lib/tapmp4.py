"""The sound of a streamed MP4: only its index tells the packets apart, and comes by just once.

Kodi reads the index first, at the file's start or at its end, and then goes on to the film.
So it is taken along piece by piece as it comes. Once it is whole, any packet is known by its
place in the file, wherever Kodi goes on.
"""

import heapq
import struct
import time
from array import array
from bisect import bisect_right
from itertools import accumulate
from operator import mul, sub

from mp4audio import FIRST_BOXES, _boxes, tracks_of
from tapread import NotIt, Reader

PIECE = 1 << 20  # bytes of the index taken at once, or looked through for it
MARGIN = 1 << 20  # bytes after those Kodi tells of that it may be writing to already
LARGEST = 1 << 28  # bytes: no index is anywhere near as long
KEPT = 64 << 20  # bytes of the film kept while its index is missing
LOOK = 0.05  # seconds of going through them after which the buffer is looked at again
SYNC = b"\x0b\x77"  # what every packet of these begins with
SYNCED = ("A_AC3", "A_EAC3")


def _numbers(table, kind="I", each=1, skip=4):
    """All that stands in a table, `each` in a row, behind its count."""
    numbers = array(kind)
    count, = struct.unpack_from(">I", table, skip)
    row = each * numbers.itemsize
    count = min(count, (len(table) - skip - 4) // row)
    numbers.frombytes(table[skip + 4 : skip + 4 + count * row])
    numbers.byteswap()
    return numbers


def _box(data):
    """(length, name, where its contents begin) of the box that begins there."""
    length, name = struct.unpack_from(">I4s", data)
    return (length, name, 8) if length != 1 else (struct.unpack_from(">Q", data, 8)[0], name, 16)


class Samples:
    """Where in the file the packets of one track are, and when each is due.

    A film has hundreds of thousands of them: what is kept are the index's own tables, and for
    those that are written as runs the sum of all before each run.
    """

    def __init__(self, track):
        tables = {name: contents[0] for name, contents in track._tables.items()}
        self.number, self.scale, self.delay = track.number, track.scale, track.delay
        self._same, self._count = struct.unpack_from(">II", tables[b"stsz"], 4)
        self._sizes = () if self._same else _numbers(tables[b"stsz"], skip=8)
        if b"co64" in tables:
            self._chunks = _numbers(tables[b"co64"], "Q")
        else:
            self._chunks = _numbers(tables[b"stco"])
        runs = _numbers(tables[b"stsc"], each=3)
        self._first, self._each = runs[::3], runs[1::3]  # chunk, from 1; packets in each
        chunks = map(sub, self._first[1:], self._first)
        self._before = array("Q", accumulate(map(mul, chunks, self._each), initial=0))
        times = _numbers(tables[b"stts"], each=2)
        counts, self._steps = times[:-2:2], times[1::2]
        self._since = array("Q", accumulate(counts, initial=0))
        self._ticks = array("Q", accumulate(map(mul, counts, self._steps), initial=0))

    def when(self, sample):
        """The time of that one, in seconds."""
        run = bisect_right(self._since, sample) - 1
        return (self._ticks[run] + (sample - self._since[run]) * self._steps[run]) / self.scale + self.delay

    def after(self, position):
        """Yield (place, size, time, number) of each packet from that place in the file on."""
        for chunk in range(max(1, bisect_right(self._chunks, position)), len(self._chunks) + 1):
            place = self._chunks[chunk - 1]
            run = bisect_right(self._first, chunk) - 1
            first = self._before[run] + (chunk - self._first[run]) * self._each[run]
            for sample in range(first, min(first + self._each[run], self._count)):
                size = self._same or self._sizes[sample]
                if place >= position:
                    yield place, size, self.when(sample), self.number
                place += size


class Mp4Reader(Reader):
    """Has `found` the film once it has its index."""

    samples, counts = Samples, staticmethod(lambda track: track.audio)  # how packets are known, and of which tracks

    def __init__(self, ring, sound):
        super().__init__(ring, sound)
        self._next_box = 0  # where the next of the file's own is; None if it has none
        self._index, self._length = bytearray(), 0  # what there is of the index, and of how much
        self._kept, self._kept_at = bytearray(), 0  # what came by without one, and its place
        self._tracks = {}  # number: its Samples
        self._unsure = set()  # those whose next packet tells whether the index is of this film
        self._usual = {}  # for a film in pieces, track: (time a packet takes, its size)
        self._packets, self._packet = iter(()), None  # those from `_at` on, and the first of them

    @property
    def lacks(self):
        """The index, unless Kodi is just reading it, or the film is no MP4 from its start on."""
        if self.found or self._next_box is None or self._high - self._low < 16:
            return None
        return None if self._at is not None and self._at <= self._high else "index"

    def take(self, contents):
        self._understand(memoryview(contents))

    def forget(self):
        # What there is of the index is kept: Kodi may just go on in another buffer. Only if
        # this one was left of another film, it would be the wrong one.
        super().forget()
        self._next_box, self._kept = self._next_box or 0, bytearray()
        self._doubt()

    def _doubt(self):
        self._unsure = {number for number, codec in self._sound.told or () if codec in SYNCED}

    def _begin(self):
        if self.found:
            self._pass_kept()
            at = max(self._searched, self._low)
            self._packets = self._from(at)
            self._packet = next(self._packets, None)
            self._at = at if self._packet or not self._usual else self._look_for(b"moof", b"mfhd")
        elif self._next_box is not None:
            if not self._low and not self._index:
                self._next_box = 0
            elif not self._next_box:
                self._pass_left()
            at = self._next_box + len(self._index)
            if self._low <= at <= self._high:
                self._at = at
            elif not at or not self._take_left():
                self._at = self._look_for(b"moov", b"mvhd")

    def _look_for(self, name, first):
        """The place of the next box of that name, which always begins with such another one."""
        at = max(self._searched, self._low)
        while at + 16 <= self._high:
            data = self._bytes(at, PIECE)
            found = data.find(first, 12)
            while found >= 0 and data[found - 8 : found - 4] != name:
                found = data.find(first, found + 1)
            if found >= 0:
                return at + found - 12
            if not self.found:
                self._keep(at, data)
            at += len(data) - 15
        self._searched = at
        return None

    def _go_on(self):
        while not self.found:
            if not self._pass_box():
                return
        if self._at is None:
            self._begin()
        while self._at is not None and self._pass_packets() and self._next_piece():
            pass

    # Before the index is there

    def _pass_box(self):
        """Pass one of the file's own, or take along the index; False when no more is there."""
        if not self._index:
            head = self._bytes(self._at, 16) if self._at < self._high else b""
            if len(head) < 16:
                return False
            self._length, name, _ = _box(head)
            self._next_box = self._at
            if not 8 <= self._length or not self._at and name not in FIRST_BOXES or (
                    name == b"moov" and self._length > LARGEST):
                self._next_box = None
                raise NotIt
            if name != b"moov":
                self._at = self._next_box = self._at + self._length
                if self._at > self._high:  # the film comes first
                    self._at = self._look_for(b"moov", b"mvhd")
                return self._at is not None
        missing = self._length - len(self._index)
        piece = self._bytes(self._at, min(PIECE, missing)) if self._at < self._high else b""
        self._index += piece
        self._at += len(piece)
        if len(piece) == missing:
            self._read_index()
        return bool(piece)

    # Kodi goes on elsewhere within milliseconds of having read what it needs. That still is in the
    # buffer then, until what is read next comes over it.

    def _pass_left(self):
        """Pass the file's first boxes, as far as they were there."""
        at, head = 0, self._left(0, 16)
        while len(head) == 16 and (at or head[4:8] in FIRST_BOXES) and head[4:8] != b"moov":
            length = _box(head)[0]
            if length < 8:
                return
            at += length
            head = self._left(at, 16)
        self._next_box = at

    def _take_left(self):
        """Get the index, or the rest of it; False when it is not there any more."""
        if not self._index:
            head = self._left(self._next_box, 16)
            if head[4:8] != b"moov" or head[12:] != b"mvhd":
                return False
            self._length = _box(head)[0]
        known = self._index[-64:]
        at = self._next_box + len(self._index) - len(known)
        rest = self._left(at, self._next_box + self._length - at)
        if rest and rest[: len(known)] == known:
            self._index += rest[len(known) :]
            self._read_index()
        return self.found

    def _left(self, at, count):
        """What the buffer last had of that part of the file, if nothing can have come over it."""
        data, now = self._ring.left(at, count) if count < self._ring.size else (b"", None)
        if not now:
            return b""
        low, high = now
        if at < low < at + count <= high:
            count = low - at  # the rest is there anyway
        ahead = (at - high) % self._ring.size  # of where Kodi writes
        return data if MARGIN <= ahead <= self._ring.size - (high - low) - count else b""

    def _keep(self, at, data):
        """For when the index is there after all: by then, Kodi may be half a minute ahead."""
        end = self._kept_at + len(self._kept)
        if not self._kept_at <= at <= end:
            self._kept, self._kept_at, end = bytearray(), at, at
        self._kept += data[end - at :]
        over = max(0, len(self._kept) - KEPT)
        del self._kept[:over]
        self._kept_at += over

    def _read_index(self):
        contents = memoryview(bytes(self._index))[_box(self._index)[2] :]
        if not self._understand(contents):
            self._index, self._next_box = bytearray(), None
            raise NotIt

    def _understand(self, contents):
        """Go by that index from now on; False if it is none."""
        try:
            told = [track for track in tracks_of(contents) if self.counts(track)]
            tracks = {t.number: self.samples(t) for t in told if b"stsz" in t._tables}
            mvex = _boxes(contents).get(b"mvex", [b""])[0]
            usual = [struct.unpack_from(">IIII", each, 4) for each in _boxes(mvex).get(b"trex", ())]
        except (IndexError, KeyError, OverflowError, struct.error):
            return False
        self._tracks, self._usual = tracks, {number: how for number, _, *how in usual}
        self._sound.told = [(track.number, track.codec) for track in told]
        self._index, self.found = bytearray(), True
        self._doubt()
        self._lose(self._low)
        return True

    def _from(self, at):
        """The packets of all tracks from that place in the file on."""
        return heapq.merge(*(each.after(at) for each in self._tracks.values()))

    # And after

    def _pass_kept(self):
        """Put aside what came by before there was an index.

        Not while a place before that is looked at, as packets have to come in their order: it
        may be just the index that is there, in another buffer than the film.
        """
        if not self._kept or self._kept_at > self._low:
            return
        looked = time.monotonic()
        try:
            for place, size, when, number in self._from(self._kept_at):
                if time.monotonic() - looked > LOOK:
                    self._keep_on()
                    looked = time.monotonic()
                start = place - self._kept_at
                if start + size > len(self._kept):
                    break
                if start >= 0 and self._sound.wants(number, size):
                    self._put(number, place, when, bytes(self._kept[start : start + size]))
        finally:
            self._kept = bytearray()

    def _keep_on(self):
        """Keep what came meanwhile, too: going through so much may take longer than it stays."""
        at, part = self._kept_at + len(self._kept), self._ring.look()
        if part and part[0] <= at < part[1]:
            self._low, self._high = part
            self._keep(at, self._bytes(at, self._high - at))

    def _put(self, number, place, when, packet):
        if number in self._unsure:
            self._unsure.discard(number)
            if packet[:2] != SYNC:  # the index was another film's
                self.found, self._next_box = False, 0
                raise NotIt
        self._sound.add(number, place, when, packet)

    def _pass_packets(self):
        """Pass those known; False when the next one is not all there yet."""
        while self._packet:
            self._at, size, when, number = self._packet
            if self._at + size > self._high:
                return False
            if self._sound.wants(number, size):
                self._put(number, self._at, when, self._bytes(self._at, size))
            self._packet = next(self._packets, None)
        return True

    def _next_piece(self):
        """Go on to the next piece of a film in pieces: each has an index of its own."""
        if not self._usual:
            self._at = self._high
            return False
        self._searched = max(self._searched, self._at)
        self._at = self._look_for(b"moof", b"mfhd")
        if self._at is None:
            return False
        length = _box(self._bytes(self._at, 16))[0]
        contents = self._bytes(self._at, length)
        if len(contents) < length:
            return False
        try:
            self._packets = iter(sorted(self._packets_in(contents[8:])))
        except (KeyError, StopIteration, struct.error) as err:
            raise NotIt from err
        self._packet = next(self._packets, None)
        self._searched = self._at + length
        return True

    def _packets_in(self, piece):
        """What Samples.after() gives, from a piece's own index."""
        found, end = [], self._at
        for fragment in _boxes(piece).get(b"traf", ()):
            boxes = _boxes(fragment)
            fields = _fields(boxes[b"tfhd"][0])
            flags, number = next(fields), next(fields)
            base = end  # right after the track before
            if flags & 1:
                base = next(fields) << 32 | next(fields)
            elif flags & 0x20000:
                base = self._at
            if flags & 2:
                next(fields)
            usual_step, usual_size = self._usual[number][:2]
            usual_step = next(fields) if flags & 8 else usual_step
            usual_size = next(fields) if flags & 0x10 else usual_size
            times, track = boxes[b"tfdt"][0], self._tracks.get(number)
            tick, = struct.unpack_from(">Q" if times[0] else ">I", times, 4)
            end = base
            for run in boxes.get(b"trun", ()):
                fields = _fields(run)
                flags, count = next(fields), next(fields)
                if flags & 1:
                    end = base + ((next(fields) ^ 1 << 31) - (1 << 31))  # may be negative
                if flags & 4:
                    next(fields)
                for _ in range(count):
                    step = next(fields) if flags & 0x100 else usual_step
                    size = next(fields) if flags & 0x200 else usual_size
                    if flags & 0x400:
                        next(fields)
                    later = (next(fields) ^ 1 << 31) - (1 << 31) if flags & 0x800 else 0  # shown than decoded: pictures
                    if track:
                        found.append((end, size, (tick + later) / track.scale + track.delay, number))
                    end += size
                    tick += step
        return found


def _fields(data):
    """The numbers in the box of a piece, one by one; the first one are its flags."""
    return iter(struct.unpack_from(">%dI" % (len(data) // 4), data))
