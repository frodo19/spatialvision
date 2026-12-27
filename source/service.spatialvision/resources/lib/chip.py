"""The heat map drawn by the box's video chip on the video itself, over the whole of it (picture.py): as sharp as the video,
at its pace, for no work at all. A copy of the video's picture (capture.py) has a sixteenth of a 4K video's points.

On its way to the display a video goes through a block that changes one kind of HDR into another: a point's three numbers
go through a sum, a table and another sum. For a video shown as it is, that block has nothing to do. Here it is lent: the
first sum has the point's brightness only, once for each third of the table; the table has the heat map's colours; the
second sum makes a picture of them again. The numbers, and why they are so: tools/make_chip.py. What is black in the video
stays black, or nearly so, and its black bars with it, wherever they are.

In Dolby Vision the same is done in the code it goes to the display in (ICtCp): there too, a point's first number is how
light it is.

That is so for greys. For a strong colour that number is not its light: in HDR10 a deep red or blue is told much darker than it is.
Where it can be, the map is made by each point's own light instead (layer.py). In Dolby Vision the two others make most of
the difference good (GREYS).

At rest the two sums are done already, though they change nothing: told anew one after the other, they would show wrong
colours for a picture or two. So the tables are told first, which nobody sees, and then both sums and whether they are used
at once, between two pictures (Registers.at_once()).

It is only done with the chip it was tried on, and while the block is at rest: the driver may need it for what the display
cannot show. Else the heat map is drawn over the video, from the copy.

The block keeps what it was told, even once Kodi is gone: a mark is there as long as it is lent, by which the next start
sees to it.
"""

import ctypes
import math
import mmap
import os
import tempfile
import threading
import time

EACH = 0.1  # seconds between two looks at the film's window and at the block
CHECK = 1.0  # and at what the display is told
SETTLE, SURE = 3.0, 0.5  # seconds a video that begins is waited for, at most: the display changes over to it; how long it has to be right
AGAIN, WITHIN = 5, 60.0  # times it is lent again, in so many seconds, should the driver have put it to rest
CHIPS = (b"g12b",)
# Kind of video -> what the display is told it gets.
# Dolby Vision: only where the display itself sees to its light. Else it is changed for it before it gets to the block.
SHOWN = {"pq": ("HDR10-GAMMA_ST2084", "HDR10Plus"), "hlg": ("HDR10-GAMMA_HLG",), "sdr": ("SDR",), "dovi": ("DolbyVision-Std",)}
NAME, DOLBY = "proc/device-tree/compatible", "sys/module/amdolby_vision/parameters/dolby_vision_enable"
STATUS = "sys/class/amhdmitx/amhdmitx0/hdmi_hdr_status"
READ, WRITE = "sys/kernel/debug/aml_reg/paddr", "sys/class/amvecm/reg"
MEMORY, BASE, SPAN = "dev/mem", 0xFF900000, 0x10000  # the registers, four bytes each, as a part of the box's memory
MARK = "spatialvision-chip"

# The block's registers, and what the first of them has: here, and at rest.
CONTROL, CLOCK, STEPS = 0x3800, 0x3801, 0x3828
OURS, REST = 0xE05E, 0x1C040
FIRST_ON, FIRST, LAST_ON, LAST = 0x383B, 0x3802, 0x383C, 0x380E  # the two sums: whether they are done, their numbers
MIDDLE = 0x3830  # a third sum, between the tables: here it changes nothing
COLOUR, GAIN, OUT = 0x381E, 0x3826, 0x3820  # the tables: the place in one, the next register what goes there and on
KNOTS = [4 * k for k in range(16)] + [32 * (k - 14) for k in range(16, 143)]  # what the first of them is told for, 12 bits
# Which line goes to the display now (its upper half), the first and the last one that has some of the picture.
LINE, BEGINS, ENDS = 0x271D, 0x1BA6, 0x1BAF
CLOSE = 0.12  # seconds the end of a picture is waited for, at most: three of 24 a second

