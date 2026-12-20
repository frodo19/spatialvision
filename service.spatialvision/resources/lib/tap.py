"""Take the sound of a streamed film from what Kodi itself has downloaded.

Opened a second time, such a film would be downloaded twice. But Kodi keeps the
last of what it got in its memory, 20 MB unless set otherwise, and is half a
minute ahead of the picture. So a process of its own looks in there, only ever
reading, and puts the sound aside until it is due.

  python3 tap.py <Kodi's process> <size of its buffer>

It is told what to do on its input, a JSON object a line, until that closes, and
answers like worker.py, for several feeders at once.
"""

import bisect
import ctypes
import json
import os
import select
import shutil
import struct
import subprocess
import sys
import threading
import time

import tapmissed
from engine import CODECS, Engine, room_to_spare
from feeder import Feeder
from tapmkv import MkvReader
from tapmp4 import Mp4Reader
from tapts import TsReader
from worker import PERIOD, News

LOOK = 0.02  # seconds between two looks at the buffer, which a fast line fills in 0.3 s
STILL = 5.0  # seconds without anything new after which the buffer may be another one
QUIET = 0.3  # the same just after a seek, or while the kind of film is not known
SEEK = 2.0  # seconds the time told jumps by at once, if it is one
GIVE_UP = 40.0  # seconds of looking for a film after which there is none to be had
LACKING = 2.0  # seconds a part of the film has to be missing for it to be read again
BEHIND, AHEAD = 20.0, 180.0  # seconds of sound kept on both sides of the picture
SURE = 2.0  # seconds of sound after which all of the film's tracks have shown up
HOLE = 0.25  # seconds between two packets that something is missing
PIECE = 1 << 20
MARGIN = 64  # bytes read over a piece's end, for what lies across it
SEARCHERS = 3  # threads
BIT = 100  # pieces of the less likely kind searched at a time
FRUITLESS = 3  # the pause between two searches doubles that many times at most, while they find nothing
FEW = 20  # pieces searched before the buffer in use is looked at again
WRITTEN = 1 << 17  # bytes Kodi puts there at once, before it notes what is gone for them
SMALL = 1 << 16  # bytes: while nobody has told which tracks count, the video's are larger
KINDS = (MkvReader, Mp4Reader, TsReader)  # of files: one reader for each
SPARE_AFTER = 2.0  # seconds after a feeder starts from which on an engine waits beside it
KEEP = 30.0  # seconds it waits on once there is none, as when the room was hidden by hand
LOOK_EVERY = 1.0  # seconds between two looks at it, and at the memory left for it
GIVE_UP = 120.0  # seconds without one, after one stopped by itself or could not be started

SYNCS = {"A_AC3": b"\x0b\x77", "A_EAC3": b"\x0b\x77", "A_DTS": b"\x7f\xfe\x80\x01"}


def _known_start(codec, frame):
    """Whether it starts like that codec; None when nothing tells."""
    if codec == "A_TRUEHD":
        return True if frame[4:8] == b"\xf8\x72\x6f\xba" else None
    if codec == "A_DTS":
        return True if frame[:4] in (SYNCS["A_DTS"], b"\x64\x58\x20\x25") else None
    if frame[:2] == SYNCS["A_AC3"] and len(frame) > 5:
        return (frame[5] >> 3 > 10) == (codec == "A_EAC3")
    return None


_memmem = ctypes.CDLL(None).memmem
_memmem.restype = ctypes.c_void_p
_memmem.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t]


