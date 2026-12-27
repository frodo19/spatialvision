"""The tools of the picture's analysis made by the box's graphics chip: one picture of those beside one another, another for each
picture of the video, or for one in two (`Plots.every`), whatever there is in them.

What is written, the scales and the frames are scopes.py's, drawn there when they change: here only what goes by with the video
is made again, all those parts on one sheet, for each time something is read back the graphics chip waits for Kodi's own work.
Each point of the video's picture is sent where it belongs in
a tool, and how many came to each place is how strong its mark is: scopes.py's own sums, without its steps.
"""

import ctypes
import mmap
import os
import time
from ctypes import byref, c_float, c_int, c_uint, c_void_p

import analysis
import gpu
import scopes
from filters import Missing, copier
from keptfiles import HEAD, head
from sheet import BLEND, ONE

R8, RED, POINT, ADD = 0x8229, 0x1903, 0, 1  # a number a point; dots; what comes is added to what is there
ROWS = 512  # lines on which the histogram counts: no more than 255 points of a kind on each, of the most there are (scopes.Histogram.ALL)
FEW = 65000  # points of the picture: with more, one in two each way is enough for all but the waveform and the histogram
MOST = 15.0  # the logarithm of more points than scopes.Histogram.ALL
KEPT = 3  # pictures after which Kodi has no more use for one
AT_ONCE = 4  # of these pictures for one of the video's, at most: Kodi is given them all at the same moment (atonce.py)

# One point in so many of the video's picture: its red, green and blue, and its brightness on the PQ curve.
SOME = "uniform int each; void main() { vec3 c = given(ivec2(gl_FragCoord.xy) * each); told = vec4(c, toPq(shown(dot(luma, lit(c))))); }"
# The points themselves: `inside`, where they are taken, without the black bars, and how many, so far `apart`; `size`, of what
# they are drawn on.
DOTS = """#version 300 es
precision highp float; precision highp int; uniform highp sampler2D some; uniform ivec4 inside; uniform int apart; uniform vec2 size;
%s
void main() {
  vec4 one = texelFetch(some, inside.xy + ivec2(gl_VertexID %% inside.z, gl_VertexID / inside.z) * apart, 0); vec2 at;
  %s
  gl_PointSize = 1.0; gl_Position = vec4(at / size * 2.0 - 1.0, 0.0, 1.0);
}"""
AWAY = "at = vec2(-9.0);"
SPREAD = "uniform float columns; uniform int kinds;", """float code = kinds == 1 ? one.a : one[gl_InstanceID];
  at = vec2(float(gl_InstanceID) * columns + floor(float(gl_VertexID % inside.z) * columns / float(inside.z)), floor(code * 255.0 + 0.5)) + 0.5;"""
COUNTED = "", "at = vec2(floor(one.a * 255.0 + 0.5), float(gl_VertexID %% %d)) + 0.5;" % ROWS
# The picture comes in 256 steps: as they are, they would draw a grid. Each point is put anywhere in its own step, always at the
# same place (scopes.js does as much).
LOOSE = """vec3 loose(vec3 v) {
  uint h = uint(gl_VertexID) * 2654435761u; h ^= h >> 15; h *= 2246822519u; h ^= h >> 13; h *= 3266489917u; h ^= h >> 16;
  return clamp(v + (vec3(h & 255u, (h >> 8) & 255u, (h >> 16) & 255u) / 256.0 - 0.498) / 255.0, 0.0, 1.0);
}
"""
CIE = LOOSE + """uniform vec3 place; uniform float least; uniform mat3 sums;  // whose first two, divided by the third, are its place
float fromPq(float v) { float p = pow(max(v, 0.0), 1.0 / 78.84375); return 10000.0 * pow(max(p - 0.8359375, 0.0) / (18.8515625 - 18.6875 * p), 1.0 / 0.1593017578125); }
float nits(float v) { return %s; }""", """vec3 v = loose(one.rgb), all = sums * vec3(nits(v.r), nits(v.g), nits(v.b));
  if (max(one.r, max(one.g, one.b)) * 255.0 < least - 0.5) %s
  else at = floor(place.xy + vec2(all.x, -all.y) / all.z * place.z) + 0.5;""" % AWAY
VECTOR = LOOSE + "uniform vec3 place, blue, red;", """vec3 v = loose(one.rgb); vec2 far = floor(vec2(dot(blue, v), -dot(red, v)) * place.z + 0.5);
  if (dot(far, far) >= place.z * place.z || far == vec2(0.0) && one.rgb == vec3(0.0)) %s
  else at = place.xy + far + 0.5;""" % AWAY
