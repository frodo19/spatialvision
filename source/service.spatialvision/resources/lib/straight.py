"""The copy of the video's picture (capture.py), read where the chip has made it.

What the device gives by itself takes 26 ms of a fast core for each picture, however small it is: before it gives one, it
puts all of the 24 MB it has for copies out of the processor's caches. Read past those caches, a picture of 960 x 540 takes
4 ms, and one of 1920 x 1080 takes 18. So the device is only asked to make the copy. The chip tells when that is done
(BUSY), and where it is: each picture it works with is on a list (LIST), by what it is for and how large it is. That memory
is only read, while the device is open: it is the copy's until then.

It can give the video's own numbers as well, with a colour for two by two points: that is half as much to read. In two copies
(pair()), or each kind by itself (planes()), as a JPEG is made of them.

A box may lack any of this: then read() gives None, and the picture is had from the device as before.
"""

import contextlib
import ctypes
import mmap
import os
import re
import threading
import time

import filters

MEMORY = "/dev/mem"
BUSY = "/sys/class/ge2d/wq_status"  # what the chip still has to copy: nothing once it is done, nor before it begins
CALLS, ENDED = "/proc/interrupts", "/proc/irq/%s/spurious"  # by what number the chip calls once it is done, and how often it has
LIST = "/sys/class/amcanvas/canvas_pool_map"  # some of the list at each reading, then what follows
STATES = "/sys/class/amcanvas/canvas_pool_states"
MADE = 0x32  # the device's own number for « make a copy »
ALL, ORDER = 0x1020200, (0x1020040, 0x1020080, 0x1020000)  # the chip's numbers for all three at once, for how blue, how red and how light
EACH = 4  # bytes from one point to the next line's worth of them: what the device takes for these, though they have but one
LONG = 0.1  # seconds a copy may take, with a film that keeps the chip busy: some 5 to 17 ms else
REST = 0.5  # and that are waited before the device is closed, at most
PART = 1 << 21  # bytes one thread reads: a large picture waits for the memory, not for the processor, so several do
TRIED = 64  # places of a picture where it is compared with what the device has

_ENTRY = re.compile(r"cavas\[([0-9a-f]+)\].*?own=(\S*?),.*?oown=(\S*?),.*?addr=([0-9a-f]+),\s*s=(\d+) X (\d+)")


