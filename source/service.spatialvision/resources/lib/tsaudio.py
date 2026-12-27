"""Read one audio track out of a transport stream (.m2ts, .ts), with the calls of a MkvFile.

Such a file is a row of small packets of a fixed size, each with the number
(PID) of the stream it belongs to and no index: a moment is looked for by
halves. Video is most of it, so the wanted packets are picked out by searching
a whole chunk for their number at once, rather than one packet after another.
"""

import bisect
import re

SYNC = 0x47
TICKS = 90000.0  # of the stream's own clock, a second
WRAP = 2**33 / TICKS  # seconds after which it starts from 0 again: 26.5 hours, but at any moment of a recording
HEAD = 4 << 20  # bytes at the start in which all streams show up
PER_CHUNK = 2048  # packets read at once
BEFORE = 2048  # packets within which a piece of sound sent in several is whole
CLOSE = 0.8  # seconds before the wanted moment at which it is fine to start reading

PICTURE = 1001 / 24000.0  # seconds one is shown
ENHANCEMENT = 0x1015  # the second video of a Blu-ray in Dolby Vision, which Kodi leaves out
# The number a Blu-ray gives a kind of stream -> Matroska's name for it
KINDS = {
    0x80: "A_PCM", 0x81: "A_AC3", 0x82: "A_DTS", 0x83: "A_TRUEHD", 0x84: "A_EAC3",
    0x85: "A_DTS", 0x86: "A_DTS", 0xA1: "A_EAC3", 0xA2: "A_DTS",
    0x87: "A_EAC3", 0x8A: "A_DTS",  # these two elsewhere only
    0x03: "A_MPEG", 0x04: "A_MPEG", 0x0F: "A_AAC", 0x11: "A_AAC",
}
# Elsewhere than on a Blu-ray, some are private data that a descriptor tells apart.
PRIVATE = {0x6A: "A_AC3", 0x7A: "A_EAC3", 0x7B: "A_DTS"}
VIDEO = (0x01, 0x02, 0x10, 0x1B, 0x20, 0x24, 0xEA)
HEVC = 0x24
# What is found early in a picture that others go by, for each kind of video; MPEG-2's otherwise
HEADERS = {0x1B: b"\0\0\1[\x27\x47\x67]", 0xEA: b"\0\0\1\x0f"}
# A TrueHD stream of a Blu-ray holds plain Dolby Digital as well, marked so.
CORE = 0x76


class TsError(Exception):
    pass


class Track:
    def __init__(self, pid, codec, language="", core=False):
        self.pid = pid
        self.codec = codec
        self.language = language
        self.name = ""
        self.core = core  # the Dolby Digital within a TrueHD stream
        self.number = pid + 0x10000 * core


def _descriptors(data):
    pos, found = 0, {}
    while pos + 2 <= len(data):
        found[data[pos]] = data[pos + 2 : pos + 2 + data[pos + 1]]
        pos += 2 + data[pos + 1]
    return found


def _payload(packet):
    """What a packet carries, past its header and what is there to fill it up."""
    if not packet[3] & 0x10:
        return b""
    return packet[5 + packet[4] :] if packet[3] & 0x20 else packet[4:]


def _stamp(data, pos):
    a, b, c, d, e = data[pos : pos + 5]
    return ((a >> 1 & 7) << 30 | b << 22 | c >> 1 << 15 | d << 7 | e >> 1) / TICKS