ONE_MORE = "#version 300 es\nprecision highp float; out vec4 told; void main() { told = vec4(1.0 / 255.0); }"
# A number from 0 to 1 in two bytes, and back.
TWO = "vec4 two(float v) { v = floor(v * 65535.0 + 0.5); return vec4(floor(v / 256.0), mod(v, 256.0), 0.0, 255.0) / 255.0; }\nfloat one(vec4 v) { return (v.r * 65280.0 + v.g * 255.0) / 65535.0; }\n"
SUMS = gpu.HEAD + """
void main() {
  float all = 0.0; for (int k = 0; k < %d; k++) all += texelFetch(from, ivec2(gl_FragCoord.x, k), 0).r;
  all = floor(all * 255.0 + 0.5); told = vec4(floor(all / 65536.0), floor(mod(all, 65536.0) / 256.0), mod(all, 256.0), 255.0) / 255.0;
}""" % ROWS
# A bar of the histogram has its part of each number, which stands for all from half a step below to half one above.
BARS = gpu.HEAD + TWO + """
uniform float bars, times;
void main() {
  float bar = floor(gl_FragCoord.x), all = 0.0;
  for (int k = max(0, int((bar / bars) * 255.0) - 1); k <= min(255, int((bar + 1.0) / bars * 255.0) + 1); k++) {
    float low = max(0.0, (float(k) - 0.5) / 255.0 * bars), high = max(0.01, (float(k) + 0.5) / 255.0 * bars);
    float part = (min(high, bar + 1.0) - max(low, bar)) / (high - low);
    if (part > 0.0) all += part * dot(texelFetch(from, ivec2(k, 0), 0).rgb, vec3(65536.0, 256.0, 1.0)) * 255.0;
  }
  told = two(log(1.0 + all * times) / %.1f);
}""" % MOST
HIGHEST = gpu.HEAD + TWO + """
void main() { float most = 0.0; for (int k = 0; k < textureSize(from, 0).x; k++) most = max(most, one(texelFetch(from, ivec2(k, 0), 0))); told = two(most); }"""

