"""The video of a streamed film, given to the pages of the picture's analysis as film.py gives a file's.

Opened a second time, such a film would be downloaded twice. So the web page's process looks into what Kodi itself
has downloaded, as is done for the sound (tap.py): only ever reading, and only while a page asks for the film. There the
pictures wait for the decoder, some seconds or minutes of them: the pages take them from that queue (tapqueue.py).

Right after a jump in the film the first ones do not wait: they are taken from Kodi's buffer, where the film goes by as it is
in the file. So is all of it where the queue cannot be found. What goes by there is put aside then, for the pages to take,
seconds ahead of the picture, or minutes: a page that comes in the middle of a film has it from a moment on that is still to
come, and is told which. Of the file itself no more than its start is read a second time, through Kodi, and only if it is gone.
"""

import bisect
import io
import threading
import time
from array import array
from itertools import accumulate

import film
from hevc import Unknown
from mkvaudio import MkvFile
from mp4audio import FIRST_BOXES, Mp4File, tracks_of
from tapmkv import PIECE, MkvReader
from tapmp4 import Mp4Reader, Samples, _numbers
from tapqueue import Queue, with_lengths
from tapread import WINDOW, Reader
from tsaudio import HEAD, TsError
from tsvideo import Assembler, _File

LEAST, MOST = 32 << 20, 384 << 20  # bytes of pictures put aside, at most: a quarter of the memory that is free, between these
LOW = 1 << 20  # of the buffer: read up to so little, it is read
FURTHER = 4 << 20  # bytes for which room is made then at once
PATIENCE = 6.0  # seconds of looking for the pictures a page asks for
SEARCH = 25.0  # and for the buffer
CATCH_UP = 2.0  # seconds in which all that is there should be gone through
AFTER = 0.5  # seconds after a jump in which what Kodi had before may still be there
SURE = 1.0  # seconds within which a buffer in use is seen to be
FAR = 240.0  # seconds until the first picture there is after which it is no use to wait for it
WORTH = 2.5  # seconds of them it is worth to wait for
NEAR = 0.3  # seconds until the first there is, for a page not to look elsewhere
BEHIND = 1.0  # seconds before the film's time from which on pictures are kept, at least
ASLEEP, LITTLE = 1.5, 3.0  # a page that took nothing for so many seconds, though it has no more than so many ahead
LEAP = 2.0  # seconds by which the film's time is another at once, if it was sought: less is a clock put right
ACTIVE = 5.0  # seconds after a jump in which the buffer is made use of though there is the queue
MEANWHILE = 96 << 20  # bytes put aside then, at most
WITHOUT = 15.0  # seconds without any page after which the buffer is left alone
AT_START = 4.0  # seconds of the film within which its start may still be in the buffer
SOME = 1 << 16  # bytes looked at to tell one film from another


