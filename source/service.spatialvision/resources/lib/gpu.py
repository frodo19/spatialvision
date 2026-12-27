"""Whole pictures measured by the box's graphics chip, the one that draws Kodi's own windows.

It works out two million points in a few thousandths of a second, each by itself: what a picture of 1920 x 1080 needs, or
the lightest point of every picture of the video, for hardly any work of the processor. Only what is asked for is read back:
the picture as it is to be shown, a byte a point, and what there is in each block of BLOCK x BLOCK points.

It is asked through the box's own libraries (EGL, OpenGL ES 3), by a process that has no window. Not every box has them, nor
has a PC: then Eye() raises filters.Missing, and filters.Eye does it, of a smaller picture.
"""

import ctypes
from ctypes import byref, c_char_p, c_float, c_int, c_uint, c_void_p

import analysis
from filters import Missing

BLOCK = 16
BEFORE = 54 + 4 * 256  # bytes kept free before a picture that is read back, for its colours (scopes.picture_png())
EGL_NAMES, GLES_NAMES = ("libEGL.so.1", "libEGL.so"), ("libGLESv2.so.2", "libGLESv2.so")

# EGL's and OpenGL's own numbers.
RENDERABLE, ES3, SURFACE, PBUFFER, NONE = 0x3040, 0x40, 0x3033, 1, 0x3038
RED, GREEN, BLUE, WIDTH, HEIGHT, VERSION = 0x3024, 0x3023, 0x3022, 0x3057, 0x3056, 0x3098
TEXTURE, RGB, RGBA, BYTE, RGB8, RGBA8, NEAREST, LINEAR = 0x0DE1, 0x1907, 0x1908, 0x1401, 0x8051, 0x8058, 0x2600, 0x2601
ONE, R8 = 0x1903, 0x8229
FINER = 0x8059  # RGB10_A2: what is made of the video's own numbers is not rounded to 8 bits once more
FRAME, COLOUR, COMPLETE, TRIANGLES = 0x8D40, 0x8CE0, 0x8CD5, 4
VERTEX, FRAGMENT, COMPILED, LINKED = 0x8B31, 0x8B30, 0x8B81, 0x8B82