class Straight:
    """`ask`: makes the device's numbers (capture.py)."""

    def __init__(self, ask):
        self._ask, self._made, self._known, self._new = ask, ask(MADE), {}, True  # the last one: whether to learn a place first
        self._long = {}  # {what is asked for: how many seconds it took the last time}
        self._calls = self._since = None  # where its calls are counted, open; how many there were before the copy it is at, None without one
        self.of, self.mixed = None, False  # of the last in its own numbers: which of the video's pictures it is; whether it was of two
        self.size = None  # how large the copy it is at is
        self._apart = None  # what _split() works with: for each of its two threads (its first line, how many, what does it), and their room
        self._there = None  # pair()'s or planes()'s place as a part of this program's memory: (where the chip has it, its size, where it is here)
        try:
            self._c = ctypes.CDLL(None, use_errno=True)
            self._c.mmap64.restype = ctypes.c_void_p
            self._c.mmap64.argtypes = ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int64
            self._c.munmap.argtypes = ctypes.c_void_p, ctypes.c_size_t
            self._memory = os.open(MEMORY, os.O_RDONLY | os.O_SYNC)  # O_SYNC: past the caches
            for path in (LIST, STATES):
                with open(path) as file:
                    file.read()
            self._working()
            with open(CALLS) as file:
                its = re.search(r"^ *(\d+):.*\bge2d\b", file.read(), re.M)
            with contextlib.suppress(OSError):  # else it goes by BUSY alone
                self._calls = its and os.open(ENDED % its[1], os.O_RDONLY)
            self._copy = filters.copier()
            self.on = True
        except (OSError, AttributeError, TypeError):
            self.on = False

    def read(self, device, wide, high, name):
        """The picture the open `device` was told the size of, or None. `name`: tells how the chip names the memory the device
        has now, the same name for the same place; while the chip makes the copy."""
        if not self.on:
            return None
        self.size, began = (wide, high), self._make(device)
        try:
            its = name()
            where = its and (self._known.get(its) or self._where((3 * wide,), high))
            if not self._done(began, wide) or not where:
                return None
            data = self._bytes(where, 3 * wide * high)
            if its not in self._known:
                if not self._same(data, device):
                    self.on = False
                    return None
                self._known[its] = where
            return data
        except (OSError, ValueError):
            self.on = False
            return None

    def pair(self, device, wide, high, name, now=lambda: None, asked=lambda: None, first=(0, 0), colours=None):
        """The same picture in the video's own numbers: the brightnesses, then how blue and how red, half as many across and down.
        `name`: as for read(). `now`: which of its pictures the video is at. `asked`: called once nothing is left to ask for, so that
        there is no hurry any more. `first`: how blue and how red begin with that one across and down, where the chip has them further
        than the brightness is (capture.Camera). `colours`: how many of them across and down, where that is not half of the
        brightness's: as many as the decoder's own copy has (capture.colours_of()), so that each is its own.

        These are two copies, each of the picture that is there as it is asked for, and made at the same place, so the first is read
        before the second is asked for: should the video go on meanwhile, the light would be one picture's and the colours another's.
        So its pictures are counted, and such a copy is not given (`mixed`). The colours come first, for they are the fewest: in one
        copy, that small, with the brightnesses of such a picture (ALL). To have all as large as that takes twice the memory's
        time, and with some films the graphics chip then has too little of it. Where they are to be the decoder's own, twice as many
        lines are asked for and every other one is read: see planes()."""
        self.mixed, (across, down), each = False, colours or (wide // 2, high // 2), 2 if colours else 1
        try:
            its = self._found(device, wide, high, name)
            if its is None:
                return None
            began, self.of = self._ask_for(device, ALL, across, each * down), now()
            at = self._stays_at(its or name(), began, max(wide * high, across * each * down))
            if not at or not self._done(began, (ALL, across)):
                return None
            data = bytes(wide * high + 2 * across * down)
            to = ctypes.cast(data, ctypes.c_void_p).value
            self._split(to + wide * high, at, across, down, *first, each)
            began = self._ask_for(device, ORDER[2], wide, high)
            self.mixed = now() != self.of
            asked()
            if not self._done(began, (ORDER[2], wide)) or self.mixed:
                return None
            self._lines(to, at, wide, high)
            return data
        except (OSError, ValueError):
            self.on = False
            return None

    def _split(self, to, at, across, down, x, y, each=1):
        """The colours of a copy of ALL, which has them point by point, how red first, then how blue, then how light: all that is how
        blue, then all that is how red, from the point `x` and the line `y` on, one line in `each`. Two threads take half of it each,
        in one go: they would have to wait for the others of this program between two."""
        if self._apart is None:
            half = (down - y) // 2
            self._apart = [[(first, lines, filters.splitter(across, lines)) for first, lines in ((0, half), (half, down - y - half))], ctypes.create_string_buffer(4 * across * down + 3)]
        parts, near = self._apart
        apart = each * EACH * across  # from one line to the next that is read
        at, points = at + y * apart + 3 * x, ctypes.addressof(near)
        light, there = points + 3 * across * down, across * (down - y)

        def part(first, lines, split):
            here = points + 3 * across * first
            self._copy(here, 3 * across, at + first * apart, apart, 3 * across, lines)
            if split:
                split(here, to + across * (down + first), to + across * first, light + across * first)

        other = threading.Thread(target=part, args=parts[1])
        other.start()
        try:
            part(*parts[0])
        finally:
            other.join()
        for k, plane in enumerate((to, to + across * down)):
            if None in [split for _, _, split in parts]:
                ctypes.memmove(plane, near.raw[1 - k : 3 * there : 3], there)
            if x:  # beside the last point of each line it has that one again, as below the last line
                points = memoryview((ctypes.c_ubyte * there).from_address(plane)).cast("B")
                for column in range(across - x, across):
                    points[column::across] = points[across - x - 1 :: across]
            for line in range(down - y, down):
                ctypes.memmove(plane + line * across, plane + (down - y - 1) * across, across)

    def planes(self, device, wide, high, name, now=lambda: None, asked=lambda: None, first=(0, 0)):
        """The same in three copies, as pair() has two. `first`: the point across, of the colours, and the line down, of the brightness.

        How blue and how red are asked for with twice as many lines: made smaller that way too, the chip would mix two lines and
        be one too high. Each line is there twice then: every other one is read."""
        self.mixed, across, down = False, wide // 2, high // 2
        try:
            its = self._found(device, wide, high, name)
            if its is None:
                return None
            data = bytes(wide * high * 3 // 2)
            to = ctypes.cast(data, ctypes.c_void_p).value
            for number, kind in enumerate(ORDER):
                began = self._ask_for(device, kind, *((across, high) if number < 2 else (wide, high)))
                if number == 0:
                    self.of = now()
                    at = self._stays_at(its or name(), began, wide * high)
                    if not at:
                        return None
                else:
                    self.mixed = self.mixed or now() != self.of
                    if number == 2:
                        asked()
                if not self._done(began, (kind, wide)) or self.mixed:
                    return None
                if number < 2:
                    self._colours(to + wide * high + number * across * down, at, across, down, *first)
                else:
                    self._lines(to, at, wide, high)
            return data
        except (OSError, ValueError):
            self.on = False
            return None

    def _found(self, device, wide, high, name):
        """Its name if it has been looked for, "" if that is not needed any more, None if that memory was not found."""
        if not self._new:
            return ""
        self.size = wide, high  # what the device was told when it was opened
        its = name()
        if its not in self._known and not self.read(device, wide, high, lambda: its):  # it finds out where that is
            return None
        self._new = False
        return its

    def _ask_for(self, device, kind, wide, high):
        import fcntl

        self.size = wide, high
        for what, value in ((1, kind), (2, wide), (3, high)):
            fcntl.ioctl(device, self._ask(what), value)
        return self._make(device)

    def _stays_at(self, its, began, points):
        """Where the copy asked for is, None if that is not known any more."""
        if its in self._known:
            return self._stays(self._known[its], EACH * points)
        self._done(began)  # it is not to be left to write where nothing is any more
        self._new = True
        return None

    def _colours(self, to, at, across, down, x, y):
        """One of the two, from the point `x` and the line `y` on."""
        line, there = EACH * across, down - y // 2
        self._copy(to, across, at + y * line + x, 2 * line, across - x, there)
        if x:  # beside the last point of each line it has that one again, as below the last line
            self._copy(to + across - x, across, to + across - x - 1, across, x, there)
        for k in range(there, down):
            ctypes.memmove(to + k * across, to + (there - 1) * across, across)

    def _lines(self, to, at, wide, high):
        """The brightnesses: two threads read half of them each, for it is the memory that is waited for."""
        half = high // 2
        other = threading.Thread(target=self._copy, args=(to + half * wide, wide, at + half * EACH * wide, EACH * wide, wide, high - half))
        other.start()
        try:
            self._copy(to, wide, at, EACH * wide, wide, half)
        finally:
            other.join()

    @staticmethod
    def _working():
        """Whether the chip still has something to copy. That file is opened each time: one kept open, once read empty, is
        empty for ever with the box's kernel (its seq_file.c goes on from where it was, even when asked for the start)."""
        file = os.open(BUSY, os.O_RDONLY)
        try:
            return bool(os.read(file, 64).strip())
        finally:
            os.close(file)

    def _make(self, device):
        """Have the chip make the copy that was told: since when it is at it."""
        import fcntl

        self._since, began = self._ended(), time.monotonic()
        fcntl.ioctl(device, self._made, 500)
        return began

    def _ended(self):
        """How many copies the chip has made so far, None if this box does not tell."""
        if self._calls is None:
            return None
        return int(os.pread(self._calls, 64, 0).split()[1])  # never empty: it may stay open, unlike BUSY

    def _busy(self):
        """Whether it is at the last copy asked for, or has not even begun: what it still has to do is not told as long as that takes."""
        return self._since is not None and self._ended() == self._since or self._working()

    def _done(self, began, what=None):
        """Wait until the chip is: a little less than it took the last time for `what`, then looking again and again. Was it done by the
        first look already, nobody knows since when: that much less, the next time."""
        time.sleep(max(0.0, began + self._long.get(what, 0.0025) - 0.0005 - time.monotonic()))
        looks = 0
        while True:
            looks += 1
            busy, took = self._busy(), time.monotonic() - began
            if not busy:
                self._since = None
                self._long[what] = took if looks > 1 else max(0.001, min(took, self._long.get(what, took)) - 0.001)
                return True
            if took > LONG:
                return False
            time.sleep(0.0003)

    def rest(self):
        """Before the device is closed: the memory it copies to is another's then. Wait until the chip has nothing left to copy,
        and have no part in that memory any more."""
        self._leave()
        end = time.monotonic() + REST
        with contextlib.suppress(OSError, AttributeError):  # where it does not tell, the device has made the copy itself
            while self._busy() and time.monotonic() < end:
                time.sleep(0.001)
        self._since = None

    def place(self):
        """A name for where the copy just asked for is made, by that address."""
        wide, high = self.size
        where = self._where((3 * wide, EACH * wide), high)
        return where and "at %x" % where

    @staticmethod
    def _where(across, high):
        """The address of the copy just asked for: the last on the list that is the device's, and of one of those sizes."""
        with open(STATES) as file:
            following = int(re.search(r"next_alloced_index: *(\d+)", file.read()).group(1))
        found, seen = {}, 0
        while seen < 16 and len(found) < 256:
            seen += 1
            with open(LIST) as file:
                for line in file:
                    entry = _ENTRY.search(line)
                    if entry:
                        found[int(entry[1], 16)] = entry
        ours = [(-(following - 1 - number) % 256, entry) for number, entry in found.items()
                if "amvideocap" in entry[2] + entry[3] and int(entry[5]) in across and int(entry[6]) == high]
        where = int(max(ours, key=lambda each: each[0] or 256)[1][4], 16) if ours else 0
        return where if where % mmap.PAGESIZE == 0 else 0

    @staticmethod
    def _pages(size):
        return -(-size // mmap.PAGESIZE) * mmap.PAGESIZE

    def _seen(self, where, size):
        """That memory, as a part of this program's: its address there."""
        at = self._c.mmap64(None, self._pages(size), mmap.PROT_READ, mmap.MAP_SHARED, self._memory, where)
        if at is None or at == ctypes.c_void_p(-1).value:
            raise OSError(ctypes.get_errno(), "the picture's memory cannot be read")
        return at

    def _stays(self, where, size):
        """The same, for as long as the device is open: it takes 5 to 10 ms to have it, next to a film."""
        if not self._there or self._there[:2] != (where, size):
            self._leave()
            self._there = where, size, self._seen(where, size)
        return self._there[2]

    def _leave(self):
        its, self._there = self._there, None
        if its:
            self._c.munmap(its[2], self._pages(its[1]))

    def _bytes(self, where, size):
        at = self._seen(where, size)
        try:
            data = bytes(size)  # new, nobody else has it: it is filled before it is given
            to, count = ctypes.cast(data, ctypes.c_void_p).value, -(-size // PART)
            each = -(-size // count // 64) * 64
            parts = [(to + k * each, at + k * each, min(each, size - k * each)) for k in range(count)]
            others = [threading.Thread(target=ctypes.memmove, args=part) for part in parts[1:]]
            for other in others:
                other.start()
            try:
                ctypes.memmove(*parts[0])  # the other threads go on meanwhile
            finally:
                for other in others:
                    other.join()  # whatever happens: they read what is given back next
            return data
        finally:
            self._c.munmap(at, self._pages(size))

    @staticmethod
    def _same(data, device):
        """Whether that is the picture the device has: its caches may still have a few points of the one before."""
        size, alike = len(data), 0
        for k in range(TRIED):
            at = 1 + (size - 65) * k // TRIED
            alike += os.pread(device, 64, at) == data[at : at + 64]
        return alike > TRIED * 3 // 4