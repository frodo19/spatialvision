"""« Couleurs étendues » and the heat map over the whole of the video, at each point the display has, at the video's pace and with its
light (picture.py). A copy of the video's picture (capture.py) has fewer points, and is drawn by Kodi, in Rec.709's colours only.

    the video > a copy of what the display is to get, made by the video chip itself, 10 bits a colour > the graphics chip works
    out each point of it (layerglass.py) > another picture in memory > the video chip's second layer, over the video and under
    Kodi's menus

In « Couleurs étendues » a point outside Rec.709 keeps the video's very numbers, or has one colour for P3 and one for what is beyond
(REAL, SOLID); all others are grey, as light as they were. Which it is, the last bit of its colour tells: how many there are is counted there (Counted).

That copy (vdin1) and that layer (videopip) are the driver's: it is asked for both by its own files. It would have five pictures
of 8 bits for them. So once both go, they are given two pictures of 10 bits instead, in memory the graphics chip knows too
(Room): the copy is written line after line, each part of it is worked out once it is there, and shown when the display comes by
again, one picture later.

Nothing of it may be seen while it is being made. The layer begins behind the video; it comes to the front with the video's own
picture, as the driver has it; that one stays there for the few pictures it takes until the first of the new ones is whole; then
it gives way to them, between two pictures (Registers.at_once()). The video itself is not touched: the layer only has to go.

The video chip writes to that memory for as long as it copies: it may not be given back before. This process has it, and the one
that asks the graphics chip has it too: should Kodi be gone all at once, that one puts all back first.

In Dolby Vision the video's block has both its layers put together already, in another code (layerglass.py): all the rest is the
same. But where the upper layer adds to the picture (FEL) it is the chip's second layer that reads it. So that one is set aside
meanwhile (upperlayer.py): the copy is of the first layer alone then, and the graphics chip adds the light of the other, as
secondlayer.py tells it for each scene. While the video is held the upper layer cannot be set aside: the view is drawn from the
copy (capture.py) until it goes on. Not for the heat map (HEAT): for these, chip.py's is nearly as right, and has both layers.

Only with the chips and the kind of display it was tried on. Whatever is not as expected on the way, all is put back, and the view is
drawn from the copy (capture.py), as in every other case. A mark is there for as long as it lasts, as chip.py's.
"""

import ctypes
import json
import mmap
import os
import re
import shutil
import struct
import subprocess
import threading
import time

import chip
import upperlayer
from chip import OURS, REST