# What is laid down: the corners of a box on the picture made, and where each point is in it.
BOX = """#version 300 es
precision highp float; uniform vec4 box; uniform vec2 size; out vec2 at;
void main() { vec2 corner = vec2(gl_VertexID & 1, gl_VertexID >> 1); at = corner * box.zw; gl_Position = vec4((box.xy + at) / size * 2.0 - 1.0, 0.0, 1.0); }"""
# Colours are as a DDS file has them: blue first, as they are and not as light as they are opaque. `under`: what is in the
# whole window before, of which this is the part from `offset` on.
LAID = """#version 300 es
precision highp float; precision highp int; uniform highp sampler2D from, more, under; uniform vec4 box; uniform vec2 offset; in vec2 at; out vec4 told;
vec4 over_(vec3 ink, float s) { vec4 u = texelFetch(under, ivec2(at + offset), 0).bgra; float a = s + u.a * (1.0 - s); return vec4(a > 0.0 ? (ink * s + u.rgb * u.a * (1.0 - s)) / a : ink, a).bgra; }
"""
INKS = LAID + "void main() { float n = texelFetch(from, ivec2(at + offset), 0).r; if (n == 0.0) discard; told = texelFetch(more, ivec2(n * 255.0 + 0.5, 0), 0).bgra; }"
STRONG = """float strong(float n, float times, float gain) { return n < 0.5 ? 0.0 : min(1.0, 0.16 + log(1.0 + n * times) * gain); }
float marks(ivec2 p) { float n = 0.0; for (int k = 0; k < 4; k++) n += texelFetch(from, max(p - ivec2(k & 1, k >> 1), ivec2(0)), 0).r; return floor(n * 255.0 + 0.5); }
"""  # each mark is two points wide and high
# `more`: which numbers each line has, the first and how many; `over`: how wide each of them is.
COUNTS = LAID + STRONG + """uniform float columns, times, gain, over; uniform mat3 inks;
float mark(float kind, float x) {
  vec2 which = floor(texelFetch(more, ivec2(at.y, 0), 0).rg * 255.0 + 0.5); float n = 0.0;
  int column = int(kind * columns + floor(x * columns / over)); if (x >= over) which.y = 0.0;
  for (int k = 0; k < int(which.y); k++) n += texelFetch(from, ivec2(column, int(which.x) + k), 0).r;
  return strong(floor(n * 255.0 + 0.5), times, gain);
}
"""
SPREADS = COUNTS + "void main() { float kind = floor(at.x / (over + 12.0)); told = over_(inks[int(kind)], mark(kind, at.x - kind * (over + 12.0))); }"  # 12 apart
# The waveform where it is not drawn as a parade is (scopes.Wave): how opaque a mark is there.
WAVES = COUNTS + """uniform vec3 part;
float opaque(float s) { return part.z * pow(min(1.0, s / part.x), part.y); }
"""
PLAIN = WAVES + "void main() { told = over_(inks[0], opaque(mark(0.0, at.x))); }"
UP = "float up(float height) { return clamp((height - %.6f) / %.6f, 0.0, 1.0); }\n"
SHINING = WAVES + """uniform highp sampler2D shine; uniform vec2 much;
%svec2 glow(ivec2 p) { return texelFetch(shine, clamp(p, ivec2(0), textureSize(shine, 0) - 1), 0).rg; }
void main() {
  float height = 1.0 - at.y / box.w, s = mark(0.0, at.x), most = up(height), a = mix(opaque(s), pow(min(1.0, s * 1.77), 1.15), most), around = 0.0;
  if (height > %.6f) {
    vec2 p = vec2(at.x / over, height) * vec2(textureSize(shine, 0)) - 0.5, part = fract(p); ivec2 q = ivec2(floor(p));
    vec2 all = mix(mix(glow(q), glow(q + ivec2(1, 0)), part.x), mix(glow(q + ivec2(0, 1)), glow(q + ivec2(1, 1)), part.x), part.y);
    around = dot(all, much) * (1.0 - a);
  }
  told = over_(a + around > 0.0 ? (mix(inks[0], inks[1], most) * a + inks[2] * around) / (a + around) : inks[0], a + around);
}"""
# Its glow, in square places: how much each has of what shines, then the same with those around.
SHINES = gpu.HEAD + STRONG + """uniform float columns, times, gain; const float CELLS = %d.0;
%svoid main() {
  told = vec4(0.0, 0.0, 0.0, 1.0); float each = 256.0 / CELLS, first = floor(gl_FragCoord.y) * each, all = 0.0; if (up((first + each) / 255.0) == 0.0) return;
  float left = floor(gl_FragCoord.x) * columns / wide_; int from_ = int(left), to = max(from_ + 1, int(left + columns / wide_));
  for (float code = first; code < first + each; code++) for (int x = from_; x < to; x++)
    all += up(code / 255.0) * min(1.0, strong(floor(texelFetch(from, ivec2(x, code), 0).r * 255.0 + 0.5), times, gain) * 1.95);
  told.r = all / (each * float(to - from_));
}"""
SPREAD_OUT = gpu.HEAD + """
void main() {
  float all = 0.0, whole = 0.0; ivec2 p = ivec2(gl_FragCoord.xy), last = textureSize(from, 0) - 1;
  for (int k = 0; k < %d; k++) { ivec2 far = ivec2(k %% %d, k / %d) - %d, q = p + far; float share = exp(-float(far.x * far.x + far.y * far.y) / %.2f); whole += share; if (q == clamp(q, ivec2(0), last)) all += share * texelFetch(from, q, 0).r; }
  told = vec4(texelFetch(from, p, 0).r, all / whole, 0.0, 1.0);
}"""
HISTOGRAM = LAID + TWO + """uniform sampler2D inks; uniform float bars;
void main() {
  float x = floor(at.x), bar = floor(at.x * bars / box.z), left = floor(bar * box.z / bars + 0.5), right = floor((bar + 1.0) * box.z / bars + 0.5);
  if (x < left) { bar -= 1.0; right = left; } else if (x >= right) { bar += 1.0; right = floor((bar + 1.0) * box.z / bars + 0.5); }
  float tall = one(texelFetch(from, ivec2(bar, 0), 0)) / max(one(texelFetch(more, ivec2(0), 0)), 0.0001) * box.w, s = x == right - 1.0 ? 0.0 : clamp(tall - (box.w - 1.0 - floor(at.y)), 0.0, 1.0);
  told = over_(texelFetch(inks, ivec2(bar, 0), 0).rgb, s);
}"""
# Where a colour is on the CIE diagram, as light as it can be there. Each mark is a point and a part of those around it.
COLOUR = LAID + """uniform vec3 place; uniform float times; uniform mat3 to709;  // from where it is there
void main() {
  ivec2 p = ivec2(at + offset); float n = 0.0;
  for (int k = 0; k < 9; k++) { ivec2 far = ivec2(k % 3, k / 3) - 1; n += texelFetch(from, p + far, 0).r * (far.x * far.y == 0 ? 255.0 : 89.0); }
  vec3 light = max(to709 * vec3((at.x + offset.x - place.x) / place.z, (place.y - at.y - offset.y) / place.z, 1.0), 0.0);
  told = over_(pow(light / max(0.0001, max(light.r, max(light.g, light.b))), vec3(1.0 / 1.8)), n < 0.3 ? 0.0 : min(1.0, 0.622 + log(1.0 + n * times) * 0.108));
}"""
HUE = LAID + STRONG + """uniform vec3 place; uniform float times;
void main() {
  vec2 at = at + offset; float s = strong(marks(ivec2(at)), times, 0.2); vec2 far = (at - place.xy) / place.z;
  told = over_(clamp(vec3(0.62 - far.y * 1.1, 0.62 - far.x * 0.25 + far.y * 0.45, 0.62 + far.x * 1.1), 0.0, 1.0), s > 0.0 ? 0.43 + 0.57 * s : 0.0);
}"""

