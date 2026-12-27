"""« Couleurs étendues » and the heat map worked out by the graphics chip (OpenCL), for layer.py: whole pictures of 3840 x 2160, 10 bits a colour,
from one place in memory to another, both shared with the video chip.

    python3 layerglass.py <the copy's file> <the made one's> <what: layer.REAL, SOLID or HEAT> <pq, dovi, fel>

The files are layer.Room's, open already. It says "ready", then waits for "go"; "drawn" once there are whole pictures;
"wrong" and why, if it cannot. "leave" ends it.

The video chip writes a picture from its first line to the last, while the display shows it; a part of it is worked out as soon as
it is there, and all there is by then: so a graphics chip that was held up is soon in time again. The display comes by that part of
what is made one picture later: until then there is time.

In Dolby Vision ("dovi") it is the same picture in another code (ICTCP), which is how it goes on to the display. In a film with a
whole upper layer ("fel") the copy is of the first one alone: what the other adds is told as secondlayer.Second hears it, a line of
JSON each time, and added to each point by how light it is. It is told for Y' and looked up by I: where the two are not the same,
in strong colours, that is a step or two of 1023.

The heat map has each point's own light, made of its red, green and blue: a video's Y' (or I) tells it for greys only, and has a
strong red or blue much darker than it is.

Kodi may be gone all at once, and the video chip still write there: that memory lasts as long as this process does, so this
one then puts all back as the add-on would at its next start, and only then leaves.
"""

import array
import ctypes
import json
import os
import signal
import struct
import sys
import threading
import time
from ctypes import byref, c_char_p, c_int, c_size_t, c_uint, c_uint64, c_void_p

import analysis
import chip
import secondlayer
import upperlayer

LIBRARIES = "libMali.so", "libOpenCL.so.1", "libOpenCL.so"
WIDE, HIGH, LINE = 3840, 2160, 3 * 3840  # layer.py's
ALL_LINES = HIGH  # the display's own
LEAST = HIGH // 4  # lines worked out at a time, at least: each time costs the graphics chip a thousandth of a second more
LINES = 2250  # from one picture of the display to the next, the last ones without a picture
AFTER = 50  # lines after a part's last one until it is in memory
CLOSE = 140  # lines the display is away from a part at least when that is begun: it is slower than the graphics chip
FEW = 3  # whole pictures until they are shown
GPU, SHARED, OWN = 4, 0x40B2, 0x40B4  # OpenCL's own numbers: the kind of chip, the kind of memory, that one
READ_WRITE, READ_COPIED = 1, 4 | 32
PICTURE, ONE, FOUR, HALVES, SHORTS = 0x10F1, 0x10B0, 0x10B5, 0x10DD, 0x10D3  # a picture of two sides, of one number a point, or four: of 16 bits, or 0 to 1 in 16 bits
STEPS = 1024  # the first table: the PQ curve from its beginning to its end
FIRST, EACH, TWICE = 0x38800000, 16, 28  # the second one: from 2 ** -14 nits on, 128 places for each time as light
WHITE = 200.0  # nits the heat map's white has: as Kodi's own windows, and tools/make_chip.py