IMAGE, CAPTURE, SECOND = 0x3800, 0x1380, 0x3850  # the three blocks: the video's, the copy's, the second layer's
COPY, LAYER, MAP, MODE = "sys/class/vdin/vdin1/attr", "sys/class/video/", "sys/class/vfm/map", "sys/class/display/mode"
SHARED = "dev/ion"  # the memory the chips share
KINDS = "pq", "dovi"  # of video: HDR10, Dolby Vision (chip.SHOWN)
REAL, SOLID, HEAT = "real", "solid", "heat"  # what is drawn
FITS, MOST = re.compile(r"2160p(\d+)hz"), 30  # what the display gets: that size, no more pictures a second
WIDE, HIGH = 3840, 2160
LINE, LINE_8 = 3 * WIDE, 2 * WIDE  # bytes in a line of 10 bits, and of 8
SIZE = -(-LINE * HIGH // 4096) * 4096
START = "v4l2start viu_wb0_vd1 3840 2160 24 0 1 1 1"  # the picture as it leaves the video's block, before anything is over it
SMALL_BOX = 2200  # points across a box that a picture half as large is enough for: a quarter of the work
BEHIND, FRONT = "100", "127"  # the layer's place: the video is at 126
# The layer's own numbers, as they are without it.
USUAL = (("videopip_zorder", FRONT), ("pip_global_output", "0"), ("axis_pip", "0 0 0 0"), ("disable_videopip", "2"))
TAKEN = 0x1DF9  # what the display gets is copied: its lowest bits
WRITES, TEN_WRITTEN = 0x1320, 0x131F  # which place the copy is written to, 10 bits or not (bit 19)
READS, TEN_READ = 0x3221, 0x3236  # the layer's places; 10 bits or not (bits 8 and 9)
OVER = 0x1DFC  # where the layer is
PATHS, FREE = 0x1A0C, 2  # what Dolby Vision's part of the chip reads: with that bit, not the second layer
IN_FRONT = 0x100200
PLACES, PLACES_SPAN = 0xFF638000, 0x1000  # the table of places in memory: where each is, how wide, how high
COPIED = range(0x30, 0x35)  # the copy's five; the layer has one of two sets of three, by turns
SETS = 0x64, 0x6A
MANY = 4  # pictures of the copy the layer has to have shown before it comes to the front
LONG = 1.0  # seconds a picture is waited for, at most
READY = 4.0  # and the graphics chip, until it knows what to do
LATE = 10.0  # seconds after a video began: what the display gets will not change any more
TAKES = 1.0  # seconds Dolby Vision has read the second layer for: it goes on with that
KNOWN = 5.0  # seconds what the upper layer adds is waited for, at most
UNLIKELY = 0x5AA5C33C  # written where a new picture is to come: gone once it is there
MARK, UPPER = "spatialvision-layer", "upper"  # and what it says while the upper layer is set aside


def seen(found, base):
    """chip.seen(), for each of the blocks."""
    more = base - IMAGE
    sums, others = chip.seen([(register - more, value) for register, value in found])
    return [(register + more, value) for register, value in sums], [(register + more, value) for register, value in others]


def rest(base):
    """Such a block as the driver leaves it when it has nothing to do."""
    found = chip.rest()[:-1] + [(0x3829, 0x04000400), (0x382A, 0x0A9A0400)] + [(0x382B + k, 0) for k in range(3)]  # but for whether it is awake
    found += [(chip.MIDDLE, 11), (chip.MIDDLE + 1, 2048), (chip.MIDDLE + 2, 0), (chip.MIDDLE + 3, 2048), (chip.MIDDLE + 4, 0), (chip.MIDDLE + 5, 2048)]
    return seen([(register + base - IMAGE, value) for register, value in found], base)


class Memory:
    """A part of the box's memory, as numbers of 32 bits."""

    def __init__(self, path, address, size):
        file = os.open(path, os.O_RDWR | os.O_SYNC)
        try:
            self._map = mmap.mmap(file, size, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE, offset=address)
        finally:
            os.close(file)
        self._all = (ctypes.c_uint32 * (size // 4)).from_buffer(self._map)
        self.bytes = self._map

    def __getitem__(self, at):
        return self._all[at]

    def __setitem__(self, at, value):
        self._all[at] = value


class Room:
    """`size` bytes of the box's memory in one piece, which its chips know by `address`, and the graphics chip by `file`: they are
    there until both that and whoever else has it is closed. OSError if there are none."""

    HEAP = 1 << 5  # the video decoder's
    HOLD, LET_GO, SHARE, ASK, WHERE = 0, 1, 4, 6, 8

    def __init__(self, path, size=SIZE):
        """`path`: SHARED."""
        import fcntl  # not on every computer this is checked on

        self.file, ion = None, os.open(path, os.O_RDWR)

        def ask(what, form, *values):
            data = bytearray(struct.pack(form, *values))
            fcntl.ioctl(ion, 3 << 30 | len(data) << 16 | ord("I") << 8 | what, data)
            return struct.unpack(form, data)

        try:
            held = ask(self.HOLD, "@LLIIi0L", size, 4096, self.HEAP, 0, 0)[-1]
            try:
                self.file = ask(self.SHARE, "@ii", held, -1)[1]  # it has the memory from now on
            finally:
                ask(self.LET_GO, "@i", held)
            told = (ctypes.c_uint32 * 4)(self.file)
            ask(self.ASK, "@IL", self.WHERE, ctypes.addressof(told))
            self.address = told[1]
            if not self.address or told[2] < size:
                raise OSError("its memory is not told")
        except OSError:
            self.close()
            raise
        finally:
            os.close(ion)

    def close(self):
        if self.file is not None:
            os.close(self.file)
            self.file = None


class Glass:
    """The process that asks the graphics chip (layerglass.py): it is told "go" once the copy is where it is to be."""

    def __init__(self, copied, made, what, kind, place=(0, HIGH, WIDE)):
        """`place`: the first line of the display it is on, how many, and how many points across the picture has."""
        env = {name: value for name, value in os.environ.items() if not name.startswith("PYTHON")}
        here = os.path.dirname(os.path.abspath(__file__))
        self._proc = subprocess.Popen(
            [shutil.which("python3") or "/usr/bin/python3", os.path.join(here, "layerglass.py"), str(copied.file), str(made.file), what, kind, *map(str, place)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, pass_fds=(copied.file, made.file))
        self.said, self.why = set(), None  # "ready", then "drawn"; what went wrong
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._listen, name="spatialvision-layer", daemon=True)
        self._thread.start()

    def _listen(self):
        for line in self._proc.stdout:
            word, _, why = line.decode("utf-8", "replace").strip().partition(" ")
            if word == "wrong":
                self.why = why
            self.said.add(word)

    @property
    def gone(self):
        return self._proc.poll() is not None

    def tell(self, word):
        try:
            with self._lock:
                self._proc.stdin.write(word.encode() + b"\n")
                self._proc.stdin.flush()
        except (OSError, ValueError):
            pass  # it is gone

    def leave(self):
        """It tells no chip anything any more once this comes back."""
        self.tell("leave")
        end = time.monotonic() + 0.3
        while not self.gone and time.monotonic() < end:
            time.sleep(0.004)

    def close(self):
        """It is over: nothing is put back by that one."""
        self.tell("leave")
        try:
            self._proc.stdin.close()
        except OSError:
            pass
        try:
            self._proc.wait(1)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.wait()
        self._thread.join(1)
        self._proc.stdout.close()


class Counted:
    """How much of the picture there is beyond Rec.709, for the numbers beside it (picturepainter.py)."""

    LINES = 90  # looked at, one point in 8 of each
    GROUP = 24  # bytes for 8 points, the last byte of each 8 first: two of brightness, one of blue, one of red for every two points

    def __init__(self, picture, wide=WIDE):
        """`picture`: its bytes; `wide`: how many points across it has."""
        self._picture, self._line, self._high = picture, 3 * wide, wide * 9 // 16

    @classmethod
    def at(cls, address, wide=WIDE):
        """OSError or ValueError if it cannot be read."""
        return cls(Memory("/" + chip.MEMORY, address, SIZE).bytes, wide)

    def part(self, left=0.0, top=0.0, wide=1.0, high=1.0):
        """(how much of it is beyond Rec.709 but within P3, how much beyond P3) in that part of the display: where the video is,
        without its black bars."""
        lines, across = self._high, self._line
        first, last = max(0, round(top * lines)), min(lines, round((top + high) * lines))
        begins, ends = (min(across, max(0, round(at * across / self.GROUP) * self.GROUP)) for at in (left, left + wide))
        count, found = 0, [0, 0]
        for line in range(first, last, max(1, (last - first) // self.LINES)):
            points = self._picture[line * across + begins : line * across + ends]
            for k, at in enumerate((5, 2)):  # the lower part of its blue, of its red: the last bit of one of them is told if it is beyond
                each = points[at :: self.GROUP]
                found[k] += (int.from_bytes(each, "little") & int.from_bytes(b"\1" * len(each), "little")).bit_count()
            count += len(each)
        return tuple(each / count for each in found) if count else (0.0, 0.0)


KEPT = []  # memory a chip did not leave


class Layer(chip.Chip):
    """As chip.Chip, for chip.Loan: the copy and the second layer, lent together. `what`: what is drawn, REAL, SOLID or HEAT. `whole`:
    whether the video has an upper layer that adds to it, `lights` what that adds (secondlayer.Lights), `held`: whether it is."""

    MARK = MARK

    def __init__(self, log, root="/", folder=None, registers=chip.Registers, memory=Memory, room=Room, glass=Glass, upper=upperlayer.Upper):
        self.what, self.whole, self.held, self.lights = REAL, False, False, None
        self.box = None  # (left, top, wide, high) in points of the display, None for all of it
        self.wide = WIDE  # how many points across the copy and the picture have
        self._memory, self._room, self._ask, self._lent, self._shown, self._at = memory, room, glass, False, 0, 0
        self._rooms, self._glass = [], None  # the memory the chips share now, and the process that works there
        self._clean = threading.Event()  # whether nothing is left to put back
        self._clean.set()
        self._places = self._both = None  # the second one: since when Dolby Vision reads the second layer
        self._ask_for, self._upper, self._aside, self._told = upper, None, False, None  # what sets the upper layer aside, whether it is; what was told of its light
        self._asked = 0.0, 0.0  # since when that is waited for, and when it was last
        self._turns, self._turning = 0, None  # times something else was asked for while it is lent; until when that may take
        super().__init__(log, root, folder, registers)

    @property
    def WHAT(self):
        return "the heat map, by its own light" if self.what == HEAT else "the wide colours"

    def _found(self):
        """Whether the box has what it takes."""
        if not (self._registers and all(os.path.exists(self._root + path) for path in (COPY, MAP, SHARED, LAYER + "axis_pip", LAYER + "videopip_zorder"))):
            return False
        try:
            self._places = self._memory(self._root + chip.MEMORY, PLACES, PLACES_SPAN)
        except (OSError, ValueError):
            return False
        self._upper = self._ask_for(self._registers, self._log, self._root)
        return True

    def _order(self, text, path=COPY):
        with open(self._root + path, "w") as file:
            file.write(text)

    def _joined(self):
        """Whether the copy goes to the layer, by the driver's own list."""
        return b"sv {" in self._read(MAP)

    def _place(self, number):
        """(where it is, how many bytes a line has, how many lines)"""
        places = self._places
        places[0x50 // 4] = number | 1 << 8
        places[0x50 // 4]  # it takes a moment: read once more
        low, high = places[0x54 // 4], places[0x58 // 4]
        return (low & 0x1FFFFFFF) << 3, (low >> 29 | (high & 0x1FF) << 3) << 3, high >> 9 & 0x1FFF

    def _move(self, number, address, line=None):
        """That place is a picture there, of 10 bits, from now on. `line`: how many bytes a line of it has."""
        line, high = line or 3 * self.wide, self.wide * 9 // 16
        places, wide = self._places, line >> 3
        for _ in range(3):  # the driver may have written there between two of these
            places[0x48 // 4] = address >> 3 | (wide & 7) << 29
            places[0x4C // 4] = wide >> 3 | high << 9
            places[0x50 // 4] = number | 2 << 8
            places[0x50 // 4]
            if self._place(number) == (address, line, high):
                return
        raise RuntimeError("a place is not taken")

    def shows(self, kind):
        mode = FITS.fullmatch(self._read(MODE).decode("ascii", "replace").strip())
        return bool(kind in KINDS and mode and int(mode[1]) <= MOST and super().shows(kind)
                    and (kind != "dovi" or self._two() or not self._read_by_dolby()))

    def _read_by_dolby(self):
        return not self._registers[PATHS] & FREE

    def _two(self):
        """Whether the upper layer is to be set aside first."""
        return self.whole and self.what != HEAT and self._upper.wanted

    def ready(self, kind, film, began):
        """As chip.Chip's, but no at once for what it is never for: the view then is drawn from the copy, and nobody waits."""
        if kind == "dovi" and self.whole and self.what == HEAT:
            return False
        if not self._clean.is_set():
            return None
        now = time.monotonic()
        if not self.there or kind not in KINDS or (began is None or now - began > LATE) and not self.shows(kind):
            return False
        if kind == "dovi" and self._two():
            if self.held:
                return False
            since, last = self._asked
            self._asked = since, _ = since if now - last < 1 else now, now
            likely = self.lights.likely if self.lights else None
            if not likely:
                return None if likely is None and now - since < KNOWN else False
        elif kind == "dovi":
            self._both = (self._both or now) if super().shows(kind) and self._read_by_dolby() else None
            if self._both and now - self._both > TAKES:
                return False
        return super().ready(kind, film, began)

    def control(self):
        """OURS while all is as it was told, REST while it may be had: the video's own block has nothing to do either way."""
        r, turning = self._registers, self._turning
        if turning and self._lent:
            if "turned%d" % self._turns in self._glass.said:
                self._turning = None
                self._log("picture analysis: the video chip goes on with %s" % self.WHAT)
            elif time.monotonic() > turning:
                return 0  # then all is made anew
        if not self._lent:  # nobody else may have the copy: the box's own screen capture, or what lights a room
            return r[IMAGE] if self._clean.is_set() and not r[TAKEN] & 0x77 and not self._joined() else 0
        for wait in (0.0, 0.003):  # twice: it may be read just as the driver writes
            time.sleep(wait)
            if (r[IMAGE] == r[CAPTURE] == r[SECOND] == REST and not self._glass.gone and r[READS] & 0xFF == self._shown and r[TEN_READ] >> 8 & 3 == 1
                    and r[OVER] == IN_FRONT):
                return OURS
        return 0

    @property
    def picture(self):
        """Where in memory the picture is that the display gets, None while it does not, or not yet as it was asked for."""
        return self._at if self._lent and not self._turning else None

    def turn(self, what):
        """Have that drawn from now on; gives back whether it can be: the picture stays there meanwhile, and the video is not seen."""
        glass = self._glass
        if not self._lent or not glass or glass.gone or what == HEAT and self._aside:
            return False
        if what != self.what:
            self._turns += 1
            self.what, self._turning = what, time.monotonic() + READY
            glass.tell("turn %d %s" % (self._turns, what))
        return True

    def _until(self, what, why, given_up, long=LONG):
        end = time.monotonic() + long
        while not what():
            if given_up():
                raise GivenUp
            if time.monotonic() > end:
                raise (Missed if long <= LONG else RuntimeError)(why)
            time.sleep(0.004)

    def _pictures(self, count, given_up):
        """Waits until the copy has been made of so many more."""
        at, left = self._registers[WRITES] & 0xFF, count

        def there():
            nonlocal at, left
            now = self._registers[WRITES] & 0xFF
            if now != at:
                at, left = now, left - 1
            return left <= 0

        self._until(there, "no copy is made", given_up)

    def lend(self, kind, given_up=lambda: False):
        """Have it drawn; gives back whether it is. `given_up`: whether it is not wanted any more, meanwhile. Where something did not
        come in time, all is put back and it is tried once more."""
        return self._lend(kind, given_up) or self._missed and not given_up() and self._lend(kind, given_up)

    def _lend(self, kind, given_up):
        self._missed = False
        if not self._clean.wait(2 * LONG) or self.control() != REST:
            return False
        with open(self._mark, "w"):
            pass  # first: else nobody would know of it
        self._clean.clear()
        try:
            self._begin(kind, given_up)
            self._lent = True
            if self.control() == OURS:
                return True
            why = Missed("it is not as it was told")
        except GivenUp:
            why = None
        except (OSError, ValueError, RuntimeError) as err:
            why = err
        self._missed = isinstance(why, Missed)
        if why:
            self._log("picture analysis: the second video layer: %s" % why)
        self.back()
        return False

    def _begin(self, kind, given_up):
        r, order = self._registers, self._order
        box, small = self.box or (0, 0, WIDE, HIGH), bool(self.box) and self.box[2] <= SMALL_BOX
        self.wide = WIDE // 2 if small else WIDE
        high, line, line_8 = self.wide * 9 // 16, 3 * self.wide, 2 * self.wide
        # The graphics chip, meanwhile.
        for _ in range(2):
            self._rooms.append(self._room(self._root + SHARED))
        copied, made = self._rooms
        two = kind == "dovi" and self._two()
        self._glass, self._told = self._ask(copied, made, self.what, "fel" if two else kind, (box[1], box[3], self.wide)), (0, None)
        axis = "%d %d %d %d" % (box[0], box[1], box[0] + box[2] - 1, box[1] + box[3] - 1) if self.box else "0 0 0 0"
        # The copy, as the driver makes it, and its block: told once by the driver, with its first picture.
        order("color_depth 8"), order("conversion 1920 1080 1" if small else "conversion"), order("add sv vdin1 videopip", MAP)
        for left in (1, 0):
            try:
                order(START)
                break
            except OSError:
                if not left:
                    raise
                for path, text in (("proc/sys/vm/drop_caches", "1"), ("proc/sys/vm/compact_memory", "1")):  # its memory may be lent to files
                    order(text, path)
                time.sleep(0.2)
        self._pictures(3, given_up)
        self._rest(CAPTURE)
        if two:
            self._until(lambda: self.lights.uppers or not self.lights.likely, "what the upper layer adds takes too long", given_up, KNOWN)
            if not self.lights.uppers:
                raise RuntimeError("what the upper layer adds is not told")
            with open(self._mark, "w") as file:
                file.write(UPPER)
            self._aside = True
            self._upper.aside(lambda what, why, long: self._until(what, why, given_up, long))
        # The layer, behind the video, as the driver shows it.
        order(BEHIND, LAYER + "videopip_zorder"), order("1", LAYER + "pip_global_output"), order(axis, LAYER + "axis_pip"), order("0", LAYER + "disable_videopip")
        shown = set()

        def many():
            place = self._place(r[READS] & 0xFF)
            if r[OVER] and place[1:] == (line_8, high):
                shown.add(place[0])
            return len(shown) >= (MANY if kind == "pq" else 1)

        self._until(many, "the layer shows nothing", given_up)
        self._rest(SECOND)
        if kind == "dovi":  # there the driver has the layer keep its first picture: so the copy is written there, over and over
            for number in COPIED:
                self._move(number, *shown, line_8)
            self._pictures(2, given_up)
        order(FRONT, LAYER + "videopip_zorder")
        self._until(lambda: r[OVER] == IN_FRONT, "the layer stays behind", given_up)
        self._until(lambda: self._heard("ready"), "the graphics chip is not ready", given_up, READY)
        self._pictures(1, given_up)
        # The last of these stays in front. The new ones are made elsewhere.
        order("rm sv", MAP)
        self._pictures(2, given_up)
        now = r[READS] & 0xFF
        if now not in SETS or any(self._place(number)[1:] != (line_8, high) for number in (now, *COPIED)) or r[SECOND] != REST:
            raise Missed("other places than expected")
        self._shown, self._at = SETS[1 - SETS.index(now)], made.address
        for number in COPIED:
            self._move(number, copied.address)
        self._move(self._shown, made.address)
        r.at_once([(TEN_WRITTEN, r[TEN_WRITTEN] | 1 << 19)])
        self._pictures(2, given_up)
        parts = [self._memory(self._root + chip.MEMORY, copied.address + at * line & ~0xFFF, 0x1000) for at in (4, high // 2, high - 5)]
        for part in parts:
            part[0] = UNLIKELY
        self._pictures(2, given_up)
        self._until(lambda: all(part[0] != UNLIKELY for part in parts), "no picture comes", given_up, LONG / 2)  # one may be left out
        self.tell()
        self._glass.tell("go")
        self._until(lambda: self._heard("drawn"), "the graphics chip makes nothing", given_up)
        r.at_once([(READS, self._shown | self._shown + 1 << 8 | self._shown + 2 << 16), (TEN_READ, r[TEN_READ] & ~0x300 | 0x100)])
        time.sleep(0.05)

    def tell(self):
        """What the upper layer adds, told to the graphics chip's process if there is something new of it."""
        glass, lights, news = self._glass, self.lights, {}
        if not (glass and self._aside and lights):
            return
        number, clock = lights.number, lights.clock
        if number != self._told[0]:
            news["lights"] = lights.uppers
        if clock != self._told[1]:
            news["clock"] = clock
        if news:
            self._told = number, clock
            glass.tell(json.dumps(news, separators=(",", ":")))

    def _heard(self, word):
        """Whether that process has said so."""
        if self._glass.gone or self._glass.why is not None:
            raise RuntimeError("the graphics chip: %s" % (self._glass.why or "its process is gone"))
        return word in self._glass.said

    def _rest(self, base):
        """A block that has nothing to do: what goes through it stays as it is. The layer's only hears what it is told while it is awake."""
        sums, others = rest(base)
        if base == CAPTURE:
            self._registers.at_once(sums)
            self._registers.tell(others)
            return
        self._registers.tell([(base + 1, 0xAAA)])
        self._registers.at_once(sums)
        self._registers.tell(others)
        time.sleep(0.045)  # it takes them with the next picture
        self._registers.tell([(base + 1, 0)])

    def back(self):
        """The video as it was, at once: the layer goes. All the rest, which cannot be seen, is put back meanwhile (wait())."""
        self._lent, self._turning = False, None
        r = self._registers
        self._try("1", LAYER + "disable_videopip")
        end = time.monotonic() + 0.15
        while r[OVER] and time.monotonic() < end:
            time.sleep(0.004)
        threading.Thread(target=self._put_back, name="spatialvision-layer", daemon=False).start()

    def _try(self, text, path=COPY):
        try:
            self._order(text, path)
        except OSError as err:
            self._log("picture analysis: the second video layer: %s: %s" % (path, err))

    def _put_back(self):
        try:
            r = self._registers
            self._rest(CAPTURE)
            if self._joined():
                self._try("rm sv", MAP)
            for name, text in USUAL:
                self._try(text, LAYER + name)
            self._rest(SECOND)
            if self._aside:  # first of all what can be seen
                self._aside = False
                if self._glass:
                    self._glass.leave()  # it has the chip add nothing, as long as it is there
                try:
                    self._upper.back()
                except OSError as err:
                    self._log("picture analysis: the upper layer: %s" % err)
            if r[TAKEN] & 0x77:
                self._try("v4l2stop")
                time.sleep(0.12)
            for text in ("color_depth 0", "conversion"):
                self._try(text)
            self._give_up_rooms()
            self.forget()
        finally:
            self._clean.set()

    def _busy(self):
        """Whether a chip may still write to the shared memory, or read it."""
        return bool(self._registers[TAKEN] & 0x77 or self._registers[OVER])

    def _give_up_rooms(self):
        """The shared memory, once no chip has it any more: what they would still write there would be in somebody else's."""
        (glass, self._glass), end = (self._glass, None), time.monotonic() + LONG
        if glass:
            glass.close()
        while self._busy() and time.monotonic() < end:
            time.sleep(0.02)
        rooms, self._rooms = self._rooms, []
        if self._busy():
            KEPT.extend(rooms)
            self._log("picture analysis: the second video layer: its memory is kept, the driver goes on with it")
            return
        for room in rooms:
            room.close()

    def wait(self):
        """Until all is put back."""
        return self._clean.wait(3 * LONG)

    taken = leave = back  # the driver needs one of them, or nobody wants it any more: nothing of it may stay

    def _left(self):
        if not self.there:
            self.forget()
            return
        self._log("picture analysis: the second video layer is put back as it was")
        with open(self._mark) as file:
            self._aside = file.read() == UPPER
        self._clean.clear()
        self.back()


class GivenUp(Exception):
    pass


class Missed(RuntimeError):
    """What comes at once did not: it may the next time."""