# The picture itself, at its `place` in its box: `from` has the numbers of its colours, `more` those colours; between its points too.
NUMBERED, REAL = "texelFetch(more, ivec2(texelFetch(from, p, 0).g * 255.0 + 0.5, 0), 0).rgb", "texelFetch(from, p, 0).bgr"  # the colours of a point; those themselves
PICTURE = LAID + """uniform vec4 lit, place;
vec3 told_(ivec2 p) { ivec2 size = textureSize(from, 0); p = clamp(p, ivec2(0), size - 1); vec2 c = vec2(p); if (c.x < lit.x || c.y < lit.y || c.x >= lit.z || c.y >= lit.w) return vec3(0.0); return %s; }
void main() {
  vec2 p = floor(at) + 0.5 - place.xy;
  if (p.x < 0.0 || p.y < 0.0 || p.x > place.z || p.y > place.w) { told = vec4(0.0, 0.0, 0.0, 1.0); return; }
  p = p / place.zw * vec2(textureSize(from, 0)) - 0.5; vec2 part = fract(p); ivec2 q = ivec2(floor(p));
  told = vec4(mix(mix(told_(q), told_(q + ivec2(1, 0)), part.x), mix(told_(q + ivec2(0, 1)), told_(q + ivec2(1, 1)), part.x), part.y), 1.0).bgra;
}"""


class _Frame:
    """A picture drawn on."""

    def __init__(self, glass, wide, high, kind=gpu.RGBA8):
        self.gl, self.wide, self.high, self.made, self.number = glass.gl, wide, high, glass.texture(wide, high, kind), c_uint()
        gl = self.gl
        gl.glGenFramebuffers(1, byref(self.number))
        gl.glBindFramebuffer(gpu.FRAME, self.number)
        gl.glFramebufferTexture2D(gpu.FRAME, gpu.COLOUR, gpu.TEXTURE, self.made, 0)
        if gl.glCheckFramebufferStatus(gpu.FRAME) != gpu.COMPLETE:
            raise Missing("the graphics chip does not take this size")

    def on(self, clear=False):
        self.gl.glBindFramebuffer(gpu.FRAME, self.number)
        self.gl.glViewport(0, 0, self.wide, self.high)
        if clear:
            self.gl.glClear(0x4000)


class _Program:
    """One of the above, what it is told given by name: a number, some of them, a picture."""

    def __init__(self, glass, fragment, vertex=gpu.ALL):
        whole, gpu.ALL = gpu.ALL, vertex
        try:
            self.number = glass.program(fragment)
        finally:
            gpu.ALL = whole
        self.gl, self._where, self._told, self._pictures = glass.gl, {}, {}, []

    def use(self, **told):
        gl = self.gl
        gl.glUseProgram(self.number)
        unit = 0
        for name, value in told.items():
            if isinstance(value, c_uint):  # a picture
                if name not in self._pictures:
                    self._pictures.append(name)
                    gl.glUniform1i(self._at(name), self._pictures.index(name))
                unit = self._pictures.index(name)
                gl.glActiveTexture(0x84C0 + unit)
                gl.glBindTexture(gpu.TEXTURE, value)
            elif self._told.get(name) != value:
                self._told[name], at = value, self._at(name)
                if isinstance(value, (bool, int)):
                    gl.glUniform1i(at, value)
                elif isinstance(value, float):
                    gl.glUniform1f(at, value)
                elif len(value) == 9:
                    gl.glUniformMatrix3fv(at, 1, 0, (c_float * 9)(*gpu._columns(value)))
                elif isinstance(value[0], int):
                    gl.glUniform4iv(at, 1, (c_int * 4)(*value))
                else:
                    getattr(gl, "glUniform%dfv" % len(value))(at, 1, (c_float * len(value))(*value))
        if unit:
            gl.glActiveTexture(0x84C0)

    def _at(self, name):
        if name not in self._where:
            self._where[name] = self.gl.glGetUniformLocation(self.number, name.encode())
        return self._where[name]