# Two points at a time, 48 bits: how light the first is, their blue, how light the second is, their red; 12 bits each. What makes
# them light in nits is told by a table, and what tells light on the PQ curve by another: pictures one line high, for that is what the
# chip looks up soonest, and what is between two of their points it works out by itself. A point's last bit of blue tells that it is
# beyond Rec.709 and within P3, that of red that it is beyond P3: for no display is that another colour. The heat map's colours are in a
# third table, by that light on the PQ curve, as the display is told them; a point's own Y' makes the difference between the two.
KERNEL = """
__constant sampler_t AT = CLK_NORMALIZED_COORDS_FALSE | CLK_ADDRESS_CLAMP_TO_EDGE | CLK_FILTER_LINEAR;
#define NITS(code) read_imagef(light, AT, (float2)((code) * LAST + 0.5f, 0.5f)).x
#define CODE(nits) read_imagef(curve, AT, (float2)((float)(as_uint(fmax(nits, LEAST)) - FIRST) * STEP + 0.5f, 0.5f)).x
#define BY(n, a, b, c) (n##0 * (a) + n##1 * (b) + n##2 * (c)), (n##3 * (a) + n##4 * (b) + n##5 * (c)), (n##6 * (a) + n##7 * (b) + n##8 * (c))
inline uint2 pair(uint high, uint low, __read_only image2d_t light, __read_only image2d_t curve, __read_only image2d_t upper, __read_only image2d_t inks) {
  int y0 = high >> 20, u = high >> 8 & 4095u, y1 = (high & 255u) << 4 | low >> 12, v = low & 4095u;
#if DOLBY
  float y = (float)(y0 + y1) * 0.5f / 4095.0f, b = ((float)u - 2048.0f) / 4096.0f, r = ((float)v - 2048.0f) / 4096.0f;
#if UPPER
  float more_light = read_imagef(upper, AT, (float2)(y * 255.0f + 0.5f, 0.5f)).x; int up = convert_int_rte(more_light * WHOLE);
  y += more_light; y0 = clamp(y0 + up, 0, 4095); y1 = clamp(y1 + up, 0, 4095); high = (uint)y0 << 20 | (uint)u << 8 | (uint)y1 >> 4; low = ((uint)y1 & 15u) << 12 | (uint)v;
#endif
  float4 c = (float4)(BY(U, y, b, r), 0.0f), cones = (float4)(NITS(c.x), NITS(c.y), NITS(c.z), 0.0f);
  float4 all3 = fmax((float4)(BY(V, cones.x, cones.y, cones.z), 0.0f), 0.0f);
  float R = all3.x, G = all3.y, B = all3.z, under = -BEYOND * fmax(R, fmax(G, B));
#else
  float y = ((float)(y0 + y1) * 0.5f - 256.0f) / 3504.0f, b = ((float)u - 2048.0f) / 3584.0f, r = ((float)v - 2048.0f) / 3584.0f;
  float R = NITS(y + 1.4746f * r), G = NITS(y - 0.16455f * b - 0.57135f * r), B = NITS(y + 1.8814f * b), under = -BEYOND * fmax(R, fmax(G, B));
#endif
#if HEAT
  float k = CODE(L0 * R + L1 * G + L2 * B), apart = (float)(y0 - y1) * 0.5f / WHOLE;
  float4 one = read_imagef(inks, AT, (float2)((k + apart) * LAST + 0.5f, 0.5f)) * 4095.9375f, two = read_imagef(inks, AT, (float2)((k - apart) * LAST + 0.5f, 0.5f)) * 4095.9375f;
  y0 = convert_int_rte(one.x); y1 = convert_int_rte(two.x); u = convert_int_rte((one.y + two.y) * 0.5f); v = convert_int_rte((one.z + two.z) * 0.5f);
  return (uint2)((uint)y0 << 20 | (uint)u << 8 | (uint)y1 >> 4, ((uint)y1 & 15u) << 12 | (uint)v);
#else
  bool far = under < -BEYOND * DARK && fmin(M0 * R + M1 * G + M2 * B, fmin(M3 * R + M4 * G + M5 * B, M6 * R + M7 * G + M8 * B)) < under;
  bool more = far && fmin(N0 * R + N1 * G + N2 * B, fmin(N3 * R + N4 * G + N5 * B, N6 * R + N7 * G + N8 * B)) < under;
#if REAL
  if (far) return (uint2)((high & 0xFFFFFEFFu) | (more ? 0u : 256u), (low & 0xFFFEu) | (more ? 1u : 0u));
#endif
  float all = L0 * R + L1 * G + L2 * B, k = CODE(all);
  int by = all < LEAST ? 0 : convert_int_rte((k - y) * WHOLE); u = v = 2048;
#if !REAL
  if (far) {
    float db = k * (more ? 0.02f : -0.30f), dr = k * (more ? 0.21f : 0.16f);
#if DOLBY
    float red = NITS(k + 1.4746f * dr), green = NITS(k - 0.16455f * db - 0.57135f * dr), blue = NITS(k + 1.8814f * db);
    cones = (float4)(BY(W, red, green, blue), 0.0f);
    float4 its = (float4)(BY(X, CODE(cones.x), CODE(cones.y), CODE(cones.z)), 0.0f);
    by = convert_int_rte((its.x - y) * WHOLE); u += convert_int_rte(its.y * 4096.0f); v += convert_int_rte(its.z * 4096.0f);
#else
    u += convert_int_rte(db * 3584.0f); v += convert_int_rte(dr * 3584.0f);
#endif
    u = (u & ~1) | (more ? 0 : 1); v = (v & ~1) | (more ? 1 : 0);
  }
#endif
  y0 = clamp(y0 + by, BLACK, 4095); y1 = clamp(y1 + by, BLACK, 4095);
  return (uint2)((uint)y0 << 20 | (uint)u << 8 | (uint)y1 >> 4, ((uint)y1 & 15u) << 12 | (uint)v);
#endif
}
__kernel void turn(__global const uint *restrict from, __global uint *restrict into, __read_only image2d_t light, __read_only image2d_t curve, __read_only image2d_t upper, __read_only image2d_t inks) {
  int at = (get_global_id(0) + get_global_id(1) * GROUPS) * 6; uint4 h = vload4(0, from + at); uint2 t = vload2(0, from + at + 4);
  uint2 a = pair(h.y, h.x >> 16, light, curve, upper, inks), b = pair(h.x << 16 | h.w >> 16, h.w & 0xFFFFu, light, curve, upper, inks);
  uint2 c = pair(h.z, t.y >> 16, light, curve, upper, inks), d = pair(t.y << 16 | t.x >> 16, t.x & 0xFFFFu, light, curve, upper, inks);
  vstore4((uint4)(a.y << 16 | b.x >> 16, a.x, c.x, b.x << 16 | b.y), 0, into + at);
  vstore2((uint2)(d.x << 16 | d.y, c.y << 16 | d.x >> 16), 0, into + at + 4);
}"""
GROUPS = WIDE // 8  # of 8 points, 24 bytes, in a line

