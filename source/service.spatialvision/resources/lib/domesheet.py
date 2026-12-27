"""The binaural view's picture, made by the box's graphics chip as sheet.py makes the room's: the pictures of domestage.py, and
between them the light of the channels and of the bass, worked out for each point (web/dome.glsl).
"""

import os
from ctypes import byref, c_float, c_int, c_uint, c_void_p

import dome
import gpu
import scene
import sheet
from swell import GLOBE

SCISSOR = 0x0C11
TABLE, DISC, STAND, POINT = range(4)  # the parts of dome.glsl
AURORA, HORIZON = dome.LOOKS.index("aurora"), dome.LOOKS.index("horizon")
LIGHT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "dome.glsl")
# As sheet.POINTS, but what lies on the disc ends at its circle.
POINTS = """#version 300 es
precision highp float; uniform sampler2D pictures; uniform mat3 disc;
in vec2 at; flat in vec4 lit, around; flat in vec2 wide; in vec2 from; flat in float lies; out vec4 told;
void main() {
  vec2 inside = clamp(min(at, wide - at) + 0.5, 0.0, 1.0); vec3 there = disc * vec3(gl_FragCoord.xy, 1.0);
  float r = length(there.xy) / there.z, off = max(fwidth(r), 1.0e-6);
  vec4 seen = texture(pictures, clamp(from, around.xy, around.zw) / %.1f) * lit;
  seen.a *= inside.x * inside.y;
  if (lies > 0.5) seen.a *= clamp((1.0 - r) / off + 0.5, 0.0, 1.0);
  told = vec4(seen.rgb * seen.a, seen.a);
}""" % sheet.ATLAS


