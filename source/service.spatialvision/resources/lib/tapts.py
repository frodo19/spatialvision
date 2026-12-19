"""The sound of a streamed transport stream, which tells many times a second what is in it.

Only where its clock stood when the film started is not told again: that takes the
file's first few megabytes. They pass by when a film is opened. If that was missed
they are read again, see `lacks`.
"""

import collections
import io
import itertools
import time

from tapread import NotIt, Reader
from tsaudio import _FRAMES, CORE, HEAD, TICKS, TsError, TsFile, _payload, _pes, _Units

PIECE = 1 << 20  # bytes gone through at once
WAITING = 48 << 20  # bytes taken out of the buffer at the most before they are gone through
BUSY = 0.1  # seconds of going through them after which the buffer is looked at again
RUN = 32  # packets in a row that have to begin like one
ROUND = 2**33 / TICKS  # seconds after which a stream's clock starts from 0 again
HELD = 40.0  # seconds of sound kept while it is not known when the film started


class _Cut:
    """Puts the sound of one stream together, and cuts that of each track in it into whole units."""

    def __init__(self, tracks):
        self._pid = tracks[0].pid
        self._tracks = {track.core: (track.number, _Units(track.codec)) for track in tracks}
        # The piece under way: its track, when it is due and what its packets carry, if it counts.
        self._track = self._when = self._parts = None

    def units(self, film, start, data):
        """Yield (track's number, place in the file, the stream's time, unit) of those that end."""
        for at, packet in film._of(data, self._pid):
            if packet[1] & 0x40:
                if self._parts:
                    number, units = self._track
                    whole = units.add(b"".join(self._parts), self._when)
                    # Counted back from the piece's end: the same wherever reading began.
                    place = start + at * film.size - len(whole)
                    for when, unit in whole:
                        yield number, place, when, unit
                        place += 1
                self._parts, sound = None, _payload(packet)
                when, part, begins = _pes(sound) or (None, None, 0)
                self._track = begins and self._tracks.get(part == CORE)
                if self._track:
                    self._when, self._parts = when, [sound[begins:]]
            elif self._parts:
                self._parts.append(_payload(packet))


class TsReader(Reader):
    def __init__(self, ring, sound):
        super().__init__(ring, sound)
        self._film = None  # what it tells of itself
        self._start = None  # what its clock showed when the film started
        self._pieces = collections.deque()  # (place, packets) still to be gone through
        self._tracks, self._cuts = None, ()  # those that count, and what cuts each stream
        self._early = collections.deque()  # put aside next: (number, place, stream's time, unit)

    @property
    def lacks(self):
        """The file's start, if it went by unseen: nobody can tell when the sound is due."""
        return "start" if self.found and self._start is None and self._low > 0 else None

    def take(self, contents):
        try:
            self._start = TsFile(io.BytesIO(contents)).start
        except (IndexError, TsError):
            pass  # it stays unknown, and the film is not shown

    def forget(self):
        # The start is kept, as Kodi may just go on in another buffer. But if this one was left
        # of another film, other tracks will be told.
        super().forget()
        self._film = None

    def _lose(self, since):
        super()._lose(since)
        self._pieces.clear()
        self._tracks = None
        self._early.clear()

    def _begin(self):
        """Look for a row of packets: they all begin alike."""
        at = max(self._searched, self._low)
        data = self._bytes(at, (RUN + 1) * 192) if at < self._high else b""
        if len(data) < (RUN + 1) * 192:
            return
        for size, skip in ((192, 4), (188, 0)):
            for first in range(size):
                if not data[first : first + RUN * size : size].strip(b"\x47"):
                    at += (first - skip) % size
                    if self._film and at or self._told(at, size):
                        self._at = at
                    return
        self._searched = self._high  # if it is one, anywhere else will do

    def _told(self, at, size):
        """Read what the stream tells of itself from there on; False when more of it is needed."""
        head = self._bytes(at, HEAD)
        try:
            film = TsFile(io.BytesIO(head[: len(head) // size * size]))
        except TsError:
            self._searched = at + HEAD if len(head) == HEAD else at
            return False
        film.f = None  # so much need not be kept
        self._film, self.found = film, True
        told = [(track.number, track.codec) for track in film.audio_tracks()]
        if told != self._sound.told:
            self._start = None if self._sound.told else self._start
            self._sound.told, self._sound.only = told, None
        if at == 0:
            if not film.start_sure and len(head) < HEAD:
                return False
            self._start = film.start
        return True

    def _go_on(self):
        """Take all that is new first: a fast line is quicker than the cutting of many tracks."""
        until = time.monotonic() + BUSY
        self._hand_over()
        while time.monotonic() < until:
            while self._copy():
                pass
            if not self._pieces:
                return
            self._cut(*self._pieces.popleft())
            self._hand_over()

    def _copy(self):
        """Take one more piece out of the buffer; False when there is none, or enough for now."""
        size, at = self._film.size, self._at
        count = min(PIECE, self._high - at) // size * size
        if not count or self._pieces and at - self._pieces[0][0] > WAITING:
            return False
        data = self._bytes(at, count)
        begins = data[self._film.skip :: size]
        good = (len(begins) - len(begins.lstrip(b"\x47"))) * size
        if good:
            self._pieces.append((at, data[:good]))
            self._at += good
        elif not self._pieces:
            raise NotIt
        return good > 0

    def _cut(self, place, data):
        tracks = [track for track in self._film.tracks
                  if track.codec in _FRAMES and self._sound.wants(track.number, 0)]
        if tracks != self._tracks:
            self._tracks = tracks
            streams = itertools.groupby(tracks, lambda track: track.pid)
            self._cuts = [_Cut(list(each)) for _, each in streams]
        for cut in self._cuts:
            self._early += cut.units(self._film, place, data)

    def _hand_over(self):
        """Put aside what there is, with the film's time."""
        early, start = self._early, self._start
        if start is None:
            while early and abs(early[-1][2] - early[0][2]) > HELD:
                early.popleft()
            return
        while early:
            number, place, when, unit = early.popleft()
            when = (when - start + ROUND / 2) % ROUND - ROUND / 2
            self._sound.add(number, place, when, unit)
