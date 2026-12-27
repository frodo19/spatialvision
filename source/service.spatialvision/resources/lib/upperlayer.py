"""Dolby Vision's upper layer set aside for a while, for layer.py.

In a film with a full second layer (FEL) the video chip has its own second layer read that one, picture after picture. The driver
can be told to do without: it then plays the film as one that has no such layer. But it leaves the last picture of it where it was:
the chip's second layer is not free; and told to have it again, it only does so with the next film.

Both are for want of one value in its memory. Which picture of the upper layer it has (SHOWN): once there is none, it closes the
chip's second layer itself, as when a film ends. And that it does without (WITHOUT): once that is no more, it takes the next
picture of the upper layer, as when a film begins.

The chip itself goes on adding the upper layer, and takes one that is not there for one that is all zero: each colour is then an
eighth of all there is too low, and the video green. So it is told first that nothing may be added (MOST). It only hears that
between BEFORE and AFTER; the driver writes there what has changed since the last picture, which this never does within a film.
What it was told is hardly ever looked at: each time the chip loses its step, and that picture is a point further to the side, or
the rest of it. So only at the beginning, at the end, and when WITHOUT is no more for a moment (Watch): the driver begins anew
then, as when another language is chosen, and may have told the chip all anew too.

Nothing is written there unless all its values are found where the kernel says, and are what they have to be; and only halfway
through a picture: the driver works on them where one ends.
"""

import ctypes
import mmap
import os
import threading
import time

import chip

NAMES, WHERE = "proc/kallsyms", "proc/iomem"  # the kernel's: where each of its values is as it sees it, and where it is in memory
FIRST = "_text"  # where it begins
WANTED, WITHOUT, SHOWN, READ = "enable_fel", "dolby_vision_el_disable", "cur_dispbuf2", "dvel_status"
ORDERS = "sys/class/amdolby_vision/debug"
PAGE = 4096
OWN = 0x1FFFFFF  # the first 25 bits of what is the kernel's
HALFWAY = 700, 1100  # lines of the display's 2250
SOON = 0.6  # seconds the driver has for each step
MOST = 0x3357, 0x339A, 0x33DD  # how much the chip may add of the upper layer, or take away, to each of the video's three numbers
EIGHTH = 0x100000  # as such films have it
BEFORE, AFTER = ((0x3304, 4), (0x3302, 1)), ((0x3303, 1),)
AGAIN = 0.02  # seconds between two looks whether the upper layer is there again
STILL = 0.1  # seconds after which the display is not waited for: it has no pictures
SAME = 0.13  # seconds for which the picture of the upper layer has to stay the same: three of them


def page(path, address):
    """That page of the memory, as the kernel sees it: without O_SYNC."""
    file = os.open(path, os.O_RDWR)
    try:
        return mmap.mmap(file, PAGE, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE, offset=address)
    finally:
        os.close(file)


class Kernel:
    """Some of its values, by their names. OSError or ValueError if one of them is not there, or there are more."""

    def __init__(self, root, names, pages=page):
        with open(root + NAMES, "rb") as file:
            told = file.read()

        def place(name):
            line = b" %s\n" % name.encode()
            at = told.find(line)
            if at < 0 or told.find(line, at + 1) >= 0:
                raise ValueError("no such name, or two: %s" % name)
            return int(told[told.rfind(b"\n", 0, at) + 1 : at].split()[0], 16)

        with open(root + WHERE, "r") as file:
            begins = [int(line.split("-")[0], 16) for line in file if line.rstrip().endswith(": Kernel code")]
        if len(begins) != 1 or not begins[0]:
            raise ValueError("where the kernel is, is not told")
        self._at = {name: place(name) - place(FIRST) + begins[0] for name in names}
        self._pages = {at & -PAGE: pages(root + chip.MEMORY, at & -PAGE) for at in self._at.values()}

    def _value(self, name, kind):
        at = self._at[name]
        return kind.from_buffer(self._pages[at & -PAGE], at & PAGE - 1)

    def yes(self, name):
        return self._value(name, ctypes.c_uint8).value

    def place(self, name):
        return self._value(name, ctypes.c_uint64).value

    def none(self, name, kind):
        """That value is 0 from now on."""
        self._value(name, kind).value = 0


def between(registers):
    """Whether the display is between two pictures."""
    return 2 <= registers[chip.LINE] >> 16 & 0x1FFF < (registers[chip.BEGINS] & 0x1FFF) - 20


def calm(registers):
    """Waits for that."""
    end = time.monotonic() + STILL
    while not between(registers) and time.monotonic() < end:
        time.sleep(0.0003)


def adds(registers):
    """Whether the chip adds the upper layer, or what it takes for it."""
    return any(registers[each] for each in MOST)