PRIORITY, HIGH = 0x3100, 0x3101  # EGL_IMG_context_priority
FIRST = False  # whether this process's pictures go before Kodi's, whose menus leave the chip no rest (showcase.py)
ALL = "#version 300 es\nvoid main() { gl_Position = vec4(vec2(gl_VertexID << 1 & 2, gl_VertexID & 2) * 2.0 - 1.0, 0, 1); }"
HEAD = "#version 300 es\nprecision highp float; precision highp int; uniform highp sampler2D from; out vec4 told;\n"
# What Dolby Vision's second layer adds to a point of the first, on the PQ curve, by how light it is there (secondlayer.py).
ADDED = """uniform vec4 second[64]; uniform bool layered;
float added(vec3 c) {
  if (!layered) return 0.0;
  float level = clamp(dot(c, vec3(0.2627, 0.6780, 0.0593)), 0.0, 1.0) * 255.0; int k = min(int(level), 254);
  return mix(second[k >> 2][k & 3], second[(k + 1) >> 2][(k + 1) & 3], level - float(k));
}"""
# A picture in the video's own numbers (straight.py pair()), as the chip's other copies are told: blue, green, red.
OWN = HEAD + """
uniform highp sampler2D blue, red; uniform vec2 set;
const mat3 made = mat3(%s);
void main() {
  vec2 at = gl_FragCoord.xy / vec2(textureSize(from, 0)) + set / vec2(textureSize(blue, 0));
  vec3 v = vec3(texelFetch(from, ivec2(gl_FragCoord.xy), 0).r, texture(blue, at).r, texture(red, at).r);
  told = vec4(clamp(made * (v - vec3(16.0, 128.0, 128.0) / 255.0), 0.0, 1.0).bgr, 1.0);
}"""
# What is known of a point: its colour set right, with that; its light; how far it goes (analysis.Picture.beyond()).
KNOWN = HEAD + """
uniform mat3 right; uniform vec3 luma, raised;
%s
const mat3 to709 = mat3(%s), toP3 = mat3(%s);
float fromPq(float v) { float p = pow(max(v, 0.0), 1.0 / 78.84375); return 10000.0 * pow(max(p - 0.8359375, 0.0) / (18.8515625 - 18.6875 * p), 1.0 / 0.1593017578125); }
float toPq(float n) { float p = pow(max(n, 0.0) / 10000.0, 0.1593017578125); return pow((0.8359375 + 18.8515625 * p) / (1.0 + 18.6875 * p), 78.84375); }
float nits(float v) { return %s; }
float shown(float n) { return %s; }
float seen(float n) { return pow(min(1.0, 1.16 * n / (n + 42.0) + max(0.0, n - 250.0) / 1500.0), 1.0 / 2.2); }
float least(vec3 v) { return min(v.r, min(v.g, v.b)); }
float strongest(vec3 c, float all) { float v = max(c.r, max(c.g, c.b)); %s }
vec3 given(ivec2 at) { vec3 c = right * texelFetch(from, at, 0).bgr; return clamp(c + added(c), 0.0, 1.0); }
vec3 lit(vec3 c) { return vec3(nits(c.r), nits(c.g), nits(c.b)); }
vec3 exact(vec3 c) { return max(c - raised, 0.0); }  // without what the copy has too much of blue and red: it tells how far a colour goes
float far(vec3 light, float strong) {
  if (!%s || strong < %.1f) return 0.0;
  float under = -%.6f * max(light.r, max(light.g, light.b)); return least(toP3 * light) < under ? 2.0 : least(to709 * light) < under ? 1.0 : 0.0;
}
"""
# Of each point: its brightness on the PQ curve, the number of its colour (scopes.palette()), its strongest channel.
POINT = """void main() {
  vec3 c = given(ivec2(gl_FragCoord.xy)), light = lit(%s);
  float n = shown(dot(luma, light)), code = n < %.4f ? floor(255.0 * toPq(n) + 0.5) : 255.0, strong = floor(255.0 * strongest(c, dot(luma, light)) + 0.5), number;
  %s
  told = vec4(code, number, strong, 255.0) / 255.0;
}"""
# Of one point in so many each way, all that is measured: above, its red, green and blue, and how far it goes; below, its
# brightness on the PQ curve and its strongest channel.
LESS = """uniform int each;
void main() {
  ivec2 at = ivec2(gl_FragCoord.xy); bool below = at.y >= %d; at.y -= below ? %d : 0;
  vec3 c = given(at * each), light = lit(c); float all = dot(luma, light), strong = floor(255.0 * strongest(c, all) + 0.5);
  told = (below ? vec4(floor(255.0 * toPq(shown(all)) + 0.5), strong, 0.0, 0.0) : vec4(floor(255.0 * c + 0.5), far(lit(exact(c)), strong))) / 255.0;
}"""
NITS = {"pq": "fromPq(v)", "hlg": "1000.0 * (v <= 0.5 ? v * v / 3.0 : (exp((v - 0.55991073) / 0.17883277) + 0.28466892) / 12.0)",
        "sdr": "100.0 * pow(v, 2.4)"}
# As analysis.Tables.strongest(): of the channel's number, and of how light the point is before that raises it.
OWN_LIGHT = "return v;"
RAISED = "float e = pow(nits(v) / 1000.0 * pow(max(all, 0.0) / 1000.0, %.4f - 1.0), 1.0 / %.4f); return e <= 1.0 / 12.0 ? sqrt(3.0 * e) : 0.17883277 * log(12.0 * e - 0.28466892) + 0.55991073;"
HEAT = "number = min(code, %.1f);"
ANY = 1e9  # nits: the curve's number is wanted for all of them
WIDE = """number = min(%(greys).1f - 1.0, floor(%(greys).1f * seen(n) * clamp((code / 255.0 - %(nothing).6f) / %(first).6f, 0.0, 1.0)));
  number += %(greys).1f * far(light, strong);"""
