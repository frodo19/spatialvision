"""One picture made of many by the box's graphics chip: those of stage.py at their places, each in its colour and as
opaque as it is, for Kodi to show as one, however many there are.

Each is drawn as Kodi would draw it, over those before it, but between the display's pixels too: what moves slowly does so
evenly. What comes out is seen over the film just as if Kodi had drawn them one by one.
"""

import array
import ctypes
from ctypes import byref, c_float, c_int, c_uint, c_void_p

import gpu
import keptfiles
from filters import Missing
from globe import WIDE, Globes
from swell import GLOBE

ATLAS = 2048  # points each way: all the pictures there are, on one
APART = 2  # points between two of them there
MOST = 1024  # pictures drawn at once
EACH = 14  # numbers told of each
LAID = "shadow.png"  # the picture that lies on the floor: nothing of it is seen beyond
LINEAR, FLOAT, BUFFER, STREAM, STRIP, BLEND = 0x2601, 0x1406, 0x8892, 0x88E0, 5, 0x0BE2
ONE, REST = 1, 0x0303  # what is mixed: all of the new one, and what it lets through

# Each picture: four corners, half a point further out than it is, so that its sides are smooth wherever they are. `laid`:
# whether it lies on the floor, and how much further to the right its foot is than its top.
CORNERS = """#version 300 es
precision highp float;
layout(location = 0) in vec4 box; layout(location = 1) in vec4 where; layout(location = 2) in vec4 light;
layout(location = 3) in vec2 laid; uniform vec2 size;
out vec2 at; flat out vec4 lit, around; flat out vec2 wide; out vec2 from; flat out float lies;
void main() {
  vec2 corner = vec2(gl_VertexID & 1, gl_VertexID >> 1), out_ = corner * 2.0 - 1.0;
  at = corner * box.zw + out_ * 0.5; wide = box.zw; lit = light; lies = laid.x;
  from = where.xy + at / box.zw * where.zw; around = vec4(where.xy + 0.5, where.xy + where.zw - 0.5);
  gl_Position = vec4((box.xy + at + vec2(laid.y * at.y / box.w, 0.0)) / size * 2.0 - 1.0, 0.0, 1.0);
}"""
POINTS = """#version 300 es
precision highp float; uniform sampler2D pictures; uniform vec3 floor_[4];
in vec2 at; flat in vec4 lit, around; flat in vec2 wide; in vec2 from; flat in float lies; out vec4 told;
void main() {
  vec2 inside = clamp(min(at, wide - at) + 0.5, 0.0, 1.0);
  vec4 seen = texture(pictures, clamp(from, around.xy, around.zw) / %.1f) * lit;
  seen.a *= inside.x * inside.y;
  if (lies > 0.5) for (int k = 0; k < 4; k++) seen.a *= clamp(dot(floor_[k], vec3(gl_FragCoord.xy, 1.0)) + 0.5, 0.0, 1.0);
  told = vec4(seen.rgb * seen.a, seen.a);
}""" % ATLAS
# As a DDS file has them: blue first, the colours as they are and not as light as they are opaque.
AS_FILE = gpu.HEAD + """
void main() { vec4 v = texelFetch(from, ivec2(gl_FragCoord.xy), 0); told = vec4(v.a > 0.0 ? v.bgr / v.a : vec3(0.0), v.a); }"""