class Watch:
    """While the view is there: whether the driver told the chip to add it again."""

    TIMES = 4  # pictures in a row for which it is looked at once the driver does without again

    def __init__(self, registers, kernel=None):
        self._registers, self._kernel, self._left = registers, kernel or Kernel("/", (WITHOUT,)), self.TIMES

    def adds(self):
        """To be asked before each picture."""
        there = self._kernel.yes(WITHOUT) != 1
        if there:
            self._left = self.TIMES
        if not self._left or not between(self._registers):
            return False
        self._left -= not there
        return adds(self._registers)


def let_add(registers, most):
    registers.tell([*BEFORE, *((each, most) for each in MOST), *AFTER])


class Upper:
    def __init__(self, registers, log, root="/", pages=page):
        self._registers, self._log, self._root, self._pages = registers, log, root, pages
        self._kernel = None  # False if it is not known there
        self._lock, self._times = threading.Lock(), 0  # how often it was set aside, or given back

    def _known(self):
        if self._kernel is None:
            try:
                self._kernel = Kernel(self._root, (WANTED, WITHOUT, SHOWN, READ), self._pages)
            except (OSError, ValueError, IndexError) as err:
                self._kernel = False
                self._log("picture analysis: the upper layer cannot be set aside: %s" % err)
        return self._kernel

    @property
    def wanted(self):
        """Whether the driver plays that layer where there is one, and can be asked to do without."""
        kernel = self._known()
        return bool(kernel and kernel.yes(WANTED) == 1)

    def _order(self, wanted):
        with open(self._root + ORDERS, "w") as file:
            file.write("enable_fel %d" % wanted)

    def _halfway(self):
        end = time.monotonic() + SOON
        while not HALFWAY[0] < self._registers[chip.LINE] >> 16 & 0x1FFF < HALFWAY[1]:
            if time.monotonic() > end:
                raise RuntimeError("the display stands still")
            time.sleep(0.001)

    def aside(self, until):
        """The chip's second layer is free once this comes back; what the video shows is the first layer alone. RuntimeError if
        anything is not as it is known: back() then, as at the end. `until(what, why, seconds)`: waits, and raises it."""
        kernel, r = self._known(), self._registers

        def usual():
            if not (kernel.yes(WANTED) == kernel.yes(READ) == 1 and not kernel.yes(WITHOUT) and kernel.place(SHOWN) >> 39 == OWN):
                return False
            calm(r)
            return all(r[each] == EIGHTH for each in MOST)

        def without():
            calm(r)
            return not adds(r)

        until(usual, "the upper layer is not as it is known", SOON)
        with self._lock:
            self._times += 1  # _whole() is done
        self._halfway()
        let_add(r, 0)
        until(without, "the chip goes on adding the upper layer", SOON)
        self._order(0)
        until(lambda: kernel.yes(WITHOUT) == 1 and not kernel.yes(WANTED), "the driver goes on with the upper layer", SOON)
        kept, since = kernel.place(SHOWN), time.monotonic()

        def same():
            nonlocal kept, since
            now = kernel.place(SHOWN)
            if now != kept:
                kept, since = now, time.monotonic()
            return time.monotonic() - since > SAME

        until(same, "the upper layer goes on", SOON)
        if kept >> 39 != OWN or kernel.yes(READ) != 1:
            raise RuntimeError("the upper layer went by itself")
        self._halfway()
        kernel.none(SHOWN, ctypes.c_uint64)
        until(lambda: not kernel.yes(READ), "the upper layer stays", SOON)
        if kernel.place(SHOWN):
            raise RuntimeError("the upper layer comes back")

    def back(self):
        """The driver has it again, from the next picture on: the chip's second layer has to be free."""
        self._order(1)
        time.sleep(0.05)  # it may be at a picture's beginning
        kernel = self._known()
        if kernel and kernel.yes(WITHOUT) == 1 and kernel.yes(WANTED) == 1:
            try:
                self._halfway()
            except RuntimeError:
                pass  # nothing is shown: nothing is worked on
            kernel.none(WITHOUT, ctypes.c_uint8)
        with self._lock:
            self._times += 1
        threading.Thread(target=self._whole, args=(kernel, self._times), name="spatialvision-upper", daemon=True).start()

    def _whole(self, kernel, times):
        """The chip may add it again once it is there: while the video is held, only when that goes on. Another film's beginning
        has the driver tell the chip all anew."""
        while True:
            with self._lock:
                if self._times != times:
                    return
                if not kernel or kernel.yes(READ) == 1 and not kernel.yes(WITHOUT):
                    calm(self._registers)
                    if not adds(self._registers):
                        let_add(self._registers, EIGHTH)
                    return
            time.sleep(AGAIN)