# « Couleurs étendues » with the colours themselves: what is beyond Rec.709 as a display that has no more shows it, its lightest parts
# held back, as the page's « Image »; all else grey, as light as that. Blue comes first, as in a DDS file (keptfiles.py); last, where only
# this process gets it, the point's strongest channel.
REAL = """void main() {
  vec3 c = given(ivec2(gl_FragCoord.xy)), light = lit(exact(c)), ink; float all = dot(luma, light), n = shown(all), strong = floor(255.0 * strongest(c, all) + 0.5);
  if (far(light, strong) > 0.0) {
    vec3 v = to709 * light * (n / max(all, 0.0001)); float most = max(max(v.r, 0.0001), max(v.g, v.b));
    ink = pow(clamp(v * 1.16 / (most + 42.0) + max(0.0, most - 250.0) / 1500.0, 0.0, 1.0), vec3(1.0 / 2.2));
  } else ink = vec3(seen(n));
  told = vec4(ink * clamp((toPq(n) - %.6f) / %.6f, 0.0, 1.0), %s).bgra;
}"""
# Four numbers beside one another in one point: they are read back so.
FOUR = HEAD + """
void main() {
  ivec2 at = ivec2(gl_FragCoord.xy) * ivec2(4, 1);
  told = vec4(texelFetch(from, at, 0).g, texelFetch(from, at + ivec2(1, 0), 0).g, texelFetch(from, at + ivec2(2, 0), 0).g, texelFetch(from, at + ivec2(3, 0), 0).g);
}"""
# Of each block, by one point in so many each way: its strongest channel (`which` it is), the first point that has it (column, line).
MOST = HEAD + """
void main() {
  ivec2 size = textureSize(from, 0), at = ivec2(gl_FragCoord.xy) * %(block)d, end = min(at + %(block)d, size), best = at;
  float high = -1.0;
  for (int y = at.y; y < end.y; y += %(each)d) for (int x = at.x; x < end.x; x += %(each)d) {
    float strong = texelFetch(from, ivec2(x, y), 0).%(which)s;
    if (strong > high) { high = strong; best = ivec2(x, y); }
  }
  told = vec4(high, vec2(best - at) / 255.0, 1.0);
}"""


def _library(names):
    for name in names:
        try:
            return ctypes.CDLL(name)
        except OSError:
            continue
    raise Missing("no graphics library")


def _columns(rows):
    """9 numbers, row after row, as GLSL wants them: column after column."""
    return [float(rows[3 * row + column]) for column in range(3) for row in range(3)]