class DomeSheet(sheet.Sheet):
    """`stage`: the domestage.Dome that says what is drawn; `points`: this picture's for each of the skin's pixels."""

    def __init__(self, stage, points, pictures):
        self._stage, self._points = stage, points
        _, _, wide, high = stage.box
        super().__init__(round(wide * points), round(high * points), pictures)
        glass, gl, camera = self._glass, self._gl, stage.camera
        self._names = {}
        gl.glUniform1fv.restype, gl.glUniform1fv.argtypes = None, (c_int, c_int, c_void_p)
        gl.glUniform1f.restype, gl.glUniform1f.argtypes = None, (c_int, c_float)
        with open(LIGHT, encoding="utf-8") as file:
            self._light = glass.program(file.read().strip())
        gl.glUseProgram(self._light)
        left, top, k = stage.box[0], stage.box[1], stage.scale
        lens = (dome.CENTRE_X * k - left) * points, (camera.centre_y * k - top) * points, camera.focal * k * points
        if stage.sizes:
            self.globes((camera.eye, camera.right, camera.up, camera.fore), lens, k * points)
            gl.glUseProgram(self._light)
        for name, value in (("eye", camera.eye), ("right", camera.right), ("up", camera.up), ("fore", camera.fore), ("lens", lens)):
            gl.glUniform3f(self._at(name), *value)
        gl.glUniform1f(self._at("tall"), 0.0)
        gl.glUniform1i(self._at("look"), stage.look)
        gl.glUniform1i(self._at("wide"), dome.TABLE)
        self._colours()
        self._table, self._table_frame = glass.texture(dome.TABLE, 2), c_uint()
        gl.glGenFramebuffers(1, byref(self._table_frame))
        gl.glBindFramebuffer(gpu.FRAME, self._table_frame)
        gl.glFramebufferTexture2D(gpu.FRAME, gpu.COLOUR, gpu.TEXTURE, self._table, 0)
        # Where in the panel anything of each part is: nothing else has to be worked out.
        self._flat, self._lows = [camera.bounds(1.15, 0.0, high) for high in (0.0, 1.0)], camera.bounds(0.62, 0.0, 0.0)
        self._uprights = [camera.bounds(1.0 + (dome.LAID - 1.0) * camera.lying, 0.0, 0.5 if look == AURORA else 1.0) for look in range(len(dome.LOOKS))]
        if gl.glGetError():
            raise gpu.Missing("the graphics chip does not take this")

    def again(self, look, listener, layers=None, headphones=True):
        """The next pictures with that one of dome.LOOKS, the listener as opaque as that, with headphones or not, all in these
        colours (showcase.py, which has several of these)."""
        self._glass.use()
        self._stage.chosen(look, listener, layers, headphones)
        self._gl.glUseProgram(self._light)
        self._gl.glUniform1i(self._at("look"), self._stage.look)
        self._colours()

    def _colours(self):
        """The colours of all the sounds, from -70 dB to 0, at ear height and up high."""
        levels = [2.0 * step - 70.0 for step in range(36)]
        self._four("loud", [each for level in levels for each in self._heard(level)])
        self._four("lofts", [each for level in levels for each in (*dome.tone(self._stage.layers["height"], level), 1.0)])

    def _heard(self, level, layer="base"):
        opacity, *rgb = dome.light(self._stage.layers[layer], level)
        return (*rgb, opacity)

    def _at(self, name):
        if name not in self._names:
            self._names[name] = self._gl.glGetUniformLocation(self._light, name.encode())
        return self._names[name]

    def _made(self, floor):
        """The program for the pictures: where on the disc each point is, from the panel's own (dome.Camera.plane())."""
        gl, words = self._gl, sheet.POINTS
        sheet.POINTS = POINTS
        try:
            program = super()._made(())
        finally:
            sheet.POINTS = words
        plane, each = self._stage.camera.plane(), self._stage.scale * self._points
        x, y = (value / self._stage.scale for value in self._stage.box[:2])
        rows = [value for a, b, c in (plane[:3], plane[3:6], plane[6:]) for value in (a / each, b / each, a * x + b * y + c)]
        gl.glUniformMatrix3fv(gl.glGetUniformLocation(program, b"disc"), 1, 0, (c_float * 9)(*gpu._columns(rows)))
        return program

    def draw(self, drawn, scale=1.0):
        """Have the picture made of a domestage.Drawn."""
        gl, sounds, look = self._gl, drawn.sounds[: dome.MOST], self._stage.look
        first = len(drawn.under)
        globe = next((each for each in drawn.between if each[0] == GLOBE), None)
        at = first + (drawn.between.index(globe) if globe else 0)  # so many come before it
        middle = [each for each in drawn.between if each is not globe]
        between = len(middle)
        gl.glUseProgram(self._light)
        gl.glUniform1i(self._at("count"), len(sounds))
        ups = any(each[2] >= dome.HIGH for each in sounds)
        if sounds:
            self._four("ways", dome.ways(sounds, dome.LOOKS[look]))
            self._four("tints", [value for each in sounds for value in self._heard(each[3])])
            gl.glUniform1fv(self._at("levels"), len(sounds), (c_float * len(sounds))(*(each[3] for each in sounds)))
        gl.glUniform1i(self._at("ups"), ups)
        gl.glUniform1f(self._at("loft"), dome.loft(sounds))
        self._four("low", self._heard(drawn.bass, "bass"))
        gl.glUniform1f(self._at("bass"), drawn.bass)
        gl.glUniform1fv(self._at("sway"), 5, (c_float * 5)(*drawn.sway))
        if sounds and look == AURORA:
            gl.glBindFramebuffer(gpu.FRAME, self._table_frame)
            gl.glViewport(0, 0, dome.TABLE, 2)
            self._part(TABLE)
        there = self._open([*drawn.under, *middle, *drawn.over], scale)
        gl.glEnable(sheet.BLEND)
        self._some(0, first)
        if sounds and look == HORIZON or drawn.bass > scene.SILENT_DB:
            self._part(DISC, self._flat[ups] if sounds and look == HORIZON else self._lows)
        self._stand(sounds, True)
        self._some(first, at - first)
        if globe:
            self._globe(globe)
        self._some(at, first + between - at)
        self._stand(sounds, False)
        self._some(first + between, there - first - between)
        gl.glDisable(sheet.BLEND)
        self._close()

    def _stand(self, sounds, beyond):
        """The light of the channels beyond the head, or before it."""
        if not sounds:
            return
        gl, camera = self._gl, self._stage.camera
        gl.glUseProgram(self._light)
        gl.glUniform1i(self._at("beyond"), beyond)
        if self._stage.look != HORIZON:
            self._part(STAND, self._uprights[self._stage.look])
            return
        for number, (x, y, z, level) in enumerate(sounds):
            if level > dome.SILENT and (x * camera.fore[0] + y * camera.fore[1] > 0.0) == beyond:
                across, up, near = camera.project(x, y, z)
                half = 22.0 * camera.focal / dome.FOCAL_MADE * near
                gl.glUseProgram(self._light)
                gl.glUniform1i(self._at("one"), number)
                self._part(POINT, (across - half, up - half, across + half, up + half))

    def _part(self, part, box=None):
        """Draw that part of dome.glsl, there in the panel: left, top, right, bottom."""
        gl = self._gl
        gl.glUseProgram(self._light)
        gl.glBindTexture(gpu.TEXTURE, self._table if part != TABLE else self._from)  # never read while it is made
        gl.glUniform1i(self._at("part"), part)
        if box:
            k, (x, y, _, _), points = self._stage.scale, self._stage.box, self._points
            left, top, right, foot = (int((value * k - start) * points) for value, start in zip(box, (x, y, x, y)))
            gl.glEnable(SCISSOR)
            gl.glScissor(max(0, left - 1), max(0, top - 1), max(0, right - left + 3), max(0, foot - top + 3))
        gl.glDrawArrays(gpu.TRIANGLES, 0, 3)
        if box:
            gl.glDisable(SCISSOR)

    def _four(self, name, values):
        self._gl.glUniform4fv(self._at(name), len(values) // 4, (c_float * len(values))(*values))