# In Dolby Vision the video chip has the picture in ICtCp (BT.2100) once both its layers are put together: 0 to 4095 is all of the PQ
# curve, and the two others are told at SCALED of their size.
CONES = 1688 / 4096, 2146 / 4096, 262 / 4096, 683 / 4096, 2951 / 4096, 462 / 4096, 99 / 4096, 309 / 4096, 3688 / 4096  # Rec.2020's light to its cones'
SCALED = 1.0, 0.2551, 0.5016
ICTCP = tuple(part * value / 4096 for part, line in zip(SCALED, ((2048, 2048, 0), (6610, -13613, 7003), (17933, -17390, -543))) for value in line)


class Wrong(Exception):
    pass


class Described(ctypes.Structure):
    """A picture, as OpenCL is told of it."""

    _fields_ = [("kind", c_uint), ("wide", c_size_t), ("high", c_size_t)] + [(name, c_size_t) for name in ("deep", "many", "line", "sheet")] + [
        ("levels", c_uint), ("samples", c_uint), ("of", c_void_p)]


def tables():
    """((how its numbers are written, how many, they), ...): the nits of the PQ curve from its beginning to its end, then that curve's
    number for nits, 128 places for each time as light."""
    def nits(k):
        return struct.unpack("f", struct.pack("I", FIRST + (k << EACH)))[0]

    curve = array.array("H", [round(65535 * min(1.0, analysis.to_pq(nits(k)))) for k in range((TWICE << 23 - EACH) + 1)])
    return (HALVES, STEPS, struct.pack("%de" % STEPS, *(analysis.from_pq(k / (STEPS - 1)) for k in range(STEPS)))), (SHORTS, len(curve), curve.tobytes())


def inks(kind):
    """The same of the heat map's colours, for each of STEPS brightnesses on the PQ curve: the three numbers the display is told, of 12 bits
    and what is between two of them, and one that is not used."""
    found = array.array("H")
    for k in range(STEPS):
        told = [value / 255 for value in analysis.ink(analysis.from_pq(k / (STEPS - 1)))]
        light = [WHITE * value for value in analysis.by(analysis.FROM_709, *(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in told))]
        if kind == "pq":
            r, g, b = map(analysis.to_pq, light)
            y = sum(part * value for part, value in zip(analysis.LUMA, (r, g, b)))
            three = 256 + 3504 * y, 2048 + 3584 * (b - y) / 1.8814, 2048 + 3584 * (r - y) / 1.4746
        else:
            y, b, r = analysis.by(ICTCP, *map(analysis.to_pq, analysis.by(CONES, *light)))
            three = 4095 * y, 2048 + 4096 * b, 2048 + 4096 * r
        found.extend([round(16 * value) for value in three] + [0])
    return SHORTS, STEPS, found.tobytes()