class _Glass:
    """The graphics chip, asked by this process, from the thread that made it."""

    def __init__(self):
        egl, gl, p, i = _library(EGL_NAMES), _library(GLES_NAMES), c_void_p, c_int
        try:
            for library, name, gives, takes in (
                    (egl, "eglGetDisplay", p, (p,)), (egl, "eglInitialize", i, (p, p, p)), (egl, "eglChooseConfig", i, (p, p, p, i, p)),
                    (egl, "eglCreatePbufferSurface", p, (p, p, p)), (egl, "eglCreateContext", p, (p, p, p, p)), (egl, "eglMakeCurrent", i, (p, p, p, p)),
                    (egl, "eglDestroyContext", i, (p, p)), (egl, "eglDestroySurface", i, (p, p)),
                    (gl, "glShaderSource", None, (c_uint, i, p, p)), (gl, "glGetUniformLocation", i, (c_uint, c_char_p)),
                    (gl, "glUniformMatrix3fv", None, (i, i, c_uint, p)), (gl, "glUniform3fv", None, (i, i, p)), (gl, "glUniform4fv", None, (i, i, p)),
                    (gl, "glTexSubImage2D", None, (c_uint, i, i, i, i, i, c_uint, c_uint, p)), (gl, "glReadPixels", None, (i, i, i, i, c_uint, c_uint, p)),
                    (gl, "glTexStorage2D", None, (c_uint, i, c_uint, i, i)), (gl, "glFenceSync", p, (c_uint, c_uint)),
                    (gl, "glClientWaitSync", c_uint, (p, c_uint, ctypes.c_uint64)), (gl, "glDeleteSync", None, (p,))):
                function = getattr(library, name)
                function.restype, function.argtypes = gives, takes
        except AttributeError:
            raise Missing("another kind of graphics library")
        display = egl.eglGetDisplay(None)
        if not display or not egl.eglInitialize(display, None, None):
            raise Missing("no graphics chip")
        wanted, one, found = (i * 11)(RENDERABLE, ES3, SURFACE, PBUFFER, RED, 8, GREEN, 8, BLUE, 8, NONE), p(), i()
        if not egl.eglChooseConfig(display, wanted, byref(one), 1, byref(found)) or not found.value:
            raise Missing("no OpenGL ES 3")
        surface = egl.eglCreatePbufferSurface(display, one, (i * 5)(WIDTH, 16, HEIGHT, 16, NONE))
        context = FIRST and egl.eglCreateContext(display, one, None, (i * 5)(VERSION, 3, PRIORITY, HIGH, NONE))
        context = context or egl.eglCreateContext(display, one, None, (i * 3)(VERSION, 3, NONE))
        if not surface or not context or not egl.eglMakeCurrent(display, surface, surface, context):
            raise Missing("the graphics chip is not to be had")
        self.gl = gl
        self.use = lambda: egl.eglMakeCurrent(display, surface, surface, context)  # again, after another of these
        # Not needed any more: all that was made with it goes, once another is used
        self.leave = lambda: (egl.eglDestroyContext(display, context), egl.eglDestroySurface(display, surface))
        gl.glPixelStorei(0x0CF5, 1), gl.glPixelStorei(0x0D05, 1)  # lines are as long as they are
        for more in (0x0BD0, 0x0BE2):  # neither dots to make up for few colours, nor anything mixed
            gl.glDisable(more)

    def program(self, text):
        gl = self.gl
        made, done = gl.glCreateProgram(), c_int()
        for kind, words in ((VERTEX, ALL), (FRAGMENT, text)):
            shader = gl.glCreateShader(kind)
            words = c_char_p(words.encode())
            gl.glShaderSource(shader, 1, byref(words), None)
            gl.glCompileShader(shader)
            gl.glGetShaderiv(shader, COMPILED, byref(done))
            if not done.value:
                raise Missing("the graphics chip does not take this")
            gl.glAttachShader(made, shader)
        gl.glLinkProgram(made)
        gl.glGetProgramiv(made, LINKED, byref(done))
        if not done.value:
            raise Missing("the graphics chip does not take this")
        return made

    def texture(self, wide, high, kind=RGBA8, way=NEAREST):
        """`way`: each point by itself, or LINEAR: what is between them too."""
        name, gl = c_uint(), self.gl
        gl.glGenTextures(1, byref(name))
        gl.glBindTexture(TEXTURE, name)
        gl.glTexStorage2D(TEXTURE, 1, kind, wide, high)
        for size in (0x2800, 0x2801):
            gl.glTexParameteri(TEXTURE, size, way)
        for side in (0x2802, 0x2803):
            gl.glTexParameteri(TEXTURE, side, 0x812F)  # nothing of the other side at the edges
        return name


class _Step:
    """One thing worked out: `wide` x `high` points by the program `text`, from another picture."""

    def __init__(self, glass, text, wide, high, kind=RGBA8):
        self.glass, self.wide, self.high, self.program = glass, wide, high, glass.program(text)
        self.made, self._frame = glass.texture(wide, high, kind), c_uint()
        gl = glass.gl
        gl.glGenFramebuffers(1, byref(self._frame))
        gl.glBindFramebuffer(FRAME, self._frame)
        gl.glFramebufferTexture2D(FRAME, COLOUR, TEXTURE, self.made, 0)
        if gl.glCheckFramebufferStatus(FRAME) != COMPLETE:
            raise Missing("the graphics chip does not take this size")

    def __call__(self, texture):
        gl = self.glass.gl
        gl.glBindFramebuffer(FRAME, self._frame)
        gl.glViewport(0, 0, self.wide, self.high)
        gl.glUseProgram(self.program)
        gl.glBindTexture(TEXTURE, texture)
        gl.glDrawArrays(TRIANGLES, 0, 3)

    def read(self, before=0):
        """The last one, four bytes a point, after `before` others."""
        gl, size = self.glass.gl, 4 * self.wide * self.high
        data = bytearray(before + size)
        gl.glBindFramebuffer(FRAME, self._frame)
        gl.glReadPixels(0, 0, self.wide, self.high, RGBA, BYTE, (ctypes.c_char * size).from_buffer(data, before))
        return data