# made by tools/make_chip.py, from here
COEFFICIENT, STEP = 344, 344  # what a brightness is multiplied by, in 1024ths; how far apart the thirds are
SCALES = {"dovi": (320, 336, 8)}  # the same where a brightness goes from 0 to 1023, and how far up a third its black is
COLOURS = {  # kind of video: (the table, what its thirds are put together with)
    "pq": ((
        0, 0, 0, 0, 0, 0, 0, 0, 0, 439704, 456088, 464946, 472472, 477567, 481330, 485093,
        488856, 495509, 499005, 501697, 502908, 503736, 504831, 506103, 507309, 508211, 507920, 507390, 506971, 506613, 506323, 508130,
        510005, 511918, 513489, 514940, 515275, 515266, 515252, 515236, 515234, 515400, 515669, 516017, 516379, 516693, 517072, 517394,
        517558, 517594, 517734, 517726, 517734, 517734, 517734, 0, 0, 0, 0, 488829, 495334, 498809, 501521, 502330,
        502579, 503314, 504357, 505382, 506468, 505765, 505153, 504666, 504254, 503935, 506167, 509154, 511327, 513118, 514748, 515268,
        515522, 515768, 516054, 516359, 516956, 517315, 517331, 517387, 517410, 517542, 517615, 517578, 517538, 517490, 517466, 517466,
        517471, 517474, 0, 0, 0, 0, 481522, 488956, 493027, 495122, 496718, 498543, 500387, 502270, 503966, 505632,
        506598, 507039, 507538, 508119, 508378, 509813, 512078, 514180, 515768, 517266, 517527, 517411, 517219, 516924, 516670, 516424,
        516202, 516042, 516019, 516010, 516150, 516267, 516520, 516665, 516938, 517005, 517014, 517014, 517017, 517005, 517005,
    ), (2887, -2468, 196, 1096, -170, -954, -1382, 1301, 97)),
    "hlg": ((
        0, 0, 0, 0, 0, 0, 0, 0, 0, 429635, 446019, 456036, 462403, 467411, 472420, 476282,
        478787, 485330, 488228, 490921, 492690, 494162, 495570, 496899, 497318, 497329, 497379, 497570, 497702, 497942, 498106, 498360,
        498560, 499908, 502422, 505910, 508991, 511151, 512756, 514236, 515545, 516840, 517508, 517504, 517534, 517605, 517646, 517685,
        517699, 517715, 517702, 517689, 517689, 517689, 517689, 0, 0, 0, 0, 433751, 430803, 439135, 449063, 458691,
        463811, 468766, 473124, 476092, 478129, 480171, 482585, 484730, 486821, 488708, 490517, 491825, 493549, 496455, 500376, 504996,
        508828, 510513, 512043, 513394, 514694, 515513, 515759, 516064, 516424, 516735, 517044, 517295, 517510, 517686, 517721, 517734,
        517734, 517734, 0, 0, 0, 0, 429177, 425948, 422178, 421832, 429594, 438752, 445804, 450225, 455534, 460133,
        463175, 467093, 470492, 473933, 476060, 477567, 478947, 482118, 487830, 493587, 498291, 503117, 506585, 508822, 510205, 511523,
        512442, 512912, 513464, 514097, 514759, 515538, 516246, 516886, 517461, 517734, 517734, 517734, 517734, 517734, 517734,
    ), (931, 1918, -2438, 1005, -2828, 1701, -64, -1074, 1360)),
    "sdr": ((
        0, 0, 0, 0, 0, 0, 0, 0, 0, 414546, 430930, 441595, 447314, 452647, 457979, 461032,
        463698, 477036, 482137, 486368, 488405, 488863, 489892, 490303, 491095, 491588, 491776, 492173, 492189, 492687, 493089, 493512,
        493619, 494073, 494173, 494663, 494794, 495278, 495453, 495625, 495778, 495955, 497970, 501728, 505396, 508444, 510194, 511839,
        513526, 515087, 516554, 517723, 517726, 517723, 517734, 0, 0, 0, 0, 449393, 462179, 467835, 471927, 475546,
        476859, 478378, 479379, 480599, 481577, 482320, 483464, 483819, 485885, 487760, 489541, 490786, 492014, 492572, 493424, 493963,
        494788, 495312, 495825, 496313, 496807, 498916, 502554, 506118, 508738, 510440, 512028, 513654, 515172, 516600, 517734, 517734,
        517734, 517729, 0, 0, 0, 0, 466106, 479528, 485891, 490211, 493698, 496235, 498573, 500489, 502294, 503908,
        505320, 506769, 507938, 508106, 508216, 508336, 508336, 508475, 508475, 508636, 508651, 508817, 508852, 508890, 508918, 508974,
        509552, 510572, 511597, 512583, 513559, 514465, 515404, 516277, 517068, 517715, 517734, 517734, 517734, 517734, 517734,
    ), (-348, 167, 945, 2193, -2659, 140, 982, -18, -1042)),
    "dovi": ((
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 482036, 491249, 494586, 497086, 498937, 501320, 503748, 505922, 507813, 508748, 509572, 509863, 509952, 510209, 510461,
        510544, 511055, 512206, 513653, 514831, 515991, 517054, 516975, 516686, 516415, 516107, 515939, 515786, 515767, 515701, 515672,
        515675, 515819, 516172, 516589, 516891, 517146, 517427, 517698, 0, 0, 0, 485887, 494298, 497889, 500636, 502673,
        504560, 506512, 508077, 508834, 509566, 510194, 510038, 509831, 509693, 509535, 509385, 509653, 510526, 511783, 512916, 514030,
        515087, 515021, 514803, 514600, 514400, 514312, 514224, 514389, 514737, 515073, 515433, 515817, 516327, 516864, 517125, 517265,
        517497, 517734, 0, 0, 0, 489474, 496104, 499791, 502454, 504462, 504965, 505784, 506433, 506918, 507670, 507716,
        506096, 503915, 502118, 500414, 499084, 498920, 499932, 502816, 506017, 508581, 510112, 510793, 511811, 512542, 513357, 514558,
        515543, 517182, 517555, 517558, 517468, 517361, 517290, 517126, 516790, 516500, 516405, 516404, 516170, 516170, 516170,
    ), (-640, 1879, -529, -810, 729, 87, 1387, -1876, 520)),
}
# to here