def back(m):
    """The nine numbers that undo those."""
    a, b, c, d, e, f, g, h, i = m
    all_ = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    return tuple(value / all_ for value in (e * i - f * h, c * h - b * i, b * f - c * e, f * g - d * i, a * i - c * g, c * d - a * f, d * h - e * g, b * g - a * h, a * e - b * d))


def options(what, kind):
    """What the program is made with."""
    told = {"REAL": "%d" % (what == "real"), "HEAT": "%d" % (what == "heat"), "GROUPS": "%d" % GROUPS, "FIRST": "%du" % FIRST, "STEP": "%.17ff" % 2.0 ** -EACH, "LAST": "%d.0f" % (STEPS - 1), "LEAST": "%.17ff" % 2.0 ** -14,
            "BEYOND": "%.6ff" % analysis.BEYOND, "DARK": "%.6ff" % analysis.DARK}
    dolby = kind != "pq"
    told.update(DOLBY="%d" % dolby, UPPER="%d" % (kind == "fel"), BLACK="0" if dolby else "256", WHOLE="4095.0f" if dolby else "3504.0f")
    for name, numbers in (("M", analysis.TO_709), ("N", analysis.TO_P3), ("L", analysis.LUMA), ("U", back(ICTCP)), ("V", back(CONES)), ("W", CONES), ("X", ICTCP)):
        told.update(("%s%d" % (name, k), "(%.8ff)" % value) for k, value in enumerate(numbers))
    return "-cl-fast-relaxed-math " + " ".join("-D%s=%s" % each for each in told.items())


def library():
    """Whether this box has what it takes: Wrong if not."""
    for name in LIBRARIES:
        try:
            found = ctypes.CDLL(name)
            found.clImportMemoryARM, found.clEnqueueNDRangeKernel  # noqa: B018
            return found
        except (OSError, AttributeError):
            continue
    raise Wrong("nothing to ask it by")