def _pes(data):
    """(time or None, its part of the stream or None, where the sound starts) of a PES packet."""
    if len(data) < 9 or data[:3] != b"\0\0\1":
        return None
    flags, pos, when, part = data[7], 9, None, None
    if flags & 0x80 and len(data) >= 14:
        when = _stamp(data, 9)
    if flags & 0x01:
        pos += (5 if flags & 0x80 else 0) + (5 if flags & 0x40 else 0) + (6 if flags & 0x20 else 0)
        pos += (3 if flags & 0x10 else 0) + (flags >> 3 & 1) + (flags >> 2 & 1) + (flags & 2)
        if pos < len(data):
            more = data[pos]
            pos += 1 + (16 if more & 0x80 else 0)
            if more & 0x40 and pos < len(data):
                pos += 1 + data[pos]
            pos += (2 if more & 0x20 else 0) + (2 if more & 0x10 else 0)
            if more & 0x01 and pos + 1 < len(data) and data[pos] & 0x7F and not data[pos + 1] & 0x80:
                part = data[pos + 1] & 0x7F
    return when, part, 9 + data[8]


# How each codec's frames follow one another: from the bytes at `pos`, (bytes it
# takes, seconds it lasts, whether a new unit starts with it). None when that
# cannot be told yet, and 0 bytes when no frame starts there.

_AC3_KBPS = (32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384, 448, 512, 576, 640)
_DTS_RATES = (0, 8000, 16000, 32000, 0, 0, 11025, 22050, 44100, 0, 0, 12000, 24000, 48000, 0, 0)