def _pairs(values):
    """Two numbers in one, the first in its lower half."""
    values = list(values) + [0] * (len(values) % 2)
    return [low | high << 16 for low, high in zip(values[::2], values[1::2])]


def _sum(first, numbers, after=(0, 0, 0), before=(0, 0, 0)):
    """[(register, what it is told)] of a sum: 9 numbers in 1024ths, what is added to the three it gives, and to the
    three it gets."""
    def two(high, low, bits):  # the sign of the lower one may not reach the other
        return (high & 0xFFFF) << 16 | low & (1 << bits) - 1

    m = tuple(numbers)
    return [(first + k, two(m[2 * k], m[2 * k + 1], 13)) for k in range(4)] + [
        (first + 4, m[8] & 0x1FFF), (first + 8, two(after[0], after[1], 12)), (first + 9, after[2]),
        (first + 10, two(before[0], before[1], 12)), (first + 11, before[2] & 0xFFFFFFFF)]


def _table(place, values):
    return [(place, 0)] + [(place + 1, value) for value in values]


# What a third of the table is looked up by, of the video's three numbers. In ICtCp: 39 parts of what its first cone gets on the PQ curve,
# 66 of the second, less 5 of the third. It is that of its light within 1 % for the colours most videos have, 20 % for the deepest blue.
GREYS = {"dovi": (1.0, -0.119, -0.028)}


def number(value):
    """A part of 1 as the first table holds it: 1 is 2 ** 32, told by its power of 2 and 14 bits of what is over."""
    whole = value * 2.0 ** 32
    if whole < 1:
        return 0
    power = math.floor(math.log2(whole))
    return min(0x7FFFF, power * 16384 + round((whole / 2.0 ** power - 1) * 16384))