class Ring:
    """Kodi's buffer, a CCircularCache: where its own notes on it are, and what it holds.

    They are three places in the film's file, from which on, up to which and how
    far it was read on, then where the buffer is, its size, and how much of it
    is kept behind: always a quarter, which makes them easy to tell. Of some
    films Kodi keeps two of half the size, as it goes by what the server calls
    them, and changes to the other one with each jump.
    """

    def __init__(self, pid, size):
        self.size = size
        self._sizes = size, size // 2
        self._pid = pid
        self._mem = os.open("/proc/%d/mem" % pid, os.O_RDONLY)
        with open("/proc/%d/exe" % pid, "rb") as program:
            wide = program.read(5)[4:] == b"\2"
        self._notes = struct.Struct("<qqqQQQ" if wide else "<qqqIII")
        mark = struct.Struct("<QQ" if wide else "<II")
        self._marks = [mark.pack(each, each // 4) for each in self._sizes]
        self._lead = self._notes.size - len(self._marks[0])
        self._head = struct.Struct("<QQQQ" if wide else "<IIII")
        self.at = None  # where the notes are

    def close(self):
        os.close(self._mem)

    def _read(self, at, count):
        try:
            return os.pread(self._mem, count, at)
        except OSError:  # not there any more
            return b""

    def _regions(self):
        with open("/proc/%d/maps" % self._pid) as maps:
            for line in maps:
                fields = line.split(None, 5)
                name = fields[5] if len(fields) > 5 else ""
                if fields[1] == "rw-p" and (not name or name.startswith(("[heap", "[anon"))):
                    start, end = fields[0].split("-")
                    yield int(start, 16), int(end, 16)

    def places(self, likely):
        """Pieces of Kodi's memory, (start, size), to search: the likely ones, or all there are."""
        pieces = []
        for start, end in self._regions():
            if likely:
                # The C library gives threads their memory by the aligned megabyte, which begins
                # with: whose it is, the one before, and how much of it is in use.
                for at in range(-(-start // PIECE) * PIECE, end, PIECE):
                    head = self._read(at, self._head.size)
                    if len(head) == self._head.size:
                        owner, before, size, _ = self._head.unpack(head)
                        if 0 < owner % PIECE < 64 and before % PIECE == 0 and 0 < size <= PIECE:
                            pieces.append((at, size))
            else:
                pieces += [
                    (at, min(PIECE + MARGIN, end - at)) for at in range(start, end, PIECE)
                ]
        return pieces

    def search(self, pieces):
        """Where in these such notes are."""
        pieces, found = list(pieces), []

        def look_through():
            store = bytearray(PIECE + MARGIN)
            view = memoryview(store)
            where = ctypes.addressof(ctypes.c_char.from_buffer(store))
            while True:
                try:
                    at, size = pieces.pop()
                except IndexError:
                    return
                try:
                    size = os.preadv(self._mem, [view[:size]], at)
                except OSError:  # not there any more
                    continue
                for mark in self._marks:
                    hit = _memmem(where, size, mark, len(mark))
                    while hit:
                        if hit - where >= self._lead:
                            found.append(at + hit - where - self._lead)
                        hit = _memmem(hit + 1, size - (hit + 1 - where), mark, len(mark))

        # Both calls let the other threads go on: so many are so many times as quick.
        threads = [threading.Thread(target=look_through) for _ in range(SEARCHERS)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        regions = list(self._regions()) if found else []
        return [at for at in found if self._credible(at, regions)]

    def _credible(self, at, regions):
        notes = self.notes(at)
        if len(notes) < self._notes.size:
            return False
        low, high, read, where, size, _ = self._notes.unpack(notes)
        return size in self._sizes and 0 <= low <= read <= high <= low + size and any(
            begin <= where and where + size <= stop for begin, stop in regions
        )

    def notes(self, at=None):
        """As they are there: other ones whenever the buffer is made use of."""
        return self._read(at or self.at, self._notes.size)

    def look(self, at=None):
        """(from, up to): which part of the file is sure to be there; None if it is none any more."""
        for _ in range(5):
            first, again = self.notes(at), self.notes(at)
            if len(first) < self._notes.size or len(again) < self._notes.size:
                return None
            low, high, _, where, size, _ = self._notes.unpack(again)
            low_before, high_before = self._notes.unpack(first)[:2]
            if size not in self._sizes or not 0 <= low <= high <= low + size:
                continue
            # Written in two halves: both times the same, it was not caught in between.
            if low_before >> 32 == low >> 32 and high_before >> 32 == high >> 32:
                if at in (None, self.at):
                    self._where, self.size = where, size
                return min(high, max(low, high + WRITTEN - size)), high
        return None

    def data(self, position, count):
        """That part of the file; it has to be looked up after whether it still was there."""
        at = position % self.size
        first = self._read(self._where + at, min(count, self.size - at))
        return first + self._read(self._where, count - len(first)) if len(first) < count else first


class Sound:
    """The packets of the film's tracks, in the order they have in the file."""

    def __init__(self):
        self.lock = threading.Lock()
        self._tracks = {}  # number: (places in the file, times, packets)
        self.only = None  # the numbers that count, once known
        self.told = None  # [(number, codec)] of all of its audio tracks, if the file tells them

    def wants(self, number, size):
        if self.only is not None:
            return number in self.only
        if self.told is not None:
            return any(number == each for each, _ in self.told)
        return number != 1 and size < SMALL

    def add(self, number, place, when, packet):
        """For the one thread that also cuts and trims."""
        if number not in self._tracks:
            self._tracks[number] = [], [], []
        places, whens, packets = self._tracks[number]
        if not places or place > places[-1]:
            # Without the lock, to be quick: who reads goes by the places, which come last.
            whens.append(when)
            packets.append(packet)
            places.append(place)

    def cut(self, place):
        """Drop all from that place in the file on, as it is read once more."""
        with self.lock:
            for lists in self._tracks.values():
                first = bisect.bisect_left(lists[0], place)
                for each in lists:
                    del each[first:]

    def trim(self, clock):
        with self.lock:
            for number in list(self._tracks):
                if self.only is not None and number not in self.only:
                    del self._tracks[number]
                    continue
                lists = self._tracks[number]
                first = bisect.bisect_left(lists[1], clock - BEHIND)
                last = bisect.bisect_right(lists[1], clock + AHEAD)
                for each in lists:
                    del each[last:]
                    del each[:first]

    def following(self, number, place, start):
        """The packet after that place, or the first one from `start` on: (place, when, packet)."""
        with self.lock:
            if number not in self._tracks:
                return None
            places, whens, packets = self._tracks[number]
            if place is None:
                at = bisect.bisect_left(whens, start)
            else:
                at = bisect.bisect_right(places, place)
            return (places[at], whens[at], packets[at]) if at < len(places) else None

    def number_of(self, index, codecs):
        """The number of the film's audio track with that index; None as long as it is not sure."""
        if self.told is not None:
            alike = [number for number, codec in self.told if codec == codecs[index]]
            which = codecs[:index].count(codecs[index])
            return alike[which] if which < len(alike) else None
        with self.lock:
            def starts(number, codec):
                _, _, packets = self._tracks.get(number, ((), (), ()))
                told = {_known_start(codec, packet) for packet in packets[:400]}
                # A muxer may have stripped what all packets start with, but never TrueHD's.
                return True if True in told else False if False in told or (
                    codec == "A_TRUEHD" and len(packets) >= 400) else None if packets else "none"

            codec = codecs[index]
            # Nearly always the video is track 1, and the audio follows.
            usual = starts(index + 2, codec)
            if usual is True:
                return index + 2
            if usual is None:
                return index + 2 if codec != "A_TRUEHD" else None
            spans = [whens[-1] - whens[0] for _, whens, _ in self._tracks.values() if whens]
            if max(spans, default=0) < SURE:
                return None
            alike = [number for number in sorted(self._tracks) if starts(number, codec) is True]
            which = codecs[:index].count(codec)
            return alike[which] if which < len(alike) else None


class AnyReader:
    """Those of all kinds, until one of them finds that the film is of its own."""

    def __init__(self, ring, sound):
        self._readers = [kind(ring, sound) for kind in KINDS]
        self.found = False
        self._given = None  # (a part that went by unseen, what it holds)

    @property
    def moved(self):
        return max(reader.moved for reader in self._readers)

    @property
    def missed(self):
        return sum(reader.missed for reader in self._readers)

    @property
    def lacks(self):
        return next((reader.lacks for reader in self._readers if reader.lacks), None)

    def give(self, part, contents):
        """From another thread."""
        self._given = part, contents

    def step(self):
        if self._given:
            (part, contents), self._given = self._given, None
            for reader in self._readers:
                if reader.lacks == part:
                    reader.take(contents)
        for reader in self._readers:
            if not reader.step():
                return False
            if reader.found and not self.found:
                self._readers, self.found = [reader], True
                break
        return True

    def forget(self):
        for reader in self._readers:
            reader.forget()

    def again(self):
        for reader in self._readers:
            reader.again()


class TapFeeder(Feeder):
    """One that takes from what was put aside; `engine` is one already open, if any."""

    def __init__(self, sound, index, codecs, start, log, engine=None):
        self._sound, self._index, self._codecs = sound, index, codecs
        self.codec = codecs[index]
        super().__init__(None, None, start, log, codec=self.codec, engine=engine)

    def _open(self):
        return self, self  # it has what a film and a track are asked for

    def packets(self, _, start):
        """Yield (seconds, packet), and (seconds, None) whenever there is none to be had yet."""
        number = place = when = None
        start_of = SYNCS.get(self.codec, b"")
        while True:
            number = number or self._sound.number_of(self._index, self._codecs)
            after = self._sound.following(number, place, start) if number else None
            # Seen again each time: a part before it may still come, after a seek.
            if not after or after[1] > self.feed_to():
                yield start, None
                continue
            if when is not None and after[1] - when > HOLE:
                if self.clock < when:  # what there is before is still to be shown
                    yield start, None
                    continue
                raise EOFError("a part of the sound is missing")
            place, when, packet = after
            if start_of and not _known_start(self.codec, packet) and packet[:2] != start_of[:2]:
                packet = start_of + packet
            yield when, packet


class Tap:
    """The process, as seen from Kodi: there from a streamed film's very start to its end."""

    pid = os.getpid()  # Kodi's own: its add-ons run inside it

    def __init__(self, path, size, log, opening):
        self.path = path
        self._opening = opening  # gives the film once more, as a file
        self._log, self._left = log, b""
        self._feeders, self._count = {}, 0
        env = {name: value for name, value in os.environ.items() if not name.startswith("PYTHON")}
        self._proc = subprocess.Popen(
            [shutil.which("python3") or "/usr/bin/python3", os.path.abspath(__file__),
             str(self.pid), str(size)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            bufsize=0, env=env,
        )
        os.set_blocking(self._proc.stdout.fileno(), False)

    def tell(self, **what):
        try:
            self._proc.stdin.write(json.dumps(what).encode() + b"\n")
            return True
        except (OSError, ValueError):  # it stopped, or was closed
            for feeder in self._feeders.values():
                feeder.error = feeder.error or "the process that reads Kodi's memory stopped"
            return False

    def feeder(self, index, start):
        self._count += 1
        self._feeders[self._count] = feeder = _Told(self, self._count, start, self._log)
        self.tell(open=[self._count, index, start])
        return feeder

    def drop(self, ident):
        if self._feeders.pop(ident, None):
            self.tell(close=ident)

    def poll(self, clock=None):
        if clock is not None:
            self.tell(clock=round(clock, 3))
        while True:
            data = self._proc.stdout.read(1 << 16)
            if not data:
                return
            *lines, self._left = (self._left + data).split(b"\n")
            for line in lines:
                answer = json.loads(line)
                for text in answer["log"]:
                    self._log(text)
                if answer["lacks"]:
                    tapmissed.fetch(answer["lacks"], self._opening, self._found, self._log)
                for ident, news in answer["news"].items():
                    if int(ident) in self._feeders:
                        self._feeders[int(ident)].take(news)

    def _found(self, name):
        if self._proc.stdin.closed or not self.tell(take=name):
            os.unlink(name)

    def close(self):
        self._proc.stdin.close()
        try:
            self._proc.wait(2)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.wait()
        self._proc.stdout.close()


class _Told(News):
    """Looks like a Feeder, and is told what one in that process found."""

    def __init__(self, tap, ident, start, log):
        super().__init__(start, log)
        self._tap, self._ident = tap, ident

    def poll(self, clock):
        self._tap.poll(clock)

    def close(self):
        self._tap.drop(self._ident)


class _Follower(threading.Thread):
    """Finds the buffer and goes along with it."""

    def __init__(self, pid, size, sound, logs):
        super().__init__(daemon=True)
        self._ring, self._sound, self._logs = Ring(pid, size), sound, logs
        self._reader = AnyReader(self._ring, sound)
        self.clock = self._clock_moved = None
        self._sure = False  # the buffer was seen in use: what is left of an old one looks the same
        self._taken_at = self._searched_at = 0.0
        self._fruitless = 0  # searches in a row that found no other buffer in use
        self._rest = []  # the less likely places still to be searched
        self._others = {}  # buffers that are not the one in use: {place: their notes when last seen}
        self._notes, self._used = b"", 0.0  # of the one in use, and when they last changed
        self.began = self._sought = time.monotonic()
        self._lacking = None  # since when a part of the film is missing
        self.asks = None  # which one is to be read again
        self._asked = False

    def told(self, clock):
        if clock != self.clock:
            if self.clock is not None and not 0.0 < clock - self.clock < SEEK:
                self._sought = time.monotonic()
            self.clock, self._clock_moved = clock, time.monotonic()

    def give(self, contents):
        self._reader.give(self._asked, contents)

    def _look_for_gaps(self, now):
        """Ask once for what went by unseen. While Kodi opens a film, it may only seem so."""
        if not self._reader.lacks or self.clock is None:
            self._lacking = None
        elif self._lacking is None:
            self._lacking = now
        elif now - self._lacking > LACKING and not self._asked:
            self._asked = self.asks = self._reader.lacks

    def run(self):
        told = trimmed = missed = missed_at = 0
        while True:
            if self._ring.at is None and not self._find():
                self._logs.append("Kodi keeps nothing of this film in its memory: not shown")
                return
            self._change_over()
            if not self._reader.step():
                self._ring.at = None
                self._reader.forget()
                continue
            now = time.monotonic()
            self._look_for_gaps(now)
            self._sure = self._sure or self._reader.moved > self._taken_at
            early = now - self._sought < STILL or not self._reader.found
            # Nothing new, as when the rest of the film is all there already: each search of
            # Kodi's memory takes a tenth of a second or so, so they come further and further apart.
            pause = self._pause() * (1 if early else 2 ** min(self._fruitless, FRUITLESS))
            if (not self._sure or early and now - self._used > QUIET) and now - self._searched_at > pause:
                self._fruitless = 0 if self._find(self._ring.at) else self._fruitless + 1
                self._searched_at = time.monotonic()
            elif self._sure:
                self._fruitless = 0
            if not told and self._reader.found:
                told = True
                took = now - self.began
                self._logs.append("the film is found in Kodi's memory after %.1f s" % took)
            elif not told and now - self.began > GIVE_UP:
                self._logs.append("what is streamed is no kind of film that can be read: not shown")
                return
            if self._reader.missed != missed and now - missed_at > 10.0:
                missed, missed_at = self._reader.missed, now
                self._logs.append("Kodi was quicker, %d times so far" % missed)
            if self.clock is not None and now - trimmed > 1.0:
                trimmed = now
                self._sound.trim(self.clock)
                # The picture goes on, but nothing comes in: is it still that buffer?
                if now - self._reader.moved > STILL and now - self._clock_moved < 1.0:
                    self._sure, self._taken_at = False, now
            time.sleep(LOOK)

    def _change_over(self):
        """Go on with another buffer if Kodi does."""
        notes, now = self._ring.notes(), time.monotonic()
        if notes != self._notes:
            self._notes, self._used = notes, now
        for at, before in list(self._others.items()):
            notes = self._ring.notes(at)
            if notes == before:
                continue
            if not self._ring.look(at):
                del self._others[at]
                continue
            self._others[at] = notes
            own = self._ring.at
            self._ring.at = at
            if before and self._used < now:
                del self._others[at]
                self._others[own] = self._notes
                self._notes, self._used = notes, now
                return
            if not self._reader.found:  # an index may have been read from it meanwhile
                self._reader.step()
            self._ring.at = own

    def _find(self, rather=None):
        """Look for the buffer; with `rather`, once, and only for another that is in use."""
        while True:
            still = {}
            # All of its memory would take a second or two, and the buffer has to be met early.
            self._rest = self._rest or self._ring.places(False)
            found = self._search(self._ring.places(True) + self._rest[-BIT:])
            del self._rest[-BIT:]
            for at in set(found) - {rather}:
                before = self._ring.look(at)
                if not before:
                    continue
                for _ in range(4):
                    time.sleep(0.01)
                    if self._ring.look(at) not in (before, None):
                        return self._take(at, True)
                if before[1]:
                    still[at] = before
            for at, before in still.items():
                if self._ring.look(at) not in (before, None):
                    return self._take(at, True)
            if rather is not None:
                for at in still:
                    self._others.setdefault(at, b"")
                return False
            # None changes: the film may be paused, or the buffer full for the moment.
            if len(still) == 1 or still and time.monotonic() - self.began > STILL:
                return self._take(max(still, key=lambda at: still[at][1]))
            if time.monotonic() - self.began > GIVE_UP:
                return False
            time.sleep(self._pause())

    def _search(self, pieces):
        """Where in these a buffer may be. Meanwhile the one in use goes on being filled."""
        if not self._ring.at:
            return self._ring.search(pieces)
        found = []
        for first in range(0, len(pieces), FEW):
            found += self._ring.search(pieces[first : first + FEW])
            self._reader.step()
        return found

    def _pause(self):
        """Seconds between two searches: what is found at all nearly always is soon."""
        return min(1.0, max(0.05, (time.monotonic() - self.began) / 20))

    def _take(self, at, sure=False):
        self._sure = sure
        if at != self._ring.at:
            if self._ring.at:
                self._others[self._ring.at] = self._ring.notes()
            self._others.pop(at, None)
            self._ring.at = at
            self._reader.forget()
            self._sound.cut(0)
            self._reader.step()
            self._taken_at = time.monotonic()
        return True


def _keep_spare(spares, codec, given_up):
    """Have an engine open for the next feeder of that codec, and none other, while the box has the
    memory. `given_up` holds when one stopped by itself, or could not be started: none for a while then."""
    now = time.monotonic()
    for other in [each for each in spares if each != codec or not spares[each].alive()]:
        if not spares[other].alive():
            given_up[other] = now
        threading.Thread(target=spares.pop(other).kill).start()
    if codec and codec in spares and not room_to_spare():
        threading.Thread(target=spares.pop(codec).kill).start()
    elif codec and codec not in spares and now - given_up.get(codec, -GIVE_UP) >= GIVE_UP and room_to_spare():
        try:
            spares[codec] = Engine(codec, lambda address, values: None)
        except (OSError, KeyError):
            given_up[codec] = now


def main(pid, size):
    os.nice(5)
    sys.setswitchinterval(0.0005)  # or each look at the buffer waits 5 ms for the other threads
    sound, logs, feeders, codecs, wanted = Sound(), [], {}, [], []
    follower = _Follower(int(pid), int(size), sound, logs)
    follower.start()
    left = b""
    # An engine takes a quarter of a second to open: one waits beside those in use, for a seek or
    # another track. Idle, it takes no time.
    spares, spare_codec, spare_at, idle_since, given_up = {}, None, None, None, {}
    try:
        while True:
            if select.select([0], [], [], PERIOD)[0]:
                told = os.read(0, 65536)
                if not told:
                    return
                *lines, left = (left + told).split(b"\n")
                for line in lines:
                    what = json.loads(line)
                    if "clock" in what:
                        follower.told(what["clock"])
                        for feeder in feeders.values():
                            feeder.clock = what["clock"]
                    if "tracks" in what:
                        if what["tracks"] != [codecs, wanted]:
                            codecs, wanted = what["tracks"]
                            sound.only = None
                    if "take" in what:
                        follower.give(tapmissed.take(what["take"]))
                    if "open" in what:
                        ident, index, start = what["open"]
                        spare_codec = codecs[index] if 0 <= index < len(codecs) else None
                        feeders[ident] = TapFeeder(sound, index, codecs, start, logs.append,
                                                   engine=spares.pop(spare_codec, None))
                        spare_at, idle_since = time.monotonic() + SPARE_AFTER, None
                    if "close" in what and what["close"] in feeders:
                        threading.Thread(target=feeders.pop(what["close"]).close).start()
            now = time.monotonic()
            idle_since = None if feeders else idle_since or now
            if spare_at is not None and now >= spare_at:
                spare_at = now + LOOK_EVERY
                # With the room hidden, for a while, an engine waits for it to come again.
                kept = spare_codec in CODECS and (feeders or now - idle_since < KEEP)
                _keep_spare(spares, spare_codec if kept else None, given_up)
            if codecs and sound.only is None:
                numbers = [sound.number_of(index, codecs) for index in wanted]
                if None not in numbers:
                    sound.only = set(numbers)
            over = not follower.is_alive()
            lacks, follower.asks = follower.asks, None
            answer = {
                "log": [logs.pop(0) for _ in range(len(logs))],
                "lacks": lacks,
                "news": {ident: feeder.news() for ident, feeder in feeders.items()},
            }
            if answer["log"] or answer["news"] or lacks:
                os.write(1, json.dumps(answer, separators=(",", ":")).encode() + b"\n")
            if over:
                return
    except BrokenPipeError:
        pass  # Kodi is gone
    finally:
        for feeder in feeders.values():
            feeder.close()
        for engine in spares.values():
            engine.kill()


if __name__ == "__main__":
    main(*sys.argv[1:])