class Glass:
    """The graphics chip, with those two pictures."""

    _library = staticmethod(library)

    def __init__(self, copied, made, what, kind):
        """`what`: layer.REAL, SOLID or HEAT; `kind`: "pq", "dovi" or "fel"."""
        cl = self._cl = self._library()
        for name in ("clCreateContext", "clCreateCommandQueue", "clCreateImage", "clCreateProgramWithSource", "clCreateKernel"):
            getattr(cl, name).restype = c_void_p
        platform, device, count = c_void_p(), c_void_p(), c_uint()
        self._right(cl.clGetPlatformIDs(1, byref(platform), byref(count)), "no chip")
        self._right(cl.clGetDeviceIDs(platform, c_uint64(GPU), 1, byref(device), byref(count)), "no chip")
        context = self._made(cl.clCreateContext, None, 1, byref(device), None, None)
        self._queue = self._made(cl.clCreateCommandQueue, context, device, c_uint64(0))
        self._context, self._device, self._kind, self._kernels = context, device, kind, {}
        self._given = [self._shared(context, each) for each in (copied, made)] + [self._picture(context, *each) for each in tables()]
        self._upper = self._picture(context, HALVES, secondlayer.LEVELS, bytes(2 * secondlayer.LEVELS))
        self._given.append(self._upper)
        self._kernel = self.ready(what)

    def ready(self, what):
        """That program, made once: it takes a moment, during which the one there is goes on."""
        if what in self._kernels:
            return self._kernels[what]
        cl, context = self._cl, self._context
        given = [*self._given, self._picture(context, *(inks(self._kind) if what == "heat" else (SHORTS, 1, bytes(8))), FOUR)]
        program = self._made(cl.clCreateProgramWithSource, context, 1, byref(c_char_p(KERNEL.encode())), None)
        self._right(cl.clBuildProgram(program, 1, byref(self._device), options(what, self._kind).encode(), None, None), "it does not take this")
        kernel = self._made(cl.clCreateKernel, program, b"turn")
        for k, each in enumerate(given):
            self._right(cl.clSetKernelArg(kernel, k, c_size_t(ctypes.sizeof(c_void_p)), byref(each)), "it does not take this memory")
        self._kernels[what] = kernel
        return kernel

    def draw(self, kernel):
        """With that one from now on."""
        self._kernel = kernel

    def _shared(self, context, file):
        """One of the two pictures: that file's memory."""
        self._cl.clImportMemoryARM.restype = c_void_p
        kind = (ctypes.c_ssize_t * 3)(SHARED, OWN, 0)
        return self._made(self._cl.clImportMemoryARM, context, c_uint64(READ_WRITE), kind, byref(c_int(file)), c_size_t(LINE * HIGH))

    def _picture(self, context, numbers, wide, data, many=ONE):
        told = Described(PICTURE, wide, 1)
        data = ctypes.create_string_buffer(data, len(data))
        return self._made(self._cl.clCreateImage, context, c_uint64(READ_COPIED), byref((c_uint * 2)(many, numbers)), byref(told), data)

    @staticmethod
    def _right(told, why):
        if told:
            raise Wrong("%s (%d)" % (why, told))

    def _made(self, make, *what):
        wrong = c_int()
        found = make(*what, byref(wrong))
        self._right(wrong.value or not found, make.__name__)
        return c_void_p(found)

    def add(self, light):
        """What the upper layer adds from now on, for each of so many brightnesses, as parts of the PQ curve."""
        three = c_size_t * 3
        told = struct.pack("%de" % secondlayer.LEVELS, *light)
        self._right(self._cl.clEnqueueWriteImage(self._queue, self._upper, 1, three(), three(secondlayer.LEVELS, 1, 1), c_size_t(0), c_size_t(0), told, 0, None, None), "it takes no light")

    def turn(self, first, lines):
        """Those lines, worked out when this comes back."""
        cl, two = self._cl, c_size_t * 2
        self._right(cl.clEnqueueNDRangeKernel(self._queue, self._kernel, 2, two(0, first), two(GROUPS, lines), None, 0, None, None), "it takes no more")
        self._right(cl.clFinish(self._queue), "it stopped")


class Turns:
    """One picture after the other, each part when its turn is there: next() works one out if so, else tells how many seconds it is
    until then. `line`: where the display is now; `begins`: the first line with a picture."""

    def __init__(self, turn, line, begins, pace, anew=lambda since: None, before=lambda: None, place=(0, HIGH)):
        """`pace`: seconds a line takes; `anew`: what is done before each picture, told how many seconds ago the chip was given it:
        the display shows it from the next one on. It gives back whether to leave that one out. `before`: called again and again
        until a picture's last part is there, which is when the display is between two of them. `place`: the first line of the display
        the picture is on, and how many."""
        self._place = place
        self._turn, self._line, self._begins, self._pace, self._anew, self._before = turn, line, begins, pace, anew, before
        self._first, self.whole, self._out = 0, 0, False  # the next line; pictures made; whether this one is left out

    def _shown(self, line):
        """Which of its lines the display is at when it comes by that one of the picture."""
        top, high = self._place
        return top + line * high / HIGH

    @staticmethod
    def _copied(line):
        """And when the copy has it."""
        return line * ALL_LINES / HIGH

    def next(self):
        least = min(LEAST, HIGH - self._first)
        there = max(self._copied(self._first + least), self._shown(self._first + least)) + AFTER  # the copy has them, and the last picture's were shown
        if self._first + least == HIGH:
            self._before()
        past = (self._line() - self._begins - there) % LINES  # lines since so many are there
        if past > LINES + min(self._copied(self._first), self._shown(self._first)) - there - CLOSE:
            return max(0.0003, 0.9 * (LINES - past) * self._pace)
        if not self._first:
            self._out = self._anew((LINES + past + there) * self._pace)
        (top, high), at = self._place, there + past - AFTER
        lines = max(least, min(HIGH - self._first, int(at * HIGH / ALL_LINES) - self._first, int((at - top) * HIGH / high) - self._first))
        if not self._out:
            self._turn(self._first, lines)
        self._first = (self._first + lines) % HIGH
        self.whole += not (self._first or self._out)
        return 0.0