class _File:
    """One of the pictures' files, `wide` x `high`, its place kept from one to the next: only what changed is put there."""

    def __init__(self, path, wide, high, windows):
        self.path, self.line, size = path, 4 * wide, HEAD + 4 * wide * high
        file = os.open(path, os.O_RDWR | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.ftruncate(file, size)
            self.place = mmap.mmap(file, size)
        finally:
            os.close(file)
        self.place[:HEAD] = head(wide, high)
        self.points, self.number, self.old = (ctypes.c_char * (size - HEAD)).from_buffer(self.place, HEAD), 0, set(windows)
        self._at = ctypes.addressof(self.points)

    def put(self, copy, at, points, line, wide, high):
        """`wide` x `high` of them there, `line` bytes from one line to the next where they are."""
        copy(self._at + at[1] * self.line + 4 * at[0], self.line, points, line, 4 * wide, high)


class _Window:
    """One window: where it is in its picture, what is under what goes by, and the `area` of it that does, which is made
    again each time, `laid` on the sheet of all those."""

    def __init__(self, glass, at, size):
        self.at, self.size, self.under, self.points = at, size, glass.texture(*size), bytes(4 * size[0] * size[1])
        self.colours = self.over = self.area = self.laid = self.made = None


class _Picture:
    """Some windows beside one another, as one picture on the video at `box`; its files."""

    def __init__(self, glass, box, scale, members):
        self.box, self.files = box, []
        # Each place and each size was rounded by itself: none may go beyond the picture's own edge, where its file ends.
        self.wide, self.high = (max(round(box[2 + k] / scale), *(size[k] for _, _, size in members)) for k in (0, 1))
        self.windows = {name: _Window(glass, (min(at[0], self.wide - size[0]), min(at[1], self.high - size[1])), size) for name, at, size in members}
        self.new, self.made = True, False  # whether something else is written in it; whether what goes by is made for now
        self.sheet = self.points = None

    def lay_out(self, glass):
        """The sheet of what goes by: those parts beside one another, in rows."""
        parts = [window for window in self.windows.values() if window.area]
        wide, x, y, down = max((window.area[2] for window in parts), default=0), 0, 0, 0
        for window in sorted(parts, key=lambda window: -window.area[3]):
            if x + window.area[2] > wide:
                x, y, down = 0, y + down, 0
            window.laid = x, y
            x, down = x + window.area[2], max(down, window.area[3])
        if parts:
            self.sheet, self.points = _Frame(glass, wide, y + down), (ctypes.c_char * (4 * wide * (y + down)))()


def _both(m, n):
    """What does as `n` then `m`, three lines of three numbers each."""
    return tuple(float(sum(m[3 * row + k] * n[3 * k + column] for k in range(3))) for row in range(3) for column in range(3))


def bgra(points, inks):
    """Those numbers as their colours, blue first."""
    told = bytearray(4 * len(points))
    for k, part in enumerate((2, 1, 0, 3)):
        told[k::4] = bytes(points).translate(bytes(ink[part] if part < len(ink) else 255 for ink in inks).ljust(256, b"\0"))
    return bytes(told)


class Plots:
    """The tools' windows, and the picture's own if it is with them. `eye`: gpu.Eye, which has the video's picture there; `sheets`:
    scopes.sheets()'s; `tools`: {name: scopes' own}, for what does not change; `inks`: the picture's colours, None if it has them itself (gpu.REAL)."""

    def __init__(self, eye, tables, sheets, tools, inks, fine=False):
        """`fine`: what does not change is under all this, drawn finer (scopes.areas()): there is nothing here but what goes by."""
        self._eye, self._tables, self._glass, self._copy = eye, tables, eye._glass, copier()
        gl = self._gl = eye._gl
        for name, takes in (("glDrawArraysInstanced", (c_uint, c_int, c_int, c_int)), ("glUniform1f", (c_int, c_float)), ("glUniform4iv", (c_int, c_int, c_void_p)),
                            ("glUniform2fv", (c_int, c_int, c_void_p)), ("glClearColor", (c_float,) * 4)):
            function = getattr(gl, name)
            function.restype, function.argtypes = None, takes
        glass = self._glass
        gl.glClearColor(0.0, 0.0, 0.0, 0.0)
        gl.glBlendFunc(ONE, ADD)
        self._each, self._size = eye.wide // 480, (480, eye.high // (eye.wide // 480))
        self._some = gpu._Step(glass, eye.known(tables) + SOME, *self._size)
        eye.told(self._some.program)
        gl.glUniform1i(gl.glGetUniformLocation(self._some.program, b"each"), self._each)
        one = lambda what: _Program(glass, ONE_MORE, DOTS % what)  # noqa: E731
        laid = lambda text: _Program(glass, text, BOX)  # noqa: E731
        self._inks = laid(INKS)
        self.pictures = [_Picture(glass, *each) for each in sheets]
        self._windows = {name: (picture, window) for picture in self.pictures for name, window in picture.windows.items()}
        kinds = {"wave": (self._spread, one(SPREAD), laid(SPREADS)), "histogram": (self._histogram, one(COUNTED), laid(HISTOGRAM)),
                 "cie": (self._cie, one((CIE[0] % gpu.NITS[tables.kind], CIE[1])), laid(COLOUR)), "vector": (self._vector, one(VECTOR), laid(HUE))}
        kinds["parade"] = kinds["wave"]
        if "wave" in tools and not tools["wave"].plain:
            kinds["wave"] = self._wave, one(SPREAD), laid(self._shining(SHINING) if tools["wave"].glow else PLAIN)
        self._tools = {name: tool for name, tool in tools.items() if name in kinds}
        self._draws = {name: kinds[name] for name in self._tools}
        self.least = -(-len(self.pictures) // AT_ONCE)
        self.every, self.spent, self._turn = self.least, 0.0, 0  # each is made for one in so many of the video's; seconds that took
        self.beside = False  # whether they come with a picture over the whole video
        self._puts = []  # what leave() is to put in which file
        for name, tool in self._tools.items():
            window = self._windows[name][1]
            if not fine:
                self.ground(name, bgra(tool.base.points, tool.base.inks))
            if name == "cie" and not fine:  # its lines, over what goes by
                window.over, window.colours = self._upload(glass.texture(*window.size, R8), *window.size, tool.over_all()), self._row(tool.base.inks)
            area, *window.made = getattr(self, "_ready_" + name)(tool)
            window.area = tuple(map(round, area))
        self._picture = None
        if "window" in self._windows:
            window = self._windows["window"][1]
            window.area = scopes.picture_in(*window.size)
            self._picture, self._colours = laid(PICTURE % (NUMBERED if inks else REAL)), {"more": self._row(inks)} if inks else {}
        if fine:
            red, green, blue = scopes.GROUND[:3]  # what it fades into at its edges, once it is made larger
            for name, (_, window) in self._windows.items():
                self.ground(name, bytes((blue, green, red, 0)) * (window.size[0] * window.size[1]))
        for picture in self.pictures:
            picture.lay_out(glass)
        if gl.glGetError():
            raise Missing("the graphics chip does not take this")

    @staticmethod
    def _shining(text):
        """Those programs' text with scopes.Wave's own numbers."""
        wave = scopes.Wave
        low, high = map(analysis.to_pq, wave.HOT)
        up, reach = UP % (low, high - low), low - (wave.AROUND + 1) / wave.CELLS
        return text % ((up, reach) if text is SHINING else (wave.CELLS, up))

    # ---- pictures of a few numbers
    def _upload(self, texture, wide, high, points, kind=RED):
        gl = self._gl
        gl.glBindTexture(gpu.TEXTURE, texture)
        gl.glTexSubImage2D(gpu.TEXTURE, 0, 0, 0, wide, high, kind, gpu.BYTE, bytes(points))
        return texture

    def _row(self, inks, texture=None):
        """Colours beside one another."""
        points = b"".join(bytes(ink[:3]) + bytes((ink[3] if len(ink) > 3 else 255,)) for ink in inks)
        return self._upload(texture or self._glass.texture(256, 1), len(inks), 1, points, gpu.RGBA)

    def ground(self, name, points):
        """What is under what goes by in that window, and all around it (bgra())."""
        picture, window = self._windows[name]
        window.points = points
        self._upload(window.under, *window.size, points, gpu.RGBA)
        picture.new = True
        for file in picture.files:
            file.old.add(name)

    def _lay(self, program, window, **told):
        """That part of the window made on the sheet."""
        (left, top, wide, high), sheet = window.area, self._sheet
        program.use(size=(float(sheet.wide), float(sheet.high)), box=tuple(map(float, (*window.laid, wide, high))), offset=(float(left), float(top)),
                    under=window.under, **told)
        self._gl.glDrawArrays(5, 0, 4)

    # ---- the tools: where each has something that goes by, and what it needs; how it is counted, and then laid on that sheet
    def _lines(self, tool):
        """Which numbers each line of a scale has, the first and how many."""
        belongs, places = tool.rows
        rows = bytearray(4 * tool.down)
        for k, (at, tall) in enumerate(places):
            mine = [code for code in range(256) if belongs[code] == k]
            for y in range(at, at + tall):
                rows[4 * y : 4 * y + 2] = bytes((mine[0], len(mine)))
        return self._upload(self._glass.texture(tool.down, 1), tool.down, 1, rows, gpu.RGBA)

    def _ready_wave(self, tool):
        ready = (tool.left, tool.top, tool.over, tool.down), _Frame(self._glass, tool.over, 256, R8), self._lines(tool)
        if tool.plain:
            return ready
        glass, glow, many = self._glass, (), 2 * tool.AROUND + 1
        if tool.glow:
            hot = self._shining(SHINES).replace("wide_", "%d.0" % tool.across)
            around = SPREAD_OUT % (many * many, many, many, tool.AROUND, tool.FADE)
            glow = [(_Frame(glass, tool.across, tool.CELLS), _Program(glass, text)) for text in (hot, around)]
        return *ready, glow

    def _ready_parade(self, tool):
        return (tool.left, tool.top, 3 * tool.over + 24, tool.down), _Frame(self._glass, 3 * tool.over, 256, R8), self._lines(tool)

    def _ready_histogram(self, tool):
        glass = self._glass
        steps = [gpu._Step(glass, SUMS, 256, 1), gpu._Step(glass, BARS, tool.bins, 1), gpu._Step(glass, HIGHEST, 1, 1)]
        self._gl.glUseProgram(steps[1].program)
        self._gl.glUniform1f(self._gl.glGetUniformLocation(steps[1].program, b"bars"), float(tool.bins))
        self._times = self._gl.glGetUniformLocation(steps[1].program, b"times")
        return (tool.left, tool.bottom - tool.down, tool.over, tool.down), _Frame(glass, 256, ROWS, R8), steps, self._row([tool.base.inks[ink] for ink in tool.inks])

    def _ready_cie(self, tool):
        return tool.box, _Frame(self._glass, tool.wide, tool.high, R8)

    def _ready_vector(self, tool):
        r = tool.r + 2
        return (tool.cx - r, tool.cy - r, 2 * r + 2, 2 * r + 2), _Frame(self._glass, tool.wide, tool.high, R8)

    def _count(self, program, frame, apart=1, times=1, **told):
        """Send the points where they belong; gives back how many there are."""
        gl, (x, y, wide, high) = self._gl, self._inside
        wide, high = wide // apart, high // apart
        frame.on(True)
        gl.glEnable(BLEND)
        program.use(some=self._some.made, inside=(x, y, wide, high), apart=apart, size=(float(frame.wide), float(frame.high)), **told)
        gl.glDrawArraysInstanced(POINT, 0, wide * high, times)
        gl.glDisable(BLEND)
        return wide, high

    def _spread(self, tool, window, dots, laid, counts, lines):
        inks, apart = (tool.INKS, self._apart) if isinstance(tool, scopes.Parade) else (tool.inks[:1], 1)
        columns = min(self._inside[2] // apart, tool.over)
        wide, high = self._count(dots, counts, apart, len(inks), columns=float(columns), kinds=len(inks))
        yield
        colours = tuple(inks[min(k, len(inks) - 1)][row] / 255 for row in range(3) for k in range(3))
        self._lay(laid, window, more=lines, columns=float(columns), times=360 * columns / (wide * high), gain=tool.GAIN, over=float(tool.over),
                   inks=colours, **{"from": counts.made})

    def _wave(self, tool, window, dots, laid, counts, lines, glow):
        columns = float(min(self._inside[2], tool.over))
        wide, high = self._count(dots, counts, columns=columns, kinds=1)
        strong = {"columns": columns, "times": 360 * columns / (wide * high), "gain": tool.GAIN}
        made, told = counts.made, {}
        for k, (frame, program) in enumerate(glow):
            frame.on()
            program.use(**{"from": made}, **({} if k else strong))
            self._gl.glDrawArrays(4, 0, 3)
            made = told["shine"] = frame.made
        if glow:
            told["much"] = tool.glow
        yield
        self._lay(laid, window, more=lines, over=float(tool.over), part=tuple(map(float, tool.part)), **strong, **told,
                  inks=tuple(ink[row] / 255 for row in range(3) for ink in tool.inks), **{"from": counts.made})

    def _histogram(self, tool, window, dots, laid, counts, steps, inks):
        wide, high = self._count(dots, counts)  # all of them: a bar may have very few
        self._gl.glUseProgram(steps[1].program)
        self._gl.glUniform1f(self._times, tool.ALL / (wide * high))
        made = counts.made
        for step in steps:
            step(made)
            made = step.made
        yield
        self._lay(laid, window, more=steps[2].made, inks=inks, bars=float(tool.bins), **{"from": steps[1].made})

    def _cie(self, tool, window, dots, laid, counts):
        place, t = tuple(map(float, tool.place)), self._tables
        least = next(code for code, nits in enumerate(t.told) if nits > analysis.DARK)
        wide, high = self._count(dots, counts, self._apart, place=place, least=float(least), sums=_both(tool.of_xyz, analysis.XYZ if t.wide else analysis.XYZ_709))
        yield
        from_xyz = 1.7167, -0.3557, -0.2534, -0.6667, 1.6165, 0.0158, 0.0176, -0.0428, 0.9421
        self._lay(laid, window, place=place, to709=_both(analysis.TO_709, _both(from_xyz, tool.to_xyz)), times=scopes.POINTS / (wide * high), **{"from": counts.made})
        if window.over:
            self._lay(self._inks, window, more=window.colours, **{"from": window.over})

    def _vector(self, tool, window, dots, laid, counts):
        place = float(tool.cx), float(tool.cy), float(tool.r)
        wide, high = self._count(dots, counts, self._apart, place=place, blue=tuple(tool.blue), red=tuple(tool.red))
        yield
        self._lay(laid, window, place=place, times=0.75 * scopes.POINTS / (wide * high), **{"from": counts.made})

    # ---- all of them
    def _own(self, window, hidden, place):
        yield
        ((first, after), (before, beyond)), (wide, high) = hidden, window.area[2:]
        left, top, across, down = place
        lit = tuple(map(float, (before, first, self._eye.wide - beyond, self._eye.high - after)))
        self._lay(self._picture, window, lit=lit, place=(left * wide, top * high, across * wide, down * high), **self._colours,
                  **{"from": self._eye._point.made})

    def draw(self, bars, hidden, place, whole=False):
        """Have those whose turn it is, all of them if `whole`, made of the picture `eye` is at: its tools without its black `bars`,
        itself with those `hidden` black, and at its `place` on the display, in parts of it."""
        began, self._turn = time.perf_counter(), self._turn + 1
        for k, picture in enumerate(self.pictures):
            picture.made = bool(picture.sheet) and (whole or (self._turn + k) % self.every == 0)
        made = [picture for picture in self.pictures if picture.made]
        if made:
            gl, each = self._gl, self._each
            ((above, below), (left, right)) = bars
            x, y = ((before + each) // each if before else 0 for before in (left, above))
            self._inside = x, y, (self._eye.wide - right) // each - x, (self._eye.high - below) // each - y
            self._apart = 2 if self._inside[2] * self._inside[3] > FEW else 1
            self._eye._lit(self._some)
            self._some(self._eye._from)
            drawn = []
            for picture in made:
                for name, window in picture.windows.items():
                    if name == "window":
                        one = self._own(window, hidden, place)
                    else:
                        draw, *programs = self._draws[name]
                        one = draw(self._tools[name], window, *programs, *window.made)
                    drawn.append((picture.sheet, one))
                    next(one)
            self._sheet = None
            for sheet, one in drawn:
                if sheet is not self._sheet:
                    self._sheet = sheet
                    sheet.on(True)
                next(one, None)
        self.spent += time.perf_counter() - began

    def write(self, number, shown, folder):
        """The last ones, each in a file of its own, as Kodi gives them to the graphics chip: one that it needs no more is used
        again. `shown`: the number of the last it has. Gives back {k: the name of picture k's}, of those that are not as they were:
        they are, once leave() has put what is read here in them, which any thread may do, before this is asked again."""
        began, gl, made, self._puts = time.perf_counter(), self._gl, {}, []
        for k, picture in enumerate(self.pictures):
            if not picture.made and (picture.sheet or not picture.new):
                continue
            sheet = picture.sheet
            if sheet:
                gl.glBindFramebuffer(gpu.FRAME, sheet.number)
                gl.glReadPixels(0, 0, sheet.wide, sheet.high, gpu.RGBA, gpu.BYTE, picture.points)
                at, line = ctypes.addressof(picture.points), 4 * sheet.wide
            picture.new, made[k] = False, "sheet%d_%d.dds" % (k, number)
            path = os.path.join(folder, made[k])
            file = next((file for file in picture.files if file.number <= shown - KEPT), None)
            if file:
                os.rename(file.path, path)
                file.path = path
            else:
                file = _File(path, picture.wide, picture.high, picture.windows)
                picture.files.append(file)
            for name, window in picture.windows.items():
                if name in file.old:
                    self._puts.append((file, window.at, window.points, 4 * window.size[0], *window.size))
                if window.area:
                    (left, top, wide, high), (x, y) = window.area, window.laid
                    self._puts.append((file, (window.at[0] + left, window.at[1] + top), at + y * line + 4 * x, line, wide, high))
            file.number, file.old = number, set()
        if gl.glGetError():
            raise Missing("the graphics chip stopped")
        self.spent += time.perf_counter() - began
        return made

    def leave(self):
        for file, *what in self._puts:
            file.put(self._copy, *what)