class Sheet:
    """Pictures `wide` x `high`; `pictures`: {name: (wide, high, its points)}, those it is made of; `floor`: the sides of the
    floor in them (scene.sides_of()), beyond which nothing of LAID is seen. filters.Missing if this box has no such chip, or
    it does not take them."""

    def __init__(self, wide, high, pictures, floor=((0.0, 0.0, 1.0),) * 4):
        self.wide, self.high = wide, high
        glass = self._glass = gpu._Glass()
        gl = self._gl = glass.gl
        for name, takes in (("glVertexAttribPointer", (c_uint, c_int, c_uint, ctypes.c_ubyte, c_int, c_void_p)),
                            ("glBufferData", (c_uint, c_void_p, c_void_p, c_uint)), ("glUniform2f", (c_int, c_float, c_float)),
                            ("glUniform3f", (c_int, c_float, c_float, c_float)),
                            ("glClearColor", (c_float,) * 4), ("glDrawArraysInstanced", (c_uint, c_int, c_int, c_int))):
            function = getattr(gl, name)
            function.restype, function.argtypes = None, takes
        self._from = self._gathered(pictures)
        self._program = self._made(floor)
        self._frame, self._mixed = c_uint(), glass.texture(wide, high)
        gl.glGenFramebuffers(1, byref(self._frame))
        gl.glBindFramebuffer(gpu.FRAME, self._frame)
        gl.glFramebufferTexture2D(gpu.FRAME, gpu.COLOUR, gpu.TEXTURE, self._mixed, 0)
        if gl.glCheckFramebufferStatus(gpu.FRAME) != gpu.COMPLETE:
            raise Missing("the graphics chip does not take this size")
        self._last = gpu._Step(glass, AS_FILE, wide, high)
        self._buffer = c_uint()
        gl.glGenBuffers(1, byref(self._buffer))
        gl.glBindBuffer(BUFFER, self._buffer)
        for number in range(4):
            gl.glEnableVertexAttribArray(number)
            gl.glVertexAttribDivisor(number, 1)
        self._begin(0)
        gl.glBlendFunc(ONE, REST)
        gl.glClearColor(0.0, 0.0, 0.0, 0.0)
        if gl.glGetError():
            raise Missing("the graphics chip does not take this")

    def _gathered(self, pictures):
        """All of them on one, the highest first, line after line."""
        gl, self._where = self._gl, {}
        name = self._glass.texture(ATLAS, ATLAS)
        for way in (0x2800, 0x2801):
            gl.glTexParameteri(gpu.TEXTURE, way, LINEAR)
        for way in (0x2802, 0x2803):
            gl.glTexParameteri(gpu.TEXTURE, way, 0x812F)  # nothing of the other side
        x = y = line = 0
        for each, (wide, high, points) in sorted(pictures.items(), key=lambda one: (-one[1][1], one[0])):
            if x + wide > ATLAS:
                x, y, line = 0, y + line + APART, 0
            if wide > ATLAS or y + high > ATLAS:
                raise Missing("too many pictures")
            gl.glTexSubImage2D(gpu.TEXTURE, 0, x, y, wide, high, gpu.RGBA, gpu.BYTE, points)
            self._where[each] = float(x), float(y), float(wide), float(high)
            x, line = x + wide + APART, max(line, high)
        return name

    def _made(self, floor):
        """The program for them: gpu's own are for whole pictures."""
        gl, whole = self._gl, gpu.ALL
        gpu.ALL = CORNERS
        try:
            program = self._glass.program(POINTS)
        finally:
            gpu.ALL = whole
        gl.glUseProgram(program)
        gl.glUniform2f(gl.glGetUniformLocation(program, b"size"), self.wide, self.high)
        for number, side in enumerate(floor):
            gl.glUniform3f(gl.glGetUniformLocation(program, b"floor_[%d]" % number), *side)
        return program

    _globes, most = None, MOST
    files = None  # where its pictures' files come from (keptfiles.Files), None for a new one each time

    def globes(self, camera, lens, scale):
        """There may be globes among them, seen so (globe.Globes); `scale`: this picture's points for each pixel of the panel."""
        self._globes = Globes(self._glass, camera, lens, WIDE * scale)

    def draw(self, quads, scale=1.0):
        """Have that made of them, as stage.Stage.quads() tells them; `scale`: this picture's points for each of theirs."""
        at = next((k for k, each in enumerate(quads) if each[0] == GLOBE), None)
        globe = quads[at] if at is not None else None
        count = self._open(quads if globe is None else quads[:at] + quads[at + 1 :], scale)
        self._gl.glEnable(BLEND)
        self._some(0, count if globe is None else at)
        if globe:
            self._globe(globe)
            self._some(at, count - at)
        self._gl.glDisable(BLEND)
        self._close()

    def _globe(self, told):
        if self._globes and told[-1] > 0.004:
            self._globes.draw(*told[1:])

    def _open(self, quads, scale):
        """Begin one of those: how many of them there are."""
        gl, where, told = self._gl, self._where, array.array("f")
        for name, x, y, wide, high, red, green, blue, light, *lean in quads[: self.most]:
            told.extend((x * scale, y * scale, wide * scale, high * scale, *where[name], red, green, blue, light, name == LAID,
                         lean[0] * scale if lean else 0.0))
        gl.glBindFramebuffer(gpu.FRAME, self._frame)
        gl.glViewport(0, 0, self.wide, self.high)
        gl.glClear(0x4000)
        if told:
            data, size = told.buffer_info()
            gl.glBufferData(BUFFER, 4 * size, data, STREAM)
        return len(told) // EACH

    def _some(self, first, count):
        """Draw so many of them, from that one on."""
        if count <= 0:
            return
        gl = self._gl
        if first != self._first:
            self._begin(first)
        gl.glUseProgram(self._program)
        gl.glBindTexture(gpu.TEXTURE, self._from)
        gl.glDrawArraysInstanced(STRIP, 0, 4, count)

    def _begin(self, first):
        """The next ones drawn are those from that one on."""
        self._first = first
        for number in range(4):
            self._gl.glVertexAttribPointer(number, 4 if number < 3 else 2, FLOAT, 0, 4 * EACH, c_void_p(4 * EACH * first + 16 * number))

    def _close(self):
        """It is all there: made as a file has it."""
        self._last(self._mixed)
        self._gl.glFlush()

    def write(self, path, wide=0, high=0):
        """The last one, in a file of its own: all of it, or so much from its first point on."""
        wide, high = wide or self.wide, high or self.high
        file, gl = self.files.at(path, wide, high) if self.files else keptfiles.File(path, wide, high), self._gl
        gl.glBindFramebuffer(gpu.FRAME, self._last._frame)
        gl.glReadPixels(0, 0, wide, high, gpu.RGBA, gpu.BYTE, file.points)
        if gl.glGetError():
            raise Missing("the graphics chip stopped")