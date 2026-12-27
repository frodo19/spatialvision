"""The video of a transport stream (.ts, .m2ts), taken out of it as it is, for film.py: its pictures one after the other, each
as units that have their length before them.

A 4K Blu-ray has 65000 packets a second: none of them is looked at alone. One number for each of a whole chunk of them tells
what it is, those of the video are found in runs, and their headers are taken out of a whole picture at once. Only the few
that begin a piece of the stream, or do not hold as much as the others, are taken apart one by one.
"""

import bisect
import re
import struct

import hevc
from bluray import entry_points
from tsaudio import ENHANCEMENT, HEAD, PER_CHUNK, SYNC, WRAP, TsError, TsFile, _pes

KINDS = {0x1B: "avc", 0x24: "hevc"}  # the number a table gives a kind of video -> its name here
RATES = {1: hevc.RATES[0], 2: hevc.RATES[1], 3: hevc.RATES[2], 4: hevc.RATES[3], 6: hevc.RATES[7], 7: hevc.RATES[8]}  # a Blu-ray's numbers for them
NEAR = 0.006  # seconds by which the times a disc tells of its pictures may be off
CHUNK = 4096  # packets read at once
APART = 24  # pictures by which Dolby Vision's second layer, a stream of its own there, may come after the first
BACK = 48 << 20  # bytes looked through at most for a picture that needs no other, before a moment
PLAIN, FIRST, MORE, LOCKED = 1, 2, 4, 8  # of a packet of the video: it holds some; the first of a piece; not only that; scrambled
_HOW = bytes(0 if not x & 0x10 else PLAIN | FIRST | (MORE if x & 0x20 else 0) | (LOCKED if x & 0xC0 else 0) for x in range(256))
_PIDS = {}
_RUNS = re.compile(b"\x01+|[\x02-\x0f]")
_ALIGNED = {size: re.compile(b"(?s)G(?=%s)" % (b".{%d}G" % (size - 1) * 5)) for size in (188, 192)}
# What tells, at the beginning of a picture, that it may need no other: the headers, or its kind
_KEYS = {"avc": re.compile(b"\0\0\1[\x05\x25\x45\x65\x07\x27\x47\x67]"), "hevc": re.compile(b"\0\0\1[\x20\x22\x24\x26\x28\x2a\x40\x42]")}

# What each unit is to its picture, by its first byte: 1 begins another one if this one has some of itself already, 2 is some of
# the picture itself, and begins another if it is the first of its kind there; 0 goes with what is before it.
_ROLES = {
    "avc": bytes(2 if x & 31 in (1, 2, 5) else int(x & 31 in (6, 7, 8, 9, 14, 15, 16, 17, 18)) for x in range(256)),
    "hevc": bytes(2 if x >> 1 & 63 < 32 else int(x >> 1 & 63 in (32, 33, 34, 35, 39, 41, 42, 43, 44, 48, 49, 50, 51, 52, 53, 54, 55)) for x in range(256)),
}


