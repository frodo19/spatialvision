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
from feeder import HOLE, Feeder
from tapmkv import MkvReader
from tapmp4 import Mp4Reader
from tapshelf import Shelf
from tapts import TsReader
from tsaudio import _dolby
from worker import PERIOD, News

LOOK = 0.02  # seconds between two looks at the buffer, which a fast line fills in 0.3 s
STILL = 5.0  # seconds without anything new after which the buffer may be another one
QUIET = 0.3  # the same just after a seek, or while the kind of film is not known
SEEK = 2.0  # seconds the time told jumps by at once, if it is one
GIVE_UP = 40.0  # seconds of looking for a film after which there is none to be had
LACKING = 2.0  # seconds a part of the film has to be missing for it to be read again
BEHIND, AHEAD = 20.0, 180.0  # seconds of sound kept on both sides of the picture
# Kodi may keep more of the film: what was dropped is gone through once more so many seconds before the picture gets there, from so
# many before it on, as no file has pieces longer than that; and after a seek back, what is needed before the picture.
LATE = 0.6  # seconds
SOON, AROUND, RUN_UP = 60.0, 15.0, 1.0
SURE = 2.0  # seconds of sound after which all of the film's tracks have shown up
PIECE = 1 << 20
MARGIN = 64  # bytes read over a piece's end, for what lies across it
SEARCHERS = 3  # threads
BIT = 100  # pieces of the less likely kind searched at a time
FRUITLESS = 3  # the pause between two searches doubles that many times at most, while they find nothing
FEW = 20  # pieces searched before the buffer in use is looked at again
DOWNLOADER = "FileCache"  # what Kodi calls the thread that fills a buffer
STACK = 4096  # bytes of what that thread is at, gone through for who fills the buffer, which has that name in it:
OBJECT, AFTER, INNER = 1024, 256, 256  # bytes looked through for it, of what comes after it there, and of a buffer
WATCHED = 0.05  # seconds a buffer just met is watched for, to see whether it is in use
PAUSES = 0, 0, 0.001, 0.002, 0.004, 0.008, 0.016  # seconds: Kodi may be interrupted just while it writes its notes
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
        plus = frame[5] >> 3 > 10
        if not plus:
            # In 7.1 as Blu-rays have it, Dolby Digital Plus begins with plain Dolby Digital: 5.1 for players
            # that know no more. What the other channels need follows, in the same packet.
            size = _dolby(frame, 0)[0]
            more = frame[size : size + 6] if size else b""
            plus = more[:2] == SYNCS["A_EAC3"] and len(more) == 6 and more[5] >> 3 > 10
        return plus == (codec == "A_EAC3")
    return None


def _nice(who):
    return os.getpriority(os.PRIO_PROCESS, who)