def _even():
    """The last table where it changes nothing: its 149 places, 12 bits, close together near 0."""
    places = [0] * 44 + [1] * 8 + [2] * 4 + [3] * 4 + [k // 2 for k in range(8, 16)] + list(range(8, 16))
    for k in range(1, 8):
        places += range(8 << k, 16 << k, 1 << k)
    return places + list(range(2048, 4096, 128)) + [4095]


def lent(kind):
    """[(register, value)], in that order, for that kind of video: the last one begins it."""
    table, back = COLOURS[kind]
    c, up, first = SCALES.get(kind, (COEFFICIENT, STEP, 0))
    each = [round(c * part) for part in GREYS.get(kind, (1, 0, 0))]
    black = 0 if kind == "dovi" else 64  # of 1023
    return ([(CLOCK, 0xAAA)] + _table(COLOUR, table)
            + [(MIDDLE, 11), (MIDDLE + 1, 2048), (MIDDLE + 2, 0), (MIDDLE + 3, 2048), (MIDDLE + 4, 0), (MIDDLE + 5, 2048), (STEPS, 1)]
            + _table(GAIN, _pairs([512] * 149)) + _table(OUT, _pairs(_even()))
            + [(FIRST_ON, 1)] + _sum(FIRST, 3 * each, (first, first + up, first + 2 * up), (-black, -512, -512))
            + [(LAST_ON, 1)] + _sum(LAST, back, (black, 512, 512)) + [(CONTROL, OURS)])


def rest():
    """The same for the block as the driver leaves it when it has nothing to do."""
    same = 1024, 0, 0, 0, 1024, 0, 0, 0, 1024
    return ([(CONTROL, REST), (LAST_ON, 0)] + _sum(LAST, same) + [(FIRST_ON, 1)] + _sum(FIRST, same)
            + _table(COLOUR, [number(knot / 4096) for knot in KNOTS]) + _table(OUT, _pairs(_even())) + [(STEPS, 0x71), (CLOCK, 0)])


def seen(told):
    """[(register, value)] in two: those that change the picture, to be told at once, and the others."""
    sums = {CONTROL, FIRST_ON, LAST_ON, *range(FIRST, FIRST + 12), *range(LAST, LAST + 12)}
    return [one for one in told if one[0] in sums], [one for one in told if one[0] not in sums]


class Registers:
    """The chip's registers as memory: told in no time, and it can be seen where the display is in its picture. OSError or
    ValueError where the box does not have that."""

    def __init__(self, path):
        file = os.open(path, os.O_RDWR | os.O_SYNC)
        try:
            memory = mmap.mmap(file, SPAN, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE, offset=BASE)
        finally:
            os.close(file)
        self._all = (ctypes.c_uint32 * (SPAN // 4)).from_buffer(memory)  # each read and written whole

    def __getitem__(self, register):
        return self._all[register]

    def tell(self, told):
        for register, value in told:
            self._all[register] = value

    def at_once(self, told):
        """After the last line of a picture and before the first of the next; gives back whether that was so. Some 50
        millionths of a second for a time of 700 or more: `sleep` first, so that no other thread comes in between."""
        begins, ends = self._all[BEGINS] & 0x1FFF, self._all[ENDS] & 0x1FFF
        last = begins // 2  # not later than half of the way
        end = time.monotonic() + CLOSE
        while 0 < begins < ends and time.monotonic() < end:
            time.sleep(0.0002)
            line = self._all[LINE] >> 16 & 0x1FFF
            if line > ends or line < last:
                self.tell(told)
                return True
        self.tell(told)
        return False


class Chip:
    MARK, WHAT = MARK, "the heat map"

    def __init__(self, log, root="/", folder=None, registers=Registers):
        """`root`, `folder`, `registers`: where the box's files and the mark are, and what tells the chip, others for the tests."""
        self._log, self._root = log, root
        self._mark = os.path.join(folder or tempfile.gettempdir(), self.MARK)
        self._film = self._right = self._first = None  # the last video asked about, since when all is right for it, and it was asked
        self.there = any(name in self._read(NAME) for name in CHIPS) and all(os.path.exists(root + path) for path in (READ, WRITE))
        self._registers = None  # then the driver's files do, a little less well
        if self.there:
            try:
                self._registers = registers(root + MEMORY)
            except (OSError, ValueError) as err:
                log("picture analysis: the video chip is told by its driver only: %s" % err)
            self.there = self._found()
        if os.path.exists(self._mark):
            self._left()

    def _found(self):
        """Whether the box has all else it takes (layer.py)."""
        return True

    def _left(self):
        """Kodi was gone all at once while the block was lent."""
        try:
            if self.control() == OURS:
                self.back()
                self._log("picture analysis: the video chip put back as it was")
            else:
                os.remove(self._mark)
        except (OSError, ValueError) as err:
            self._log("picture analysis: the video chip: %s" % err)

    def _read(self, path):
        try:
            with open(self._root + path, "rb") as file:
                return file.read()
        except OSError:
            return b""

    def control(self):
        """What the block does. OSError or ValueError if it cannot be told."""
        if self._registers:
            return self._registers[CONTROL]
        with open(self._root + READ, "w") as file:
            file.write("0x%x" % (0xFF900000 + (CONTROL << 2)))
        with open(self._root + READ) as file:
            return int(file.read().split("=")[-1].strip(), 16)

    def _write(self, told, first):
        """`first`: whether what shows is told first, not last."""
        sums, others = seen(told)
        if self._registers:
            tell, at_once = self._registers.tell, self._registers.at_once
        else:
            tell = at_once = self._by_driver
        if first:
            at_once(sums)
        tell(others)
        if not first:
            at_once(sums)

    def _by_driver(self, told):
        with open(self._root + WRITE, "w") as file:
            for register, value in told:
                file.write("wv %x %x" % (register, value))
                file.flush()  # one at a time

    def dolby(self):
        return self._read(DOLBY).strip() in (b"Y", b"1")

    def shows(self, kind):
        """Whether the display gets such a video as it is."""
        told = self._read(STATUS).decode("ascii", "replace").strip()
        return kind in COLOURS and told.startswith(SHOWN[kind]) and self.dolby() == (kind == "dovi")

    def kind(self, curve, dolby):
        """How such a video gets to the block: `curve` is how its light is told, `dolby` whether it is in Dolby Vision."""
        return "dovi" if dolby and self.dolby() else curve

    def ready(self, kind, film, began):
        """Whether the block may be lent for that video, None as long as this is not known: the display is still
        changing over to it. `began`: when it did, on the monotonic clock, None if that was before."""
        if not self.there or kind not in COLOURS:
            return False
        now = time.monotonic()
        if film != self._film:
            self._film, self._first, self._right = film, now, None
        try:
            right = self.shows(kind) and self.control() == REST
        except (OSError, ValueError):
            return False
        self._right = (self._right or now) if right else None
        if right and (now - self._right >= SURE or began is None or now - began > SETTLE):
            return True
        return None if now - self._first < SETTLE else False

    def lend(self, kind, given_up=None):
        """Have the block draw the heat map of such a video; gives back whether it does. `given_up`: for what takes longer (layer.py)."""
        with open(self._mark, "w"):
            pass  # first: else nobody would know of it
        self._write(lent(kind), False)
        for wait in (0.0, 0.05):
            time.sleep(wait)
            if self.control() == OURS:
                return True
        self.back()
        return False

    def back(self):
        """The block as it was."""
        self._write(rest(), True)
        self.forget()

    def leave(self):
        """Nobody wants it any more."""
        if self.control() in (OURS, REST):
            self.back()
        else:
            self.forget()

    def taken(self):
        """The block is the driver's again, whatever it does with it."""
        self.forget()

    def wait(self):
        """Until all is put back."""

    def forget(self):
        try:
            os.remove(self._mark)
        except OSError:
            pass


class Loan:
    """The block lent for as long as this is not closed, while `seen()` says that the film's window is there: elsewhere the
    video is small, beside Kodi's menus, and stays as it is. `lost`: the driver needs the block, or it does not answer."""

    def __init__(self, chip, kind, seen, log):
        self.lender = self._chip = chip
        self._kind, self._seen, self._log = kind, seen, log
        self.on = self.lost = False
        self._taken, self._since, self._checked = [], None, 0.0  # when the driver took it; since when it cannot be lent
        self._over = threading.Event()
        self._thread = threading.Thread(target=self._run, name="spatialvision-chip", daemon=True)
        self._thread.start()

    def _run(self):
        try:
            while not self.lost:
                self._look()
                if self._over.wait(EACH):
                    break
        except (OSError, ValueError, RuntimeError) as err:
            self._log("picture analysis: the video chip: %s" % err)
        self.lost = True
        if self.on:
            self.on = False
            try:
                self._chip.leave()
            except (OSError, ValueError) as err:
                self._log("picture analysis: the video chip is not put back: %s" % err)

    def _look(self):
        now, control = time.monotonic(), self._chip.control()
        if self.on and control != OURS:
            self.on = False
            self._chip.taken()
            self._taken = [at for at in self._taken if now - at < WITHIN] + [now]
        if not self._seen():
            if self.on:
                self.on = False
                self._chip.back()
            self._since = None
            return
        if self.on:
            if now - self._checked < CHECK:
                return
            self._checked = now
            if self._chip.shows(self._kind):
                return
            self.on = False  # the display gets something else now
            self._chip.back()
        elif control == REST and len(self._taken) <= AGAIN and self._chip.shows(self._kind):
            self.on = True  # before it is: should it stop halfway, it is put back
            self.on = self._chip.lend(self._kind, self._over.is_set)
            self._since, self._checked, self.lost = None, now, not self.on
            self._log("picture analysis: the video chip %s" % ("draws %s" % self._chip.WHAT if self.on else "does not take it"))
            return
        self._since = self._since or now
        if now - self._since > SETTLE or len(self._taken) > AGAIN:
            self._log("picture analysis: the video chip is needed elsewhere")
            self.lost = True

    def close(self):
        self._over.set()
        self._thread.join(2)