def _spare(own=0):
    """Bytes that may be put aside, `own` of them being so already."""
    try:
        with open("/proc/meminfo", encoding="ascii") as file:
            free = next(int(line.split()[1]) << 10 for line in file if line.startswith("MemAvailable"))
    except (OSError, StopIteration, ValueError):
        return LEAST
    return max(LEAST, min(MOST, (free + own) // 4))


class Later(Unknown):
    """Not to be had now, though it may be in a while."""

    again = True


# ---- the pictures put aside


class _Run:
    """Some that follow one another without a hole."""

    def __init__(self, place, since):
        self.place, self.end, self.last = place, place, 0  # where in the file it begins, and the last there is; its number
        self.keys = []  # (number, when) of those that need no other
        self.times, self.places = [], []  # when, and where in the file, of all of them that ever were
        self.since = self.until = since  # seconds
        self.over = False


class Pictures:
    """In the order they are decoded. One thread puts them here, in place of tap.Sound: each page's takes them from it."""

    def __init__(self):
        self.news = threading.Condition()
        self.made = lambda data: (False, None, data)  # what hevc.Stream.picture() makes of one
        self.number = None  # the video track's
        self.told = ()  # as Sound has it: tracks of sound, none here
        self._all, self._first, self._size = [], 0, 0  # (run, when, what was made of it), the first one's number, bytes
        self._runs = []
        self._gone = []  # for each page: [the number of the next one it takes, when it took the last]
        self._clock = 0.0  # the film's time
        self._most = _spare()
        self.going = lambda: True  # whether more may come
        self.limit = MOST  # bytes of them, whatever there is room for

    # ---- for the one that reads
    def wants(self, number, _):
        return number == self.number

    def add(self, _, place, when, data):
        """`when` is None for one that does not tell (film.Given): about when is good enough here."""
        made = first, _, data = self.made(data)
        with self.news:
            run = self._runs[-1] if self._runs else None
            if not run or run.over:
                if not first:  # it goes with what is not there
                    return
                run = _Run(place, when or 0.0)
                self._runs.append(run)
            run.last = self._first + len(self._all)
            about = run.until + 0.04 if when is None else when
            if first:
                run.keys.append((run.last, about))
                run.times.append(about)
                run.places.append(place)
            run.until, run.end = max(run.until, about), place
            self._all.append((run, when, made))
            self._size += len(data)
            self.news.notify_all()

    def hole(self):
        """What comes next does not follow what is there."""
        with self.news:
            if self._runs and not self._runs[-1].over:
                self._runs[-1].over = True
                self.news.notify_all()

    def cut(self, _):
        self.hole()

    def clear(self):
        with self.news:
            self._drop(self._first + len(self._all))
            for run in self._runs:
                run.over = True
            self._runs = []
            self.news.notify_all()

    def lacks(self, _):
        """Nothing that is still needed is ever dropped (tap.Sound)."""

    def trim(self, clock):
        """Drop what the film is past, whether a page had it or not."""
        with self.news:
            keep, self._clock, self._most = self._first, clock, min(self.limit, _spare(self._size))
            for run in self._runs:
                if run.over and (run.until < clock - BEHIND or run.since > clock + FAR):  # the last: sought away from
                    keep = run.last + 1
                    continue
                passed = bisect.bisect_right([when for _, when in run.keys], clock - BEHIND)
                if passed:
                    keep = run.keys[passed - 1][0]
                break
            self._drop(keep)

    def room(self, hurry):
        """Bytes there is room for; in a hurry, more is made: what all pages have had goes."""
        with self.news:
            if hurry and self._size > self._most - FURTHER:
                last, number, size = min((gone[0] for gone in self._gone if self._takes(*gone)), default=1 << 62), self._first, self._size
                for _, _, made in self._all:
                    if number >= last or size <= self._most - FURTHER:
                        break
                    number, size = number + 1, size - len(made[2])
                self._drop(number)
            return max(0, self._most - self._size)

    def _takes(self, number, since):
        """Whether a page still takes what comes. A tablet that fell asleep must not hold up the others."""
        if number < self._first:
            return False
        if number == self._first + len(self._all) or time.monotonic() - since < ASLEEP:
            return True
        return (self._all[number - self._first][1] or 0.0) > self._clock + LITTLE

    def _drop(self, before):
        """All before that number. With the lock."""
        count = max(0, min(before - self._first, len(self._all)))
        self._size -= sum(len(made[2]) for _, _, made in self._all[:count])
        del self._all[:count]
        self._first += count
        for run in self._runs:
            while run.keys and run.keys[0][0] < self._first:
                run.keys.pop(0)
        self._runs = [run for run in self._runs if run.last >= self._first or not run.over]

    # ---- for the pages
    @property
    def until(self):
        """When the last there is so far is shown."""
        with self.news:
            return self._runs[-1].until if self._runs and not self._runs[-1].over else 0.0

    def begin(self, start):
        """(number, when) of the one to begin with for that moment: the last before it that needs no other, else the next
        after it, if it goes on for a while. None while there is none."""
        with self.news:
            for run in reversed(self._runs):
                before = bisect.bisect_right([when for _, when in run.keys], start + 0.02)
                if before and run.until > start + (0.3 if run.over else -3.0):
                    return run.keys[before - 1]
            after = [run.keys[0] for run in self._runs if run.keys and start < run.keys[0][1] < start + FAR and (not run.over or run.until > run.keys[0][1] + WORTH)]
            return min(after, key=lambda key: key[1], default=None)

    def was(self, start):
        """Where in the file the one to begin with for that moment is, if it was here before; else None."""
        with self.news:
            run = self._runs[-1] if self._runs else None
            before = bisect.bisect_right(run.times, start + 0.02) if run and not run.over else 0
            return run.places[before - 1] if before else None

    @property
    def pages(self):
        return len(self._gone)

    def speed(self):
        """Bytes a second of the film there are in the file."""
        with self.news:
            run = max(self._runs, key=lambda run: run.until - run.since, default=None)
            return (run.end - run.place) / (run.until - run.since) if run and run.until > run.since + 1 else 0

    def following(self, number):
        """(when, what was made) of each from that one on, up to where one is missing."""
        gone = [number, time.monotonic()]
        with self.news:
            self._gone.append(gone)
            run = self._all[number - self._first][0] if self._first <= number < self._first + len(self._all) else None
        try:
            while run:
                with self.news:
                    while number >= self._first + len(self._all) and not run.over:
                        if not self.going():
                            return
                        self.news.wait(1.0)
                    if not self._first <= number < self._first + len(self._all):
                        return
                    own, when, made = self._all[number - self._first]
                    if own is not run:
                        return
                    number += 1
                    gone[:] = number, time.monotonic()
                yield when, made
        finally:
            with self.news:
                self._gone.remove(gone)


# ---- the readers


class _Paced:
    """The buffer, with no more to be read in it than there is room for."""

    def __init__(self, ring, pictures):
        self._ring, self._pictures = ring, pictures
        self.at = self._upto = self.low = self.high = 0  # how far it was read, may be read, and what there is
        self.jumped = 0.0  # when it last went on elsewhere
        self.idle = lambda: False  # whether nothing of it is wanted

    @property
    def size(self):
        return self._ring.size

    def data(self, at, count):
        return self._ring.data(at, count)

    def look(self):
        part = self._ring.look()
        if part is None:
            return None
        if self.high and not part[0] <= self.high <= part[1]:
            self.jumped = time.monotonic()
        low, high = self.low, self.high = part
        if not low <= self._upto <= high:  # it went on elsewhere
            self._upto = low
        at = min(self.at, high) if low <= self.at else low
        room = self._pictures.room(at < high and at - low < self.size // 4)  # it is about to be written over
        self._upto = min(high, max(self._upto, at + room))
        return low, self._upto


class MkvPictures(MkvReader):
    window = PIECE

    def __init__(self, ring, pictures, head):
        super().__init__(ring, pictures)
        self._track, self._scale = head.track, head.scale

    def _lose(self, since):
        super()._lose(since)
        self._sound.hole()

    def _block(self, number, place, data):
        when = (self._time + int.from_bytes(data[:2], "big", signed=True)) * self._scale
        for frame in MkvFile._unlace(memoryview(data)[3:], data[2] >> 1 & 3):  # its bytes are copied once less so
            self._sound.add(number, place, when, self._track.frame(frame))


class _Shown(Samples):
    """Those of a video: told when they are shown, not when they are decoded."""

    def __init__(self, track):
        super().__init__(track)
        later = _numbers(track._tables[b"ctts"][0], "i", each=2) if b"ctts" in track._tables else ()
        self._from = array("I", accumulate(later[:-2:2], initial=0))
        self._later = later[1::2] or array("i", (0,))

    def when(self, sample):
        return super().when(sample) + self._later[bisect.bisect_right(self._from, sample) - 1] / self.scale


class Mp4Pictures(Mp4Reader):
    window, samples = PIECE, _Shown

    def __init__(self, ring, pictures, head):
        super().__init__(ring, pictures)
        self.counts = lambda track: track.number == head.track.number
        if not self._understand(memoryview(head.index)):
            raise Unknown("its index cannot be read")

    def _lose(self, since):
        super()._lose(since)
        self._sound.hole()


class TsPictures(Reader):
    window = PIECE

    def __init__(self, ring, pictures, head):
        super().__init__(ring, pictures)
        self._head, self._whole, self._begun = head, None, 0  # what puts them together, and where the one under way begins

    def _lose(self, since):
        super()._lose(since)
        self._sound.hole()

    def _begin(self):
        if self._high > max(self._low, self._searched):  # anywhere will do
            self._at = self._begun = max(self._low, self._searched)
            self._whole = Assembler(self._head.kind, self._head.track.number, self._head.start)

    def _go_on(self):
        while self._at < self._high:
            data, at = self._bytes(self._at, PIECE), self._at
            self._at += len(data)
            self._put(self._whole.add(data), at)
        if self._at == self._head.size:
            self._put(self._whole.rest(), self._at)

    def _put(self, pictures, at):
        for when, picture in pictures:
            self.found = True
            self._sound.add(self._head.track.number, self._begun, None if when is None else when - self._head.start, picture)
            self._begun = at


# ---- the film's start


class _Kept(io.RawIOBase):
    """The file as far as the buffer still has it."""

    def __init__(self, ring):
        self._ring, self._at = ring, 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self._at

    def seek(self, offset, whence=0):
        if whence == 2:
            raise OSError("not known yet")
        self._at = offset + (self._at if whence else 0)
        return self._at

    def readinto(self, buffer):
        low, high = self._ring.look() or (0, 0)
        if not low <= self._at < high:
            raise OSError("not there")
        data = self._ring.data(self._at, min(len(buffer), high - self._at))
        low, high = self._ring.look() or (0, 0)
        if not low <= self._at <= self._at + len(data) <= high:
            raise OSError("not there any more")
        buffer[: len(data)] = data
        self._at += len(data)
        return len(data)


class _Track:
    """The video of a transport stream, told as those of the others are."""

    frame_seconds = 0.0

    def __init__(self, kind, number, data):
        """`data`: the stream's beginning. Its headers come again and again as a rule, but not always."""
        self.codec, self.number = next(name for name, each in film.KINDS.items() if each == kind), number
        stream = film.STREAMS[kind]()
        self.private = stream.box() if any(stream.learn(picture) for _, picture in Assembler(kind, number).add(data)) else b""


class Head:
    """What has to be known of the film, from its file's start."""

    def __init__(self, source):
        start = source.read(16)
        source.seek(0)
        self.duration = 0.0
        if start[:4] == b"\x1a\x45\xdf\xa3":
            told = MkvFile(source)
            self.reader, self.scale, self.duration = MkvPictures, told.scale / 1e9, told.duration
            tracks = [track for track in told.tracks if track.type == 1]
        elif start[4:8] in FIRST_BOXES:
            self.index = Mp4File.index(source)
            self.reader, tracks = Mp4Pictures, [track for track in tracks_of(self.index) if track.private]
        elif b"\x47" in (start[:1], start[4:5]):
            data = source.read(HEAD)
            told = _File(io.BytesIO(data))
            self.reader, self.start, tracks = TsPictures, told.start, [_Track(*each, data) for each in told.videos[:1]]
        else:
            raise Unknown("no kind of film that can be read")
        tracks = [track for track in tracks if track.codec in film.KINDS]
        if not tracks:
            raise Unknown("no HEVC nor H.264 video in it")
        self.track = tracks[0]
        self.kind, self.private, self.every = film.KINDS[self.track.codec], self.track.private, self.track.frame_seconds
        try:
            self.size = source.seek(0, 2)
        except OSError:
            self.size = 0

    def maker(self, marks=False):
        """What hevc.Stream.picture() makes of a picture; `marks`: of one as it is in the file, whatever its kind."""
        stream = film.STREAMS[self.kind](self.private)
        if marks and self.reader is TsPictures:
            return lambda data: stream.picture(with_lengths(data))
        return stream.picture if self.kind == "hevc" else lambda data: stream.picture(bytes(data))


def _start_of(door):
    """(a Head, "") of the file as Kodi reads it again, or (None, why not). No more of that is told than what kind of fault it
    was: there may be the film's link in it."""
    try:
        with film.open_told({"door": door}) as source:
            return Head(source), ""
    except (Unknown, TsError) as err:
        return None, str(err)
    except Exception as err:  # noqa: BLE001 - an odd file, or one that is not given twice
        return None, "its start cannot be read again: %s" % type(err).__name__


class _Video:
    """What the follower goes along with: a reader of the film's kind, once its start is known."""

    lacks = None

    def __init__(self, ring, pictures, clock, door, head):
        """`head`: that start, if it is known already."""
        self._ring, self._paced, self._pictures = ring, _Paced(ring, pictures), pictures
        self._clock, self._door, self._same = clock, door, None
        self._reader = self.head = None
        self.why = ""  # why there is none
        self.back = False  # whether all that is there is to be gone through once more
        self._moved = self._since = time.monotonic()
        self._asked, self._given, self._tried = False, head, 0  # whether Kodi reads that start again, it, and bytes of it there were at the last try
        self.met = False  # whether there is a buffer at all
        self._own, self._new, self._used = None, True, False  # which one, whether it was not looked at yet, and whether it was seen in use
        self.tell = lambda clock: None
        self.queued = lambda: False  # whether the queue is there as well

    def _ask(self):
        self._asked = True
        threading.Thread(target=self._read_start, daemon=True).start()

    def _read_start(self):
        self._given, self.why = _start_of(self._door)

    def _look_at_start(self):
        """Whether what has to be known of the film is."""
        if not self._given and not self._asked:
            low, high = self._ring.look() or (1, 0)
            late = low > 0 or high > 2 * HEAD or time.monotonic() - self._since > CATCH_UP
            if high < 2 * self._tried and not late:
                return False
            self._tried = max(high, SOME)
            try:
                self._given = Head(io.BufferedReader(_Kept(self._ring), SOME))
            except Exception:  # noqa: BLE001 - not all there, yet or any more
                if late:
                    self._ask()
        if self._given and not self._reader:
            head = self._given
            self._pictures.number, self._pictures.made = head.track.number, head.maker()
            self._reader = head.reader(self._paced, self._pictures, head)
            self.head = head
        return self._reader is not None

    @property
    def found(self):
        return self._reader is not None and self._reader.found

    @property
    def missed(self):
        return self._reader.missed if self._reader and not self.queued() else 0

    @property
    def jumped(self):
        """When the buffer last went on elsewhere in the film."""
        return self._paced.jumped

    @property
    def idle(self):
        """Whether nothing in the buffer is wanted."""
        return self._paced.idle

    @idle.setter
    def idle(self, how):
        self._paced.idle = how

    @property
    def behind(self):
        """Whether there is a good part to go through still."""
        return self._paced.high - self._paced.at > LOW

    @property
    def moved(self):
        """When there last was something new. All of the film being there, no more is waited for."""
        return time.monotonic() if self.head and self._paced.high >= self.head.size > 0 else self._moved

    def step(self):
        self.met = True
        if self._ring.at != self._own:
            if not self._used:  # it may have been left of another film
                self._pictures.clear()
            self._own, self._new, self._used, self._same = self._ring.at, True, False, None
        self.tell(self._clock())
        high, there = self._paced.high, True
        try:
            if self.why or not self._look_at_start():
                there = self._paced.look() is not None
            else:
                there = self._go_on()
        except (Unknown, TsError) as err:  # what there is of it cannot be given
            self.why = str(err)
            self._pictures.hole()
        if self._paced.high != high:
            self._moved, self._new, self._used = time.monotonic(), False, self._used or not self._new
        return there

    def _go_on(self):
        reader, paced = self._reader, self._paced
        if paced.idle():
            return paced.look() is not None
        if self.back:
            self.back = False
            self._pictures.clear()
            paced.at = paced.low
            reader.again()
        there = reader.step()
        paced.at = reader._at if reader._at is not None else max(reader._searched, paced.low)
        if self.head.size and paced.at >= self.head.size:
            self._pictures.hole()  # its end
        return there

    def same(self):
        """Whether what the buffer has is of this film, for one never seen in use: it may be left of another. Kodi reads a
        little of the film for that, once."""
        if self._same is None:
            self._same = False
            low, high = self._ring.look() or (0, 0)
            at = low + (high - low) // 2 & -SOME
            here = self._ring.data(at, SOME)
            try:
                with io.BufferedReader(film.Through(self._door), SOME) as source:
                    source.seek(at)
                    self._same = len(here) == SOME and source.read(SOME) == here
            except Exception:  # noqa: BLE001 - not to be told, then
                pass
        return self._same

    def go_back(self, place):
        """Read from there on once more, if the buffer still has it; whether it does."""
        self.back = place is not None and place - self._paced.low > WINDOW
        return self.back

    def forget(self):
        if self._reader:
            self._reader.forget()

    def again(self, since=0):
        pass

    def give(self, part, contents):
        pass


# ---- and for the web page's process


class _Said:
    """What the follower has to say, for Kodi's log."""

    def __init__(self, log):
        self.append = lambda text: log("picture analysis: " + text)


class Streamed:
    """A film that Kodi streams. Its queue is followed while a page takes the film, or its buffer."""

    def __init__(self, where, clock, log, sparse=False):
        """`where`: {"pid": Kodi's, "size": bytes of its buffer, "door": film.Door's name}; `clock()`: the film's time;
        `sparse`: only the pictures that need no other are wanted."""
        self._where, self._clock, self._log, self._sparse = where, clock, log, sparse
        self._lock, self._over, self._asked = threading.Lock(), False, 0.0
        self._head, self._why, self._learning = None, "", False  # the file's start, why there is none, and whether it is asked for
        self._queue = self._follower = self._video = self._pictures = None
        self._leapt = 0.0  # when the film's time last jumped
        self._none = self._told = False  # whether Kodi keeps nothing of it, and whether the log has that its queue is found

    # ---- what is followed
    def _start(self):
        """Have what is needed go on. With the lock."""
        import tap

        late = self._sparse or (self._clock() or 0.0) > AT_START
        if late and not self._head and not self._learning:  # it is long gone: no time to lose
            self._learning = True
            threading.Thread(target=self._learn, daemon=True).start()
        queue = self._queue
        if not queue or not queue.is_alive() and queue.found is not False:
            self._queue = queue = Queue(tap.Ring(self._where["pid"], self._where["size"]), self._clock, self._wanted, queue and queue.anchor)
            queue.sparse = self._sparse
            queue.start()
        # A few pictures can wait until they are in the queue: the buffer only if there is none.
        if (queue.found is False if self._sparse else queue.found is not None or not late and not self._head):
            if self._follower and not (self._follower.over or self._follower.is_alive() or self._video.met):
                self._none = True
            elif not self._none and (not self._follower or self._follower.over or not self._follower.is_alive()):
                self._follow()

    def _wanted(self):
        """Whether to look into the queue."""
        if self._queue.pages:
            self._asked = time.monotonic()
        return not self._over and time.monotonic() - self._asked < WITHOUT

    def _learn(self):
        self._head, self._why = _start_of(self._where["door"])

    def _follow(self):
        import tap

        pictures = self._pictures = Pictures()

        def reader(ring, _):
            self._video = _Video(ring, pictures, self._clock, self._where["door"], self._head)
            return self._video

        self._follower = follower = tap.Follower(self._where["pid"], self._where["size"], pictures, _Said(self._log), reader, 2 * ACTIVE if self._queue.found else SEARCH)
        began = time.monotonic()

        def tell(clock):
            if clock is not None:
                if follower.clock is not None and not -LEAP < clock - follower.clock < LEAP:
                    self._leapt = time.monotonic()
                follower.told(clock)
            if self._over or not pictures.pages and time.monotonic() - self._asked > WITHOUT:
                follower.over = True
                pictures.clear()
            elif pictures.pages:
                self._asked = time.monotonic()
            if self._video.queued():
                pictures.limit = MEANWHILE
                if idle():  # they are in the queue by now
                    pictures.hole()
                    if not pictures.pages:
                        pictures.clear()

        def idle():
            return self._video.queued() and time.monotonic() - max(self._leapt, self._video.jumped) > ACTIVE

        self._video.queued = lambda: bool(self._queue.found and self._head)
        self._video.tell, self._video.idle, pictures.going = tell, idle, follower.is_alive
        follower.quiet = lambda: idle() and time.monotonic() - began > ACTIVE
        follower.start()

    def _sought(self, now):
        """Whether the film's time jumped just now, so that what is wanted may be in the buffer only."""
        follower = self._follower
        return bool(follower and follower.is_alive()) and (self._jumped(now) or now - self._video.jumped < CATCH_UP)

    # ---- for the pages
    def at(self, start):
        """The film from about there on, for one page (film.Given); Unknown if it cannot be had."""
        began, back = time.monotonic(), []
        self._asked = began
        while True:
            now = time.monotonic()
            if self._over:
                raise Later("another film")
            with self._lock:
                self._start()
                queue, video = self._queue, self._video
            self._head = self._head or video and video.head
            if not self._head and (self._why or video and video.why):
                raise Unknown(self._why or video.why)
            found = None
            if queue.found and self._head:
                if not self._told:
                    self._told = True
                    self._log("picture analysis: the film's pictures are found in Kodi's queue after %.1f s" % queue.took)
                queue.made = queue.made or self._head.maker(True)
                found = queue.begin(start)
                if found and (found[1] <= start + NEAR or not self._sought(now)):
                    return _Given(self._head, queue, *found)
            elif self._none and queue.found is False:
                raise Unknown("Kodi keeps nothing of it in its memory")
            if self._follower and self._follower.is_alive():
                early = self._in_buffer(start, now, began, back)
                if early and (queue.found is False or early[1] <= start + NEAR or found and early[1] < found[1] - NEAR):
                    return _Given(self._head, self._pictures, *early)
            if found and now - began > SURE:
                return _Given(self._head, queue, *found)
            if now - began > PATIENCE:
                raise Later("not there yet")
            time.sleep(0.02)

    def _in_buffer(self, start, now, began, back):
        """What Pictures.begin() gives, once it can be counted on. `back`: whether its reader went back for this, for the next time."""
        follower, video, pictures = self._follower, self._video, self._pictures
        # What is wanted may come any moment. A page that has some more to show can wait for that a little longer.
        enough = max(SURE, min(PATIENCE - 2, start - (self._clock() or start) - 2))
        begin = video.head and not video.back and pictures.begin(start)
        if begin and not follower.sure and (now - began < SURE or not video.same()):
            begin = None
        # Sought back, to what was dropped here but not by Kodi?
        if video.head and not back and (not begin or begin[1] > start + 0.02) and video.go_back(pictures.was(start)):
            back.append(True)
        elif begin and not (pictures.until < start and now - began < (CATCH_UP if video.behind else enough) or begin[1] > start + 0.02 and self._jumped(now)):
            return begin
        return None

    def _jumped(self, now):
        """Whether the film's time just did, the follower may not know yet."""
        clock, known = self._clock(), self._follower.clock
        return now - self._follower.sought < AFTER or None not in (clock, known) and abs(clock - known) > 0.3

    def close(self):
        self._over = True
        if self._follower:
            self._follower.over = True
            self._pictures.clear()


class _Given(film.Given):
    looked_at = 13  # as many are there soon
    paced = False  # it is here already: the sooner a page has it, the less is kept there for it

    def __init__(self, head, pictures, number, since):
        self._taken, self._number, self._since = pictures, number, since
        self.size, self.duration = (head.size, head.duration) if head.duration and head.size else (pictures.speed(), 1.0)
        self._last = None  # what was made of the last one
        private = bytearray(head.private)
        if private:
            private[21 if head.kind == "hevc" else 4] |= 3  # what was made tells how long its units are on 4 bytes
        self._begin(head.kind, bytes(private), head.every)
        head.every = head.every or self.each / self.scale
        make = self.stream.picture  # what is not made yet: two fields put together, or one after others that are missing
        self.stream.picture = lambda data, *how: self._last if data is self._last[2] and not any(how) else make(data, *how)

    def _pictures(self, _):
        for when, self._last in self._taken.following(self._number):
            yield when, self._last[2]

    def told(self):
        return dict(super().told(), **{"from": round(self._since, 3)})

    def _begin_at(self, _):
        pictures = self._from_first(0.0)
        return next(pictures, None), pictures