def _hurry(nice=0):
    """Have this thread go before those that are nicer."""
    try:
        os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), nice)
    except OSError:  # not allowed to
        pass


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
        self.pid = pid
        self._mem = os.open("/proc/%d/mem" % pid, os.O_RDONLY)
        with open("/proc/%d/exe" % pid, "rb") as program:
            self.wide = wide = program.read(5)[4:] == b"\2"  # of 64 bits
        self._program = None  # where Kodi's own program is, see _own()
        self._notes = struct.Struct("<qqqQQQ" if wide else "<qqqIII")
        mark = struct.Struct("<QQ" if wide else "<II")
        self._marks = [mark.pack(each, each // 4) for each in self._sizes]
        self._lead = self._notes.size - len(self._marks[0])
        self._head = struct.Struct("<QQQQ" if wide else "<IIII")
        self.at = None  # where the notes are

    def close(self):
        os.close(self._mem)

    def read(self, at, count):
        """What is there in Kodi's memory."""
        try:
            return os.pread(self._mem, count, at)
        except OSError:  # not there any more
            return b""

    def _regions(self, heap=False):
        """(from, up to) of each part of its memory that it writes to; `heap`: of what its first thread was given."""
        with open("/proc/%d/maps" % self.pid) as maps:
            for line in maps:
                fields = line.split(None, 5)
                name = fields[5] if len(fields) > 5 else ""
                if fields[1] == "rw-p" and (name.startswith("[heap") or not heap and (not name or name.startswith("[anon"))):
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
                    head = self.read(at, self._head.size)
                    if len(head) == self._head.size:
                        owner, before, size, _ = self._head.unpack(head)
                        if 0 < owner % PIECE < 64 and before % PIECE == 0 and 0 < size <= PIECE:
                            pieces.append((at, size))
            else:
                pieces += [
                    (at, min(PIECE + MARGIN, end - at)) for at in range(start, end, PIECE)
                ]
        return pieces

    def heap(self):
        """Pieces as places() gives them, of what its first thread was given."""
        return [(at, min(PIECE + MARGIN, end - at)) for start, end in self._regions(True) for at in range(start, end, PIECE)]

    def hits(self, pieces, marks, since=0, count=0):
        """[(which mark, where, some bytes)] in these: `count` of them, from so many before it on."""
        pieces, found = list(pieces), []

        def look_through():
            _hurry(_nice(os.getpid()))  # as the process does: only who follows the buffer is in a hurry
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
                for number, mark in enumerate(marks):
                    hit = _memmem(where, size, mark, len(mark))
                    while hit:
                        first = hit - where - since
                        if not count:
                            some = b""
                        elif 0 <= first <= size - count:
                            some = bytes(view[first : first + count])
                        else:
                            some = self.read(at + first, count)
                        found.append((number, at + hit - where, some))
                        hit = _memmem(hit + 1, size - (hit + 1 - where), mark, len(mark))

        # Both calls let the other threads go on: so many are so many times as quick.
        threads = [threading.Thread(target=look_through) for _ in range(SEARCHERS)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        return found

    def _own(self):
        """(from, up to) of Kodi's program in its memory: its objects begin with a place in there."""
        if not self._program:
            name = os.readlink("/proc/%d/exe" % self.pid)
            with open("/proc/%d/maps" % self.pid) as maps:
                parts = [line.split(None, 1)[0].split("-") for line in maps if line.rstrip().endswith(name)]
            self._program = min((int(start, 16) for start, _ in parts), default=0), max((int(end, 16) for _, end in parts), default=0)
        return self._program

    def _words(self, data):
        return struct.unpack("<%d%s" % (len(data) // (8 if self.wide else 4), "Q" if self.wide else "I"),
                             data[: len(data) & (~7 if self.wide else ~3)])

    def _at_work(self):
        """Where the stacks of the threads that fill a buffer are at; None if there is no such thread."""
        there, folder = None, "/proc/%d/task" % self.pid
        for thread in os.listdir(folder):
            try:
                with open("%s/%s/comm" % (folder, thread)) as file:
                    if file.read().strip() != DOWNLOADER:
                        continue
                there = there or []
                for _ in range(20):
                    with open("%s/%s/syscall" % (folder, thread)) as file:
                        told = file.read().split()
                    if len(told) > 2:  # else it is running just now
                        there.append(int(told[-2], 16))
                        break
                    time.sleep(0.001)
            except (OSError, ValueError):  # it ended meanwhile
                pass
        return there

    def direct(self):
        """Where such notes are, by way of the threads that fill the buffers: hundreds of megabytes need not be gone through
        then. What a thread is at leads to who fills the buffer, that one to the buffer, or to the pair of them of which one is
        in use. [] if it leads nowhere, None if there is no such thread."""
        at_work = self._at_work()
        if at_work is None:
            return None
        (begin, end), found, seen, level, name = self._own(), [], set(), [], DOWNLOADER.encode() + b"\0"
        for at in {each for at in at_work for each in self._words(self.read(at, STACK)) if each > PIECE}:
            data = self.read(at, OBJECT)
            hit = data.find(name)
            if hit >= 0:  # in line with what it is part of
                level += self._words(self.read(at + hit & ~7, AFTER))
        for _ in range(2):
            further = []
            for at in level:
                if at in seen or at & 3 or at < PIECE:
                    continue
                seen.add(at)
                data = self.read(at, INNER)
                words = self._words(data)
                if not words or not begin <= words[0] < end:
                    continue
                for mark in self._marks:
                    hit = data.find(mark, self._lead)
                    if hit >= 0 and at + hit - self._lead not in found and self._whole(at + hit - self._lead):
                        found.append(at + hit - self._lead)
                further += words[1:]
            level = further
        return found

    def _whole(self, at):
        """Whether these are such notes, and the buffer is there."""
        notes = self.notes(at)
        if len(notes) < self._notes.size:
            return False
        low, high, read, where, size, _ = self._notes.unpack(notes)
        return size in self._sizes and 0 <= low <= read <= high <= low + size and all(self.read(each, 1) for each in (where, where + size - 1))

    def search(self, pieces):
        """Where in these such notes are."""
        found = [at - self._lead for _, at, _ in self.hits(pieces, self._marks)]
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
        return self.read(at or self.at, self._notes.size)

    def look(self, at=None):
        """(from, up to): which part of the file is sure to be there; None if it is none any more."""
        for pause in PAUSES:
            if pause:
                time.sleep(pause)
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
        first = self.read(self._where + at, min(count, self.size - at))
        return first + self.read(self._where, count - len(first)) if len(first) < count else first

    def into(self, view, position):
        """Put as much of the file as that is long there: how much there was."""
        at = position % self.size
        first = min(len(view), self.size - at)
        try:
            copied = os.preadv(self._mem, [view[:first]], self._where + at)
            return copied + os.preadv(self._mem, [view[first:]], self._where) if copied == first < len(view) else copied
        except OSError:  # not there any more
            return 0

    def left(self, position, count):
        """What the buffer has at that place, be it of an older part of the file, and its (from, up to) right after."""
        return self.data(position, count), self.look()


class Kept(Shelf, Ring):
    """The same, what Kodi reads put aside at once: for the sound, which is gone through packet by packet."""

    def __init__(self, pid, size):
        super().__init__(pid, size)
        self.begin(Ring(pid, size), room_to_spare)


class Sound:
    """The packets of the film's tracks, in the order they have in the file."""

    def __init__(self):
        self.lock = threading.Lock()
        self._tracks = {}  # number: (places in the file, times, packets)
        self._past = self._further = None  # what was dropped: up to when, before the picture; (since when, a place before it), after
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
        if self._further:  # it comes once more with what was dropped before it: else there were a hole
            return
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
        self._past = self._further = None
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
                if first:
                    self._past = max(self._past or 0.0, lists[1][first - 1])
                if last < len(lists[1]):
                    since = lists[1][last], lists[0][bisect.bisect_left(lists[1], lists[1][last] - AROUND)]
                    self._further = tuple(map(min, since, self._further or since))
                for each in lists:
                    del each[last:]
                    del each[:first]

    def lacks(self, clock):
        """The place in the file from which on it is to be gone through once more, as something was dropped that is needed now; None
        if nothing was. For the same thread."""
        if self._past is not None and clock - RUN_UP < self._past:
            self.cut(0)
            return 0
        if self._further and clock + SOON > self._further[0]:
            place, self._further = self._further[1], None
            return place
        return None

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

    def again(self, since=0):
        for reader in self._readers:
            reader.again(since)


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
            # Seen again each time: a part before it may still come, after a seek. So one well after the moment asked for
            # is only begun with once it is about to be heard: it may be from before that seek.
            if not after or after[1] > (self.feed_to() if place is not None or after[1] < start + LATE else self.clock + LATE):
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


class Follower(threading.Thread):
    """Finds the buffer and goes along with it. The sound is taken from it, or else what `reader` does, with a
    store of its own in the place of `sound` (tapfilm.py)."""

    def __init__(self, pid, size, sound, logs, reader=AnyReader, patience=GIVE_UP, ring=Ring):
        super().__init__(daemon=True)
        self._ring, self._sound, self._logs = ring(pid, size), sound, logs
        self._reader, self._patience = reader(self._ring, sound), patience
        self.over = False  # whether to stop
        self.quiet = lambda: False  # whether not to search for now: it is not needed, and takes the box some work
        self.clock = self._clock_moved = None
        self.sure = False  # the buffer was seen in use: what is left of an old one looks the same
        self._taken_at = self._searched_at = 0.0
        self._fruitless = 0  # searches in a row that found no other buffer in use
        self._rest = []  # the less likely places still to be searched
        self._search = self._met = self._met_at = None  # a thread that looks for another buffer, and what it met: {place: (from, up to)}
        self._others = {}  # buffers that are not the one in use: {place: their notes when last seen}
        self._notes, self._used = b"", 0.0  # of the one in use, and when they last changed
        self.began = self.sought = time.monotonic()  # the latter: when the film's time last jumped
        self._lacking = None  # since when a part of the film is missing
        self.asks = None  # which one is to be read again
        self._asked = False

    def told(self, clock):
        if clock != self.clock:
            if self.clock is not None and not 0.0 < clock - self.clock < SEEK:
                self.sought = time.monotonic()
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
        if isinstance(self._ring, Kept):
            _hurry()
        while not self.over:
            if self._ring.at is None and not self._find():
                if not self.over and not self.quiet():
                    self._logs.append("Kodi keeps nothing of this film in its memory: not shown")
                return
            self._change_over()
            if not self._reader.step():
                self._ring.at = None
                self._reader.forget()
                self.began = time.monotonic()  # to be looked for as at first
                continue
            now = time.monotonic()
            if self.quiet():
                self.began = now
            self._look_for_gaps(now)
            self.sure = self.sure or self._reader.moved > self._taken_at
            early = now - self.sought < STILL or not self._reader.found
            # Nothing new, as when the rest of the film is all there already: each search of
            # Kodi's memory takes a tenth of a second or so, so they come further and further apart.
            pause = self._pause() * (1 if early else 2 ** min(self._fruitless, FRUITLESS))
            if self._search:
                self._look_at_met()
            elif (not self.sure or early and now - self._used > QUIET) and now - self._searched_at > pause and not self.quiet():
                self._search = threading.Thread(target=self._look_beside, args=(self._ring.at,), daemon=True)
                self._search.start()
            elif self.sure:
                self._fruitless = 0
            if not told and self._reader.found:
                told = True
                took = now - self.began
                self._logs.append("the film is found in Kodi's memory after %.1f s" % took)
            elif not told and now - self.began > self._patience:
                self._logs.append("what is streamed is no kind of film that can be read: not shown")
                return
            if self._reader.missed != missed and now - missed_at > 10.0:
                missed, missed_at = self._reader.missed, now
                self._logs.append("Kodi was quicker, %d times so far" % missed)
            lacks = None if self.clock is None else self._sound.lacks(self.clock)
            if lacks is not None:
                self._reader.again(lacks)
            if self.clock is not None and now - trimmed > 1.0:
                trimmed = now
                self._sound.trim(self.clock)
                # The picture goes on, but nothing comes in: is it still that buffer?
                if now - self._reader.moved > STILL and now - self._clock_moved < 1.0:
                    self.sure, self._taken_at = False, now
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
            if before and self._used < now:
                self._ring.at = at
                del self._others[at]
                self._others[own] = self._notes
                self._notes, self._used = notes, now
                return
            if not self._reader.found:  # an index may have been read from it meanwhile
                self._ring.at = at
                self._reader.step()
                self._ring.at = own

    def _look_beside(self, own):
        """Look for another buffer than that one, once, in a thread beside: going along with the one there is must not be
        held up. It may be made use of again meanwhile, all at once, as after a seek: there is no need of another then."""
        self._met, found, notes = None, self._ring.direct(), self._ring.notes(own)
        if not found:
            found = []
            self._rest = self._rest or self._ring.places(False)[::-1]
            pieces = self._ring.places(True) + self._rest[-BIT:]
            for first in range(0, len(pieces), FEW):
                found += self._ring.search(pieces[first : first + FEW])
                if self.over or self._ring.notes(own) != notes:
                    return
            del self._rest[-BIT:]
        met = {at: Ring.look(self._ring, at) for at in set(found) - {own}}
        self._met = {at: before for at, before in met.items() if before}

    def _look_at_met(self):
        """Go on with what that thread met, if it is in use."""
        if self._search.is_alive():
            return
        now, met = time.monotonic(), self._met or {}
        if self._met_at is None:
            self._met_at = now
        for at, before in met.items():
            if at != self._ring.at and self._ring.look(at) not in (before, None):
                self._take(at, True)
                self._fruitless = -1
                met = {}
                break
        if met and now - self._met_at < WATCHED:
            return
        for at, before in met.items():
            if before[1] and at != self._ring.at:
                self._others.setdefault(at, b"")
        self._fruitless += 1
        self._search = self._met = self._met_at = None
        self._searched_at = now

    def _find(self):
        """Look for the buffer."""
        if self._search:
            self._search.join()
            self._search = self._met = self._met_at = None
        while not self.over and not self.quiet():
            still = {}
            for at in set(self._met_at_all()):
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
            # None changes: the film may be paused, or the buffer full for the moment.
            if len(still) == 1 or still and time.monotonic() - self.began > STILL:
                return self._take(max(still, key=lambda at: still[at][1]))
            if time.monotonic() - self.began > self._patience:
                return False
            time.sleep(self._pause())
        return False

    def _met_at_all(self):
        """Where notes are, of buffers in use or not."""
        found = self._ring.direct()
        if found:
            return found
        # All of its memory would take seconds, and the buffer has to be met early. The heap, which is first there,
        # is some threads' own as well: those have no such megabytes.
        found, self._rest = [], self._rest or self._ring.places(False)[::-1]
        pieces = self._ring.places(True) + self._rest[-BIT:]
        for first in range(0, len(pieces), FEW):
            found += self._ring.search(pieces[first : first + FEW])
            if self.over:
                return []
            straight = self._ring.direct()  # there meanwhile, as while Kodi opens the film
            if straight:
                return straight
        del self._rest[-BIT:]
        return found

    def _pause(self):
        """Seconds between two searches: what is found at all nearly always is soon."""
        return min(1.0, max(0.05, (time.monotonic() - self.began) / 20))

    def _take(self, at, sure=False):
        if at != self._ring.at:
            self.sure = False
            if self._ring.at:
                self._others[self._ring.at] = self._ring.notes()
            self._others.pop(at, None)
            self._ring.at = at
            self._reader.forget()
            self._sound.cut(0)
            self._reader.step()
            self._taken_at = time.monotonic()
        self.sure = sure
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
    try:
        follower = Follower(int(pid), int(size), sound, logs, ring=Kept)
    except OSError:  # no memory for another process
        follower = Follower(int(pid), int(size), sound, logs)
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