def there():
    """Whether this box has what is needed to ask it: whether it takes all that is asked is only known by asking."""
    try:
        _library(EGL_NAMES), _library(GLES_NAMES)
    except Missing:
        return False
    return True


class Seen(analysis.Picture):
    """A picture of which only this is known: its lightest point (`peak()` tells it, until the next picture), and what is to
    be shown of it, if it was asked for: after `before` others in `numbers`."""

    before = BEFORE

    def __init__(self, wide, high, tables, peak, numbers):  # nothing of the other kind's
        self.wide, self.high, self.count, self.t = wide, high, wide * high, tables
        self._find, self._peak, self._numbers = peak, None, numbers

    def peak(self):
        if self._peak is None:
            self._peak = self._find()
        return self._peak

    def barred(self, black):
        """All of `numbers`, the bars in that colour."""
        return self._barred(self._numbers, black, self.before)

    def levels(self):
        return bytes(self.barred(self.t.LEVELS)[self.before :])

    def extended(self):
        return bytes(self.barred(3 * self.t.GREYS)[self.before :])


class Eye:
    """Pictures `wide` (a multiple of 240) x `high`, as filters.Eye; `show`: whether they are shown, or only looked at."""

    FEW = 240, 135  # points of a picture that its numbers are told by: some 30 000 are enough for that

    def __init__(self, tables, far, wide, high, show=True, own=None, real=False):
        """`far`: whether « Couleurs étendues » is shown, `real`: with the colours themselves; `own`: what takes the pictures (capture.Camera), if they come in the
        video's own numbers."""
        self.wide, self.high, self.tables, self.own, self.real = wide, high, tables, own, far and real
        self._glass = glass = _Glass()
        self._gl = gl = glass.gl
        if own:
            self._made = _Step(glass, OWN % ", ".join("%.6f" % value for value in _columns(analysis.from_own(tables.made_with))), wide, high, FINER)
            colours = own.colours or (wide // 2, high // 2)
            self._planes = [(glass.texture(*size, R8, way), *size, unit)
                            for size, way, unit in (((wide, high), NEAREST, 0), (colours, LINEAR, 6), (colours, LINEAR, 7))]
            gl.glUseProgram(self._made.program)
            gl.glUniform2f(gl.glGetUniformLocation(self._made.program, b"set"), *map(c_float, own.set))
            for name, (texture, _, _, unit) in zip((b"blue", b"red"), self._planes[1:]):
                gl.glUniform1i(gl.glGetUniformLocation(self._made.program, name), unit)
                gl.glActiveTexture(0x84C0 + unit)
                gl.glBindTexture(TEXTURE, texture)  # once: nothing else uses those units
            gl.glActiveTexture(0x84C0)
        self._from = self._made.made if own else glass.texture(wide, high, RGB8)
        self._light = _Step(glass, self.text(tables, False), wide, high)
        self._point = _Step(glass, self.text(tables, True, self.real, show), wide, high) if far else self._light
        self._right = _columns(tables.right or (1, 0, 0, 0, 1, 0, 0, 0, 1))
        higher = analysis.by(analysis.from_own(tables.made_with), 0.0, *(more / 255 for more in own.higher)) if own else (0.0, 0.0, 0.0)
        self._raised = analysis.by(tables.right, *higher) if tables.right else higher
        for step in {self._light, self._point}:
            self.told(step.program)
        self._greys = bytes(value % tables.GREYS for value in range(256)) if far else None
        self._four = _Step(glass, FOUR, wide // 4, high) if show and not self.real else None
        self._most = _Step(glass, MOST % {"block": BLOCK, "each": max(1, wide // 960), "which": "a" if self.real and not show else "b"}, -(-wide // BLOCK), -(-high // BLOCK))
        self._ready = False
        self._begun, self._later = None, far and show  # the picture it is at; whether its lightest point is only looked for if it is asked for
        self._less, self._added, self._told = None, None, {}  # what is added now, and what each program has of it
        self._mark = self._written = None
        if gl.glGetError():
            raise Missing("the graphics chip does not take this")

    def told(self, program):
        """Have a program know how the video's colours are told."""
        gl, luma = self._gl, analysis.LUMA if self.tables.wide else analysis.XYZ_709[3:6]
        gl.glUseProgram(program)
        gl.glUniformMatrix3fv(gl.glGetUniformLocation(program, b"right"), 1, 0, (c_float * 9)(*self._right))
        gl.glUniform3fv(gl.glGetUniformLocation(program, b"luma"), 1, (c_float * 3)(*luma))
        gl.glUniform3fv(gl.glGetUniformLocation(program, b"raised"), 1, (c_float * 3)(*self._raised))

    @staticmethod
    def known(tables):
        """The beginning of all that tells something of a point."""
        power = "n" if tables.power == 1.0 else "1000.0 * pow(n / 1000.0, %.4f)" % tables.power
        both = [", ".join("%.4f" % value for value in _columns(m)) for m in (analysis.TO_709, analysis.TO_P3)]
        strongest = OWN_LIGHT if tables.power == 1.0 else RAISED % (tables.power, tables.power)
        least = next(code for code, nits in enumerate(tables.told) if nits > analysis.DARK)
        return KNOWN % (ADDED, *both, NITS[tables.kind], power, strongest, "true" if tables.wide else "false", least, analysis.BEYOND)

    @classmethod
    def text(cls, tables, far, real=False, show=True):
        if far:
            first = analysis.to_pq(analysis.SCALE[0][0]) - analysis.NOTHING
            if real:
                return cls.known(tables) + REAL % (analysis.NOTHING, first, "1.0" if show else "strong / 255.0")
            number, dark = WIDE % {"greys": tables.GREYS, "nothing": analysis.NOTHING, "first": first}, 2 * analysis.SCALE[0][0]
        else:
            number, dark = HEAT % (tables.LEVELS - 1), ANY
        return cls.known(tables) + POINT % ("exact(c)" if far else "c", dark, number)

    def add(self, light):
        """What Dolby Vision's second layer adds to the next pictures, 256 parts of the PQ curve, None for nothing."""
        self._added = light

    def _lit(self, step):
        """Have a step know that."""
        if self._told.get(step) is self._added:
            return
        gl, light = self._gl, self._added
        gl.glUseProgram(step.program)
        gl.glUniform1i(gl.glGetUniformLocation(step.program, b"layered"), 1 if light else 0)
        if light:
            gl.glUniform4fv(gl.glGetUniformLocation(step.program, b"second"), 64, (c_float * 256)(*light))
        self._told[step] = light

    def begin(self, data, measured=False):
        """Have it start: picture() then only waits for the end, if there is anything else to do meanwhile. `measured`: whether
        rest() and the lightest point will be asked for: they are made with the others, or each would be waited for."""
        gl, self._begun = self._gl, data
        if self.own:
            at = ctypes.cast(data, c_void_p).value
            for texture, wide, high, unit in self._planes:
                gl.glActiveTexture(0x84C0 + unit)
                gl.glBindTexture(TEXTURE, texture)
                gl.glTexSubImage2D(TEXTURE, 0, 0, 0, wide, high, ONE, BYTE, at)
                at += wide * high
            gl.glActiveTexture(0x84C0)
            self._made(self._planes[0][0])
        else:
            gl.glBindTexture(TEXTURE, self._from)
            gl.glTexSubImage2D(TEXTURE, 0, 0, 0, self.wide, self.high, RGB, BYTE, data)
        self._lit(self._point)
        self._point(self._from)
        if self._four:
            self._four(self._point.made)
        self._ready = measured
        if not self._later:  # else that is another picture to make
            self._most(self._point.made)
        elif measured:
            self._find()
        if measured:
            self._lessen()
        gl.glFlush()

    def asked(self):
        """All that is asked of it for this picture is: done() then tells when it has done that."""
        gl = self._gl
        gl.glDeleteSync(self._mark)
        self._mark = gl.glFenceSync(0x9117, 0)  # SYNC_GPU_COMMANDS_COMPLETE
        gl.glFlush()

    def done(self):
        return self._gl.glClientWaitSync(self._mark, 0, 0) != 0x911B  # TIMEOUT_EXPIRED

    def picture(self, data):
        if self._begun is not data:
            self.begin(data)
        gl, self._begun = self._gl, None
        told = None if self._later else self._most.read()
        numbers = self._four.read(BEFORE) if self._four else None
        if gl.glGetError():
            raise Missing("the graphics chip stopped")
        seen = Seen(self.wide, self.high, self.tables, self._peak, numbers)
        if told:
            seen._peak = self._lightest(told)
        return seen

    def write(self, file, hidden):
        """The last one itself (`real`), in that file (keptfiles.File), its bars, so many lines and columns of it, black."""
        gl, points = self._gl, memoryview(file.points).cast("B")
        gl.glBindFramebuffer(FRAME, self._point._frame)
        gl.glReadPixels(0, 0, self.wide, self.high, RGBA, BYTE, file.points)
        if gl.glGetError():
            raise Missing("the graphics chip stopped")
        ((above, below), (left, right)), line, black = hidden, 4 * self.wide, b"\0\0\0\xff"
        points[: above * line], points[len(points) - below * line :] = black * (above * self.wide), black * (below * self.wide)
        for at in range(0, len(points) if left or right else 0, line):
            points[at : at + 4 * left], points[at + line - 4 * right : at + line] = black * left, black * right
        self._written = points

    def _find(self):
        self._lit(self._light)
        self._light(self._from)
        self._most(self._light.made)

    def _peak(self):
        if not self._ready:
            self._find()
        return self._lightest(self._most.read())

    def _lightest(self, told):
        """As Picture.peak(), of what the blocks have."""
        high, across = told[0::4], self._most.wide
        top = max(high)
        row = high.index(top) // across  # no line further down than this row of blocks has an earlier point
        line, column = min((row * BLOCK + told[4 * k + 2], (k - row * across) * BLOCK + told[4 * k + 1])
                           for k in range(row * across, (row + 1) * across) if high[k] == top)
        self._about = sum(high) / len(high) / 255
        return top, line * self.wide + column

    def glance(self, picture):
        """About how light the last one is, from 0 to 1."""
        if self._later and self.real:
            some = bytes(self._written[1 :: 4 * 499])
            return sum(some) / len(some) / 255
        if self._later:
            some = picture._numbers[BEFORE::499].translate(self._greys)
            return sum(some) / len(some) / self.tables.GREYS
        return self._about

    def rest(self, data, picture):
        """What Bench needs of it: all that was measured, as Crew.rest(), of FEW points of it."""
        if not self._ready:
            self._lessen()
        four = bytes(self._less.read())
        above, below = four[: len(four) // 2], four[len(four) // 2 :]
        return [above[0::4], above[1::4], above[2::4], below[0::4], below[1::4], above[3::4]]

    def _lessen(self):
        if self._less is None:
            gl, (wide, high), each = self._gl, self.FEW, self.wide // self.FEW[0]
            self._less = _Step(self._glass, self.known(self.tables) + LESS % (high, high), wide, 2 * high)
            self.told(self._less.program)
            gl.glUniform1i(gl.glGetUniformLocation(self._less.program, b"each"), each)
        self._lit(self._less)
        self._less(self._from)