def _dolby(data, pos):
    if data[pos : pos + 2] != b"\x0b\x77":
        return 0, 0.0, False
    rate, kind = data[pos + 4] >> 6, data[pos + 5] >> 3
    if kind <= 10:
        code = data[pos + 4] & 0x3F
        if rate == 3 or code >= 38:
            return 0, 0.0, False
        kbps = _AC3_KBPS[code >> 1]
        words = (kbps * 2, kbps * 320 // 147 + (code & 1), kbps * 3)[rate]
        return 2 * words, 1536.0 / (48000, 44100, 32000)[rate], True
    size = 2 * ((data[pos + 2] & 7) << 8 | data[pos + 3]) + 2
    blocks = 6 if rate == 3 else (1, 2, 3, 6)[data[pos + 4] >> 4 & 3]
    hertz = (48000, 44100, 32000, 24000)[rate]
    first = data[pos + 2] >> 6 != 1 and not data[pos + 2] >> 3 & 7  # not the rest of another
    return size, blocks * 256.0 / hertz, first


def _dts(data, pos):
    head = data[pos : pos + 10]
    if head[:4] == b"\x7f\xfe\x80\x01":
        size = ((head[5] & 3) << 12 | head[6] << 4 | head[7] >> 4) + 1
        blocks, hertz = ((head[4] & 1) << 6 | head[5] >> 2) + 1, _DTS_RATES[head[8] >> 2 & 15]
        return (size, blocks * 32.0 / hertz, True) if hertz and size > 95 else (0, 0.0, False)
    if head[:4] == b"\x64\x58\x20\x25":
        bits = int.from_bytes(head[5:10], "big")
        return (bits >> 5 & 0xFFFFF if bits >> 37 & 1 else bits >> 13 & 0xFFFF) + 1, 0.0, False
    return 0, 0.0, False


def _truehd(data, pos):
    if data[pos : pos + 2] == b"\x0b\x77" and data[pos + 4 : pos + 7] != b"\xf8\x72\x6f":
        return _dolby(data, pos)[0], 0.0, None  # plain Dolby Digital in between: left out
    return ((data[pos] & 15) << 8 | data[pos + 1]) * 2, 1 / 1200.0, True


_FRAMES = {
    "A_TRUEHD": (_truehd, b"\xf8\x72\x6f\xba", 4), "A_AC3": (_dolby, b"\x0b\x77", 0),
    "A_EAC3": (_dolby, b"\x0b\x77", 0), "A_DTS": (_dts, b"\x7f\xfe\x80\x01", 0),
}


class _Units:
    """Cuts a stream of bytes into frames, each with its time."""

    def __init__(self, codec):
        self._frame, self._mark, self._before = _FRAMES[codec]
        self._data = b""
        self._marks = []  # (where in the data a PES packet starts, its time)
        self._when = None
        self._lost = True
        self._unit, self._since = b"", None  # what goes on until another one starts

    def add(self, data, when):
        if when is not None:
            self._marks.append((len(self._data), when))
        self._data += data
        data, pos, end, done = self._data, 0, len(self._data), []
        while pos + 12 <= end:
            if self._lost:
                at = data.find(self._mark, pos + self._before)
                if at < 0:
                    pos = max(pos, end - 12)
                    break
                pos, self._lost = at - self._before, False
                past = [mark for mark in self._marks if mark[0] <= pos]
                if past:  # the time is that of a frame before it, if any came in the same packet
                    begun, when = past[-1]
                    self._marks[: len(past)] = [(pos, when + self._lasting(data, begun, pos))]
                continue
            size, lasts, first = self._frame(data, pos)
            if size < 4:
                self._lost = True
                pos += 1
                continue
            if pos + size > end:
                break
            # A time is that of the first frame to start in its packet.
            while self._marks and self._marks[0][0] <= pos:
                self._when = self._marks.pop(0)[1]
            if first:
                if self._unit and self._since is not None:
                    done.append((self._since, self._unit))
                self._unit, self._since = data[pos : pos + size], self._when
            elif first is not None and self._unit:
                self._unit += data[pos : pos + size]
            if self._when is not None:
                self._when += lasts
            pos += size
        self._data = data[pos:]
        self._marks = [(max(0, at - pos), when) for at, when in self._marks]
        return done

    def _lasting(self, data, pos, end):
        """Seconds that the frames between two places last, 0 if there is something else."""
        seconds = 0.0
        while pos < end:
            size, lasts, _ = self._frame(data, pos)
            if size < 4:
                return 0.0
            pos, seconds = pos + size, seconds + lasts
        return seconds if pos == end else 0.0

    def rest(self):
        return [(self._since, self._unit)] if self._unit and self._since is not None else []


class TsFile:
    start = None  # the stream's own time that the film's is counted from

    def __init__(self, fileobj):
        self.f = fileobj
        self.f.seek(0)
        head = self.f.read(HEAD)
        for self.size, self.skip in ((192, 4), (188, 0)):
            if len(head) > 5 * self.size and not set(head[self.skip : 5 * self.size : self.size]) - {SYNC}:
                break
        else:
            raise TsError("not a transport stream")
        self.packets_in = self.f.seek(0, 2) // self.size
        self.tracks = []
        self._videos = []
        self._kinds = []  # of all streams, in the order they are told
        self._streams(head)
        self.start, self.start_sure = self._first_time(head)

    def _of(self, data, pid):
        """Yield (position, packet) for those of one stream, in whole packets of a chunk."""
        size, skip = self.size, self.skip
        high, low = data[skip + 1 :: size], data[skip + 2 :: size]
        wanted, top = bytes([pid & 255]), pid >> 8
        at = low.find(wanted)
        while at >= 0:
            if high[at] & 0x1F == top and data[at * size + skip] == SYNC:
                yield at, data[at * size + skip : (at + 1) * size]
            at = low.find(wanted, at + 1)

    def _section(self, head, pid):
        """The first table sent under that number, from its first byte on."""
        table = b""
        for _, packet in self._of(head, pid):
            data = _payload(packet)
            if packet[1] & 0x40 and data:
                if table:
                    break
                table = data[1 + data[0] :]
            elif table:
                table += data
            if len(table) > 3 and len(table) >= 3 + ((table[1] & 15) << 8 | table[2]):
                break
        return table[: 3 + ((table[1] & 15) << 8 | table[2]) - 4] if len(table) > 8 else b""

    def _streams(self, head):
        programs = self._section(head, 0)
        pids = [(programs[k + 2] & 31) << 8 | programs[k + 3] for k in range(8, len(programs) - 3, 4)
                if programs[k] or programs[k + 1]]
        for pid in pids:
            table = self._section(head, pid)
            if len(table) < 12 or table[0] != 2:
                continue
            pos = 12 + ((table[10] & 15) << 8 | table[11])
            while pos + 5 <= len(table):
                kind, own = table[pos], (table[pos + 1] & 31) << 8 | table[pos + 2]
                more = (table[pos + 3] & 15) << 8 | table[pos + 4]
                self._kinds.append(kind)
                self._add(kind, own, _descriptors(table[pos + 5 : pos + 5 + more]))
                pos += 5 + more
            if self.tracks:
                break
        if not self.tracks and not self._videos:
            raise TsError("no streams told in this transport stream")

    def _add(self, kind, pid, about):
        if kind in VIDEO:
            self._videos.append(pid)
            return
        codec = KINDS.get(kind)
        if kind == 0x06:
            codec = next((name for tag, name in PRIVATE.items() if tag in about), None)
        if codec:
            language = about.get(0x0A, b"")[:3].decode("latin-1")
            self.tracks.append(Track(pid, codec, language))
            if codec == "A_TRUEHD" and about:  # Kodi leaves it out if nothing more is told
                self.tracks.append(Track(pid, "A_AC3", language, core=True))

    def _times(self, data, pid, part=None):
        """Yield (packet's place, time) for the packets that tell one."""
        for at, packet in self._of(data, pid):
            if packet[1] & 0x40:
                told = _pes(_payload(packet))
                if told and told[0] is not None:
                    yield at, self._right(told[0])

    def _right(self, when):
        """That time, counted on where the stream's clock started from 0 again."""
        return when if self.start is None or when > self.start - WRAP / 2 else when + WRAP

    def _first_time(self, head):
        """(the stream's own time that Kodi 21 counts from, whether that is sure from this much).

        With HEVC it is the least of the times that each video and audio stream tells first.
        With any other video it is when the first picture that others go by is decoded, to
        the whole second: up to half a second of difference.
        """
        sounds = [track.pid for track in self.tracks]
        if self._kinds[0] == HEVC:
            told = [next(self._times(head, pid), None) for pid in self._videos + sounds]
            sure, times = None not in told, [each[1] for each in told if each]
        else:
            kinds = [kind for kind in self._kinds if kind in VIDEO]
            mark = HEADERS.get(kinds[0], b"\0\0\1\xb3") if kinds else b""
            told = [self._first_decoded(head, pid, mark) for pid in self._videos[:1] or sounds]
            told = sorted(each for each in told if each)
            sure = bool(told)
            for pid in self._videos + sounds:
                told = told or list(self._times(head, pid))
            times = [int(each[1] + 0.5) - 1e-6 for each in told[:1]]
        if not times:
            raise TsError("no time told in this transport stream")
        return min(times), sure

    def _first_decoded(self, head, pid, mark):
        """(packet's place, time to decode it) of the first picture or sound that has the mark."""
        first, seen = None, b""
        for at, packet in self._of(head, pid):
            part = _payload(packet)
            if packet[1] & 0x40:
                first, seen = None, b""
                if len(part) > 18 and part[7] & 0x80:
                    first = at, _stamp(part, 14 if part[7] & 0x40 else 9)
                    part = part[9 + part[8] :]
            if first and len(seen) < 4096:
                seen += part
                if re.search(mark, seen):
                    return first
        return None

    def audio_tracks(self):
        return self.tracks

    def _chunk(self, packet, count=PER_CHUNK):
        self.f.seek(packet * self.size)
        data = self.f.read(count * self.size)
        return data[: len(data) // self.size * self.size]

    def _time_from(self, packet, pid):
        """(packet, time) of the first one to tell its time from there on, None at the end."""
        for _ in range(40):
            data = self._chunk(packet)
            if not data:
                return None
            for at, when in self._times(data, pid):
                return packet + at, when
            packet += PER_CHUNK
        return None

    def _look_up(self, pid, wanted):
        """A packet a little before that time, where to start reading."""
        low, high = 0, self.packets_in
        before = self._time_from(0, pid)
        if not before or before[1] >= wanted:
            return 0
        after = self._time_from(max(0, high - 4 * PER_CHUNK), pid)
        best = before
        for turn in range(40):
            if wanted - best[1] <= CLOSE or high - best[0] <= PER_CHUNK:
                break
            # By proportion, which is close as a rule, and by halves, which never fails.
            if turn % 3 < 2 and after and after[1] > best[1]:
                part = (wanted - CLOSE / 2 - best[1]) / (after[1] - best[1])
                probe = best[0] + int(min(0.98, max(0.02, part)) * (after[0] - best[0]))
            else:
                probe = (best[0] + high) // 2
            found = self._time_from(probe, pid)
            if found and found[1] < wanted and found[0] > best[0]:
                best = found
            else:
                high = min(high, probe)
                if found and found[1] >= wanted:
                    after = found
        return best[0]

    def units(self, track, wanted):
        """Yield (time, frame) from that time on, both in the stream's own time."""
        units = _Units(track.codec)
        packet = self._look_up(track.pid, wanted)
        part_wanted, begun = True, False
        while True:
            data = self._chunk(packet)
            if not data:
                break
            for _, each in self._of(data, track.pid):
                sound, when = _payload(each), None
                if each[1] & 0x40:
                    told = _pes(sound)
                    if told:
                        when, part, at = told
                        when = when if when is None else self._right(when)
                        part_wanted = (part == CORE) == track.core or part is None and not track.core
                        sound, begun = sound[at:], True
                if begun and part_wanted:
                    for since, unit in units.add(sound, when):
                        if since >= wanted:
                            yield since, unit
            packet += PER_CHUNK
        for since, unit in units.rest():
            if since >= wanted:
                yield since, unit

    def first_over(self, packet):
        """The time to decode the first picture or piece of sound that is whole from there on.

        Two of them, without the second video of Dolby Vision and with it. None
        for what is not within reach.
        """
        since = max(0, packet - BEFORE)
        data, edge = self._chunk(since, 3 * BEFORE), packet - since
        high, low = data[self.skip + 1 :: self.size], data[self.skip + 2 :: self.size]
        ends = {pid: self._end(data, high, low, edge, pid)
                for pid in self._videos + sorted({track.pid for track in self.tracks})}
        return tuple(
            min((end for pid, end in ends.items() if end and pid not in left_out), default=(0, None))[1]
            for left_out in ((ENHANCEMENT,), ())
        )

    def _end(self, data, high, low, edge, pid):
        """(where the first piece of a stream to be whole from `edge` on is so, its time)."""
        starts = [found.start() for found in re.finditer(b"[%c%c]" % (0x40 | pid >> 8, 0x60 | pid >> 8), high)
                  if low[found.start()] == pid & 255]
        first = max(0, bisect.bisect_left(starts, edge) - 1)
        for number in range(first, len(starts)):
            at = starts[number]
            head = _payload(data[at * self.size + self.skip : (at + 1) * self.size])
            if len(head) < 19 or not head[7] & 0x80:
                continue
            when = _stamp(head, 14 if head[7] & 0x40 else 9)
            if at >= edge and number == first and pid in self._videos:
                return at, when - PICTURE  # the one before, which started out of reach
            end = starts[number + 1] if number + 1 < len(starts) else None
            left = (head[4] << 8 | head[5]) + 6
            if left > 6:  # it tells its length, and is over without waiting for the next
                place = at
                while 0 <= place and left > 0:
                    if high[place] & 0x1F == pid >> 8:
                        more = data[place * self.size + self.skip + 3 : place * self.size + self.skip + 5]
                        left -= 183 - more[1] if more[0] & 0x20 else 184
                        last = place
                    place = low.find(pid & 255, place + 1)
                end = last if left <= 0 else None
            if end is not None and end >= edge:
                return end, when
        return None
    def packets(self, track, start=0.0):
        """Yield (seconds, frame) for one track, from `start` on."""
        for since, unit in self.units(track, self.start + start):
            yield since - self.start, unit