def _say(text):
    try:
        os.write(1, text.encode() + b"\n")
    except OSError:
        pass  # nobody hears it any more: _listen() will find that out


class Others:
    """What is to be drawn instead of what there is, made ready beside it."""

    def __init__(self):
        self.last, self.next = None, None  # the last one asked for; it, once it is ready: (it, its program)

    def ask(self, glass, asked):
        """`asked`: its number and what it is."""
        self.last = asked
        threading.Thread(target=self._make, args=(glass, asked), daemon=True).start()

    def _make(self, glass, asked):
        try:
            made = glass.ready(asked.split()[1])
        except (Wrong, OSError, ValueError):
            return  # the add-on does not hear of it, and has all made anew
        if asked == self.last:
            self.next = asked, made


def _listen(heard, second, turn):
    """What the add-on says: "go", "leave"; None once it is gone. `turn` is what is asked for with "turn", the rest is for `second`."""
    for line in sys.stdin.buffer:
        line = line.decode("ascii", "replace").strip()
        if line.startswith("{"):
            second.hear(json.loads(line))
        elif line.startswith("turn "):
            turn(line[5:])
        else:
            heard.append(line)
    heard.append(None)


def _put_back():
    """As the add-on does at its start, if it was gone all at once: until no chip has that memory any more."""
    import layer

    found = layer.Layer(lambda text: None)
    found.wait()
    end = time.monotonic() + 60
    registers = chip.Registers("/" + chip.MEMORY)
    while (registers[layer.TAKEN] & 0x77 or registers[layer.OVER]) and time.monotonic() < end:
        time.sleep(0.5)
        found._put_back()


def main(copied, made, what, kind="pq", top=0, high=HIGH, wide=WIDE):
    global WIDE, HIGH, LINE, GROUPS, LEAST
    WIDE, HIGH, LINE, GROUPS = int(wide), int(wide) * 9 // 16, 3 * int(wide), int(wide) // 8
    LEAST = HIGH // 4
    for each in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):  # as when Kodi is stopped: what is said next tells what to do
        signal.signal(each, signal.SIG_IGN)
    sys.setswitchinterval(0.0005)  # the drawing does not wait for what is made beside it
    heard, second, added, green, others, turned = [], secondlayer.Second(), None, False, Others(), None
    threading.Thread(target=_listen, args=(heard, second, lambda asked: others.ask(glass, asked)), daemon=True).start()
    try:
        glass = Glass(int(copied), int(made), what, kind)
        registers = chip.Registers("/" + chip.MEMORY)
        watch = upperlayer.Watch(registers) if kind == "fel" else None
        _say("ready")
        while not heard:
            time.sleep(0.002)
        if heard[-1] == "go":
            try:
                os.sched_setscheduler(0, os.SCHED_RR, os.sched_param(5))  # it has little to do, but in time
            except OSError:
                pass

            def before():
                nonlocal green
                green = green or bool(watch and watch.adds())  # the driver told the chip all anew: the next one is green

            def anew(since):
                nonlocal added, green, turned
                if green:
                    upperlayer.let_add(registers, 0)
                    green = False
                    return True
                light = second.light(time.monotonic() - since) or added  # the last one, until that of another place in the film is known
                if light is not added:
                    glass.add(light)
                    added = light
                if turned:  # a picture was made with it, whole
                    _say("turned%s" % turned)
                    turned = None
                if others.next:
                    (asked, made), others.next = others.next, None
                    glass.draw(made)
                    turned = asked.split()[0]
                return False

            turns = Turns(glass.turn, lambda: registers[chip.LINE] >> 16 & 0x1FFF, registers[chip.BEGINS] & 0x1FFF, 1 / 24 / LINES, anew, before, (int(top), int(high)))
            told = False
            while heard[-1] == "go":
                wait = turns.next()
                if wait:
                    time.sleep(wait)
                if not told and turns.whole >= FEW:
                    told = True
                    _say("drawn")
    except (Wrong, OSError, ValueError) as err:
        _say("wrong %s" % err)
        while not heard or heard[-1] == "go":  # the memory is still in use
            time.sleep(0.02)
    if "leave" not in heard:
        _put_back()


if __name__ == "__main__":
    main(*sys.argv[1:])
    os._exit(0)  # at once: the graphics chip's library takes a second to go
