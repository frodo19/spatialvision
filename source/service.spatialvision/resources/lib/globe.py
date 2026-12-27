"""The globe around a sound that grows (swell.py), drawn by the box's graphics chip among the pictures of sheet.py: its lines are
worked out for each point of the picture, where the ray that point shows goes into the globe and where it comes out. The web page
draws the same with lines (web/app.js).
"""

import math
from ctypes import c_float, c_int

import gpu
import swell

WIDE = 1.27  # how thick a line is, in pixels of the panel
SCISSOR = 0x0C11
LINES = """#version 300 es
precision highp float;
uniform vec3 eye, right, up, fore, lens; // the camera, as dome.glsl's
uniform vec3 middle; uniform float reach, thick; uniform vec4 light;
out vec4 told;
const float CIRCLES[%(circles)d] = float[%(circles)d](%(heights)s), STEP = %(step).7f;
float cover(float off) { return clamp(thick * 0.5 + 0.5 - off, 0.0, min(1.0, thick)); }
float over(float under, float a) { return under + a - under * a; }

// How much of a line there is at that place of the globe, taken as a ball 1 wide.
float line(vec3 n) {
  vec3 across = dFdx(n), down = dFdy(n);
  float slope = max(length(vec2(across.z, down.z)), 1.0e-6), found = 0.0;
  for (int k = 0; k < %(circles)d; k++) found = max(found, cover(abs(n.z - CIRCLES[k]) / slope) * (k == %(circles)d / 2 ? 0.6 : 0.34));
  float flat_ = max(dot(n.xy, n.xy), 1.0e-5), off = abs(fract(atan(n.y, n.x) / STEP + 0.5) - 0.5) * STEP;
  slope = max(length(vec2(n.x * across.y - n.y * across.x, n.x * down.y - n.y * down.x)) / flat_, 1.0e-6);
  return max(found, cover(off / slope) * 0.34);
}

void main() {
  vec3 ray = fore + right * (gl_FragCoord.x - lens.x) / lens.z + up * (lens.y - gl_FragCoord.y) / lens.z;
  vec3 from = (eye - middle) / reach, way = ray / reach;
  float a = dot(way, way), b = dot(from, way), into = b * b - a * (dot(from, from) - 1.0), root = sqrt(max(into, 0.0));
  float deep = into / a; // 1 where the ray goes through its middle, 0 at its edge
  float edge = deep / max(length(vec2(dFdx(deep), dFdy(deep))), 1.0e-7), far = sqrt(clamp(1.0 - deep, 0.0, 1.0));
  float front = line(from + way * ((-b - root) / a)), back = line(from + way * ((root - b) / a));
  float seen = far < 0.8 ? 0.05 + 0.025 * far : 0.07 + 0.15 * (far - 0.8);
  seen = over(over(seen, 0.3 * back), front) * clamp(edge + 0.5, 0.0, 1.0);
  seen = over(seen, 0.5 * cover(abs(edge))) * light.a;
  told = vec4(light.rgb * seen, seen);
}""" % {"circles": len(swell.CIRCLES), "heights": ", ".join("%.7f" % math.sin(math.radians(each)) for each in swell.CIRCLES),
        "step": math.pi / swell.UPRIGHT}


class Globes:
    """`camera`: (eye, right, up, fore), a point of the panel being seen on eye + t * (fore + right * x + up * y); `lens`: where x and y
    are 0, and how far they go for 1, in this picture's points."""

    def __init__(self, glass, camera, lens, thick):
        gl = self._gl = glass.gl
        self._camera, self._lens, self._at = camera, lens, {}
        gl.glUniform1f.restype, gl.glUniform1f.argtypes = None, (c_int, c_float)
        gl.glUniform3f.restype, gl.glUniform3f.argtypes = None, (c_int, c_float, c_float, c_float)
        gl.glUniform4f.restype, gl.glUniform4f.argtypes = None, (c_int, c_float, c_float, c_float, c_float)
        self._program = glass.program(LINES)
        gl.glUseProgram(self._program)
        for name, value in zip(("eye", "right", "up", "fore", "lens"), (*camera, lens)):
            gl.glUniform3f(self._where(name), *value)
        gl.glUniform1f(self._where("thick"), thick)

    def _where(self, name):
        if name not in self._at:
            self._at[name] = self._gl.glGetUniformLocation(self._program, name.encode())
        return self._at[name]

    def draw(self, middle, reach, tint, light):
        """That globe over what is drawn so far: where it is and how far it reaches, its colour, how strong."""
        gl, corners = self._gl, [self._seen([m + a * reach for m, a in zip(middle, (x, y, z))])
                                 for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
        xs, ys = zip(*corners)
        left, top = int(max(0.0, min(xs) - 2.0)), int(max(0.0, min(ys) - 2.0))
        gl.glUseProgram(self._program)
        gl.glUniform3f(self._where("middle"), *middle)
        gl.glUniform1f(self._where("reach"), reach)
        gl.glUniform4f(self._where("light"), *tint, light)
        gl.glEnable(SCISSOR)
        gl.glScissor(left, top, max(0, int(max(xs)) + 3 - left), max(0, int(max(ys)) + 3 - top))
        gl.glDrawArrays(gpu.TRIANGLES, 0, 3)
        gl.glDisable(SCISSOR)

    def _seen(self, place):
        """Where in the picture a point is."""
        eye, right, up, fore = self._camera
        off = [a - b for a, b in zip(place, eye)]
        x, y, ahead = _solved((right, up, fore), off)
        return self._lens[0] + self._lens[2] * x / ahead, self._lens[1] - self._lens[2] * y / ahead


def _cross(a, b):
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _solved(ways, place):
    """How far along each of these three ways that place is."""
    crossed = _cross(ways[1], ways[2]), _cross(ways[2], ways[0]), _cross(ways[0], ways[1])
    size = _dot(ways[0], crossed[0])
    return [_dot(place, each) / size for each in crossed]