def _marks(part, size, skip, pid):
    """What each packet is, one byte for each: 0 for those that are not the video's."""
    if pid not in _PIDS:
        _PIDS[pid] = (bytes(PLAIN | MORE | LOCKED | (FIRST if x & 0x40 else 0) if x & 0x9F == pid >> 8 else 0 for x in range(256)),
                      bytes(15 if x == pid & 255 else 0 for x in range(256)))
    high, low = _PIDS[pid]
    kinds = int.from_bytes(part[skip + 1 :: size].translate(high), "big") & int.from_bytes(part[skip + 2 :: size].translate(low), "big")
    return (kinds & int.from_bytes(part[skip + 3 :: size].translate(_HOW), "big")).to_bytes(len(part) // size, "big")


def _held(packet, how):
    return packet[5 + packet[4] :] if how & MORE else packet[4:]


class _File(TsFile):
    """A transport stream in a file."""

    _blind = False  # whether its pictures that need no other do not begin pieces of the stream: not to be found from outside

    def __init__(self, source):
        self.videos, self.second = [], None
        super().__init__(source)

    def _add(self, kind, pid, about):
        super()._add(kind, pid, about)
        if kind in KINDS and pid != ENHANCEMENT:
            self.videos.append((KINDS[kind], pid))
        elif kind in KINDS:
            self.second = pid

    def _begun(self, packet, count, kind, pid):
        """(packet, time, whether it may need no other) of each piece of a video that begins within some packets."""
        data, found = self._chunk(packet, count), []
        marks = _marks(data, self.size, self.skip, pid)
        for match in re.finditer(b"[\x03\x07]", marks):
            at = match.start()
            whole = data[at * self.size + self.skip : (at + 1) * self.size]
            held = _held(whole, marks[at])
            told = _pes(held)
            if told and told[0] is not None:
                when = told[0] + WRAP * round((self.start - told[0]) / WRAP)
                alone = marks[at] & MORE and whole[4] and whole[5] & 0x40  # said so by who put it there
                found.append((packet + at, when, bool(alone or _KEYS[kind].search(held, told[2]))))
        return found, len(marks) < count

    def before(self, kind, pid, wanted):
        """The packet from which to read what is shown at that time: that of the last picture before that may need no other, else
        one a little before that time."""
        since = at = self._look_up(pid, wanted)
        best = None
        for _ in range(BACK // (CHUNK * self.size)):  # a little further there may be a nearer one
            found, over = self._begun(at, CHUNK, kind, pid)
            for packet, when, alone in found:
                if when > wanted + 0.005:
                    over = True
                    break
                best = packet if alone else best
            if over:
                break
            at += CHUNK
        low, count, looked = since, CHUNK, 0
        while best is None and since > 0 and looked < BACK and not self._blind:
            count = min(count, since)
            since, looked = since - count, looked + count * self.size
            for packet, when, alone in self._begun(since, count, kind, pid)[0]:
                if alone and when <= wanted + 0.005:
                    best = packet
            count *= 2
        self._blind = best is None
        return low if best is None else best


class _Told(_File):
    """What the tables of a transport stream tell, from its first bytes alone."""

    def __init__(self, data, size, skip):
        self.size, self.skip = size, skip
        self.tracks, self._videos, self._kinds, self.videos, self.second = [], [], [], [], None
        self._streams(data)


class Assembler:
    """Puts together the pictures of a video out of a transport stream that comes in pieces, cut anywhere.

    Each is told as (when it is shown, its bytes): in seconds of the stream's own clock, going on past where that starts
    again, None for one that does not tell (Given._timed); and units that each have their length before them, on 4 bytes.
    """

    def __init__(self, kind=None, pid=None, near=None):
        """`kind`, "avc" or "hevc", and `pid`: which video, else the first that the stream's tables tell, both known from
        then on. `near`: a time close to the first ones, where one is known."""
        self.kind = self.pid = self.size = None
        self.skip, self._near = 0, near
        self._left, self._head = b"", b""  # what is less than a packet, and what came before the tables
        self._open, self._when = False, None  # whether a piece of the stream goes on, and its time
        self._pieces, self._plain = [], []  # what it holds, then whole packets of it, their headers still there
        self._number = self._last = 0  # of that piece, and of the one whose time was used
        self._tail = None  # a unit that may go on in the next piece, and that piece's (number, time)
        self._units, self._begun, self._stamp = [], False, None  # of the picture that goes on, whether it has some of itself, its time
        if kind:
            self._choose(kind, pid)

    def _choose(self, kind, pid):
        self.kind, self.pid, self._roles, self._mark = kind, pid, _ROLES[kind], 1 if kind == "avc" else 2

    def add(self, data):
        """The pictures that are whole with those bytes, the next ones of the stream."""
        data, at, done = self._left + data if self._left else data, 0, []
        if self.size is None:
            at = self._align(data, 0)
        while at is not None:
            count = (len(data) - at) // self.size
            if not count:
                break
            part = data[at : at + count * self.size]
            syncs = part[self.skip :: self.size]
            good = count if syncs.count(SYNC) == count else count - len(syncs.lstrip(b"G"))
            self._take(part if good == count else part[: good * self.size], done)
            at += good * self.size
            if good == count:
                break
            at = self._align(data, at + 1)  # some bytes of it are missing there
        if at is None:  # none looks like a packet yet
            at = max(0, len(data) - 6 * 192)
            self.size = None
        self._left = data[at:]
        return done

    def _align(self, data, since):
        """Where a packet begins from there on, None when that cannot be told yet."""
        found = []
        for size, pattern in _ALIGNED.items():
            skip = size - 188
            match = pattern.search(data, since + skip)
            if match:
                found.append((match.start() - skip, size, skip))
        if not found:
            return None
        at, self.size, self.skip = min(found)
        return at

    def _take(self, part, done):
        size, skip = self.size, self.skip
        if self.pid is None:
            self._head += part
            try:
                videos = _Told(self._head, size, skip).videos
            except TsError:
                if len(self._head) > HEAD:
                    raise
                return
            if not videos:
                raise hevc.Unknown("no HEVC nor H.264 video in it")
            self._choose(*videos[0])
            part, self._head = self._head, b""
        marks = _marks(part, size, skip, self.pid)
        for run in _RUNS.finditer(marks):
            at, end = run.span()
            how = marks[at]
            if how == PLAIN:
                if self._open:
                    self._plain.append(part[at * size : end * size])
                continue
            if how & LOCKED:
                raise hevc.Unknown("a protected stream")
            held = _held(part[at * size + skip : end * size], how)
            if how & FIRST:
                self._over(done)
                told = _pes(held)
                self._open = told is not None
                if told:
                    when, held = told[0], held[told[2] :]
                    if when is not None and self._near is not None:
                        when += WRAP * round((self._near - when) / WRAP)
                    self._when = when
                    self._near = self._near if when is None else when
            if self._open and held:
                self._bare()
                self._pieces.append(held)

    def _bare(self):
        """What the whole packets that wait hold, without their headers."""
        if self._plain:
            held, size = bytearray(b"".join(self._plain)), self.size
            for left in range(size, 184, -1):  # one byte of each at a time, all of them at once
                del held[::left]
            self._pieces.append(held)
            self._plain = []

    def _over(self, done):
        """A piece of the stream is over: its units, but for the last, which may go on in the next."""
        if not self._open:
            return
        self._bare()
        data, self._pieces, self._open = b"".join(self._pieces), [], False
        self._number += 1
        stamp, own, tail = (self._number, self._when), None, self._tail
        self._tail = None
        if tail:
            if data[:3] == b"\0\0\1" or data[:4] == b"\0\0\0\1":
                self._unit(*tail, done)
            else:  # it goes on
                data, own = b"\0\0\1" + tail[0] + data, tail[1]
        parts = data.split(b"\0\0\1")
        for part in parts[1:-1]:
            self._unit(part, own or stamp, done)
            own = None
        if len(parts) > 1:
            self._tail = parts[-1], own or stamp

    def _unit(self, unit, stamp, done):
        unit = unit.rstrip(b"\0")  # the zeros before the next one's mark
        if len(unit) < 2:
            return
        role = self._roles[unit[0]]
        if role and self.kind == "hevc" and (unit[0] & 1 or unit[1] >> 3):
            role = 0  # another layer's
        if role and self._begun and (role == 1 or len(unit) > self._mark and unit[self._mark] & 0x80):
            self._whole(done)
        if not self._units:
            self._stamp = None if stamp[0] == self._last else stamp[1]  # that of the first to begin in its piece
            self._last = stamp[0]
        self._units.append(unit)
        self._begun = self._begun or role == 2

    def _whole(self, done):
        if self._begun:
            done.append((self._stamp, b"".join([each for unit in self._units for each in (len(unit).to_bytes(4, "big"), unit)])))
        self._units, self._begun = [], False

    def rest(self):
        """The last ones: nothing comes any more."""
        done = []
        self._over(done)
        if self._tail:
            self._unit(*self._tail, done)
            self._tail = None
        self._whole(done)
        return done


# ---- where it is


def read(source, packet, size, kind, pid, near, second=None):
    """The pictures of a video from that packet of a file on, as Assembler tells them. `second`: the stream of Dolby Vision's
    second layer, if it is wanted: each picture has its own of it then, as in the files that have both in one."""
    whole, other = Assembler(kind, pid, near), Assembler(kind, second, near) if second else None
    first, beside = [], {}
    source.seek(packet * size)
    while True:
        data = source.read(CHUNK * size)
        if not other:
            if not data:
                break
            yield from whole.add(data)
            continue
        first += whole.add(data) if data else whole.rest()
        beside.update(other.add(data) if data else other.rest())
        while first and (first[0][0] in beside or len(first) > APART or not data):
            when, picture = first.pop(0)
            yield when, picture + _layer(beside.pop(when, b""))
        for when in list(beside)[: -2 * APART]:  # those whose first layer is not there
            del beside[when]
        if not data:
            return
    yield from whole.rest()


def _layer(data):
    """A picture of the second layer as units of the first one's: two more bytes before each, but for its instructions."""
    return b"".join([part for unit in hevc.split(data) for part in
                     ((len(unit).to_bytes(4, "big"), unit) if unit[0] >> 1 & 63 == hevc.TOLD else ((len(unit) + 2).to_bytes(4, "big"), b"\x7e\1", unit))])


class TsVideo:
    """The first video of a file, its time counted as Kodi does."""

    every = 0.0  # seconds between two pictures, which it does not tell
    both = False  # whether Dolby Vision's second layer is wanted too

    def __init__(self, source):
        self._file = file = _File(source)
        if not file.videos:
            raise hevc.Unknown("no HEVC nor H.264 video in it")
        self.kind, self._pid = file.videos[0]
        self.size = file.packets_in * file.size
        ends = file._time_from(max(0, file.packets_in - 4 * PER_CHUNK), self._pid)
        self.duration = max(0.0, ends[1] - file.start) if ends else 0.0

    def pictures(self, start):
        """(when, bytes) of each, see film.Given._pictures."""
        file, wanted = self._file, self._file.start + start
        packet = file.before(self.kind, self._pid, wanted) if start > 0 else 0
        for when, data in read(file.f, packet, file.size, self.kind, self._pid, wanted, self.both and file.second):
            yield None if when is None else when - file.start, data


class DiscVideo:
    """The video of a Blu-ray's playlist: some stretches of streams, one after the other."""

    both = False  # as TsVideo's

    def __init__(self, shelf, playlist):
        """`shelf`: the disc's files (bluray.Folder, udf.Image); `playlist`: a bluray.Playlist of it."""
        videos = [(KINDS[kind], pid, rate) for pid, kind, rate in playlist.videos if kind in KINDS and pid != ENHANCEMENT]
        if not videos:
            raise hevc.Unknown("no HEVC nor H.264 video in it")
        self.kind, self._pid, rate = videos[0]
        self._second = next((pid for pid, kind, _ in playlist.videos if pid == ENHANCEMENT and KINDS.get(kind) == "hevc"), None)
        self.every = float(1 / RATES[rate]) if rate in RATES else 0.0
        self._shelf, self._items, self._points = shelf, playlist.items, {}
        self.duration, self.size = playlist.seconds, 0
        for name, first, last, _ in self._items:
            points = [packet for when, packet in self._entries(name) if first - 0.01 <= when <= last]
            self.size += (points[-1] - points[0]) * 192 if len(points) > 9 else shelf.size(self._name(name))

    @staticmethod
    def _name(name):
        return "BDMV/STREAM/%s.m2ts" % name

    def _entries(self, name):
        """[(time, packet)] of the pictures that need no other, as the disc tells them; none if it does not."""
        if name not in self._points:
            try:
                self._points[name] = entry_points("BDMV/CLIPINF/%s.clpi" % name, self._shelf)
            except (OSError, IndexError, struct.error):
                self._points[name] = []
        return self._points[name]

    def pictures(self, start):
        """(when, bytes) of each, see film.Given._pictures."""
        begun = False
        for name, first, last, since in self._items:
            if since + last - first <= start:
                continue
            if begun:
                yield since, None  # what comes now does not go on from what came
            begun, wanted = True, first + max(0.0, start - since)
            with self._shelf.open(self._name(name)) as source:
                self._look_at(source)
                points = self._entries(name)
                number = bisect.bisect_right(points, (wanted + NEAR, 1 << 40)) - 1
                packet = points[max(0, number)][1] if points else _File(source).before(self.kind, self._pid, wanted) if wanted > first else 0
                for when, data in read(source, packet, 192, self.kind, self._pid, wanted, self.both and self._second):
                    if when is not None:
                        if when > last - 0.002:
                            break
                        if when < first - 0.002:  # it goes with one of before
                            continue
                        when += since - first
                    yield when, data

    @staticmethod
    def _look_at(source):
        """Refuse what is still locked: all but the beginning of each 32 packets is scrambled then."""
        some = source.read(32 * 192)
        if some[4::192].count(SYNC) < len(some) // 192:
            raise hevc.Unknown("a protected disc" if some[:1] and some[0] >> 6 else "a stream that cannot be read")
