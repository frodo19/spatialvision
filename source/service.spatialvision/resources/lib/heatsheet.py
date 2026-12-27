"""The heat maps' picture, made by the box's graphics chip as sheet.py makes the room's: what is under the map and over it, and
in between the map itself, worked out for each point (web/heat.glsl).
"""

import array
import math
import os
from ctypes import byref, c_float, c_int, c_uint, c_void_p

import fog
import gpu
import heat
import scene
import sheet

WORDS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "heat.glsl")
GAIN, CELL, FOG, SHOWN, WARM, FLOOR = range(1, 7)  # the parts of heat.glsl's "maps"
GRID = 24, 30, 12  # the cells of the fog's air: across, along and up
LESS = 3  # the fog is worked out for one point in so many each way: it is soft
WARMTH = 160, 200  # the points of the floor whose warmth is worked out
EACH = 12  # numbers told of each ball, or piece of a comet
ADD, BRIGHTER = 0x8006, 0x8008  # how what is drawn is mixed with what is there: over it, or the lighter of the two


def words(path=WORDS):
    """{name: its words} of the parts of heat.glsl, those of all of them before each."""
    with open(path, encoding="utf-8") as file:
        first, *parts = file.read().split("//== ")
    parts = dict(part.split("\n", 1) for part in parts)
    before = "#version 300 es\n" + parts.pop("all")
    return {name.split(":")[0] + ("" if name == "maps" else " where" if "where" in name else " seen"): before + each for name, each in parts.items()}


class _Program:
    """One of them: what it is told, by name."""

    def __init__(self, glass, points, corners=None):
        whole = gpu.ALL
        gpu.ALL = corners or whole
        try:
            self._gl, self.number = glass.gl, glass.program(points)
        finally:
            gpu.ALL = whole
        self._names = {}

    def use(self):
        self._gl.glUseProgram(self.number)
        return self

    def at(self, name):
        if name not in self._names:
            self._names[name] = self._gl.glGetUniformLocation(self.number, name.encode())
        return self._names[name]

    def set(self, name, *values):
        """One uniform of so many numbers, of 1 to 3."""
        getattr(self._gl, "glUniform%df" % len(values))(self.at(name), *values)

    def whole(self, name, value):
        self._gl.glUniform1i(self.at(name), int(value))

    def many(self, name, values, each):
        """An array of uniforms of `each` numbers, 1 or 4."""
        if values:
            getattr(self._gl, "glUniform%dfv" % each)(self.at(name), len(values) // each, (c_float * len(values))(*values))


class HeatSheet(sheet.Sheet):
    """`stage`: the heatstage one that says what is drawn; `points`: this picture's for each of the skin's pixels."""

    def __init__(self, stage, points, pictures):
        self._stage = stage
        left, top, wide, high = stage.box
        super().__init__(round(wide * points), round(high * points), pictures)
        gl, k = self._gl, stage.scale * points
        for name, takes in (("glUniform1f", (c_int, c_float)), ("glUniform1fv", (c_int, c_int, c_void_p)), ("glBlendEquation", (c_uint,)),
                            ("glBindVertexArray", (c_uint,)), ("glActiveTexture", (c_uint,))):
            function = getattr(gl, name)
            function.restype, function.argtypes = None, takes
        self._unit = k  # this picture's points for each of the panel's
        self._left, self._top = left * points, top * points
        self._lens = stage.lens[0] * k - self._left, stage.lens[1] * k - self._top, stage.lens[2] * k
        self._arrays = (c_uint * 2)()  # nothing told of each corner: whole pictures; what is told of each ball or piece
        gl.glGenVertexArrays(2, self._arrays)
        text, look = words(), stage.look
        self._maps = self._each = None
        if look in ("fog", "sheet"):
            self._maps = self._told_first(_Program(self._glass, text["maps"]))
            self._maps.set("size", self.wide, self.high)
            self._maps.set("ground", stage.ground)
            sides = scene.sides_of([self._spot(x, y) for x, y in stage.corners]) if stage.corners else []
            self._maps.many("sides", [value for side in sides for value in (*side, 0.0)], 4)
            self._maps.whole("edges", len(sides))
            self._maps.whole("gains", 1)
            self._maps.whole("under", 0)
        else:
            name = "balls" if look == "balls" else "comets"
            self._each = self._told_first(_Program(self._glass, text[name + " seen"], text[name + " where"]))
            self._each.set("size", self.wide, self.high)
            self._instances = c_uint()
            gl.glGenBuffers(1, byref(self._instances))
            gl.glBindVertexArray(self._arrays[1])
            gl.glBindBuffer(sheet.BUFFER, self._instances)
            for number in range(3):
                gl.glEnableVertexAttribArray(number)
                gl.glVertexAttribDivisor(number, 1)
                gl.glVertexAttribPointer(number, 4, sheet.FLOAT, 0, 4 * EACH, c_void_p(16 * number))
            gl.glBindVertexArray(0)
        if look == "fog":
            self._airy()
        elif look == "sheet":
            self._warm = self._target(*WARMTH)
        elif look == "balls":
            self._each.set("shift", *stage.shift)
            gl.glUniformMatrix3fv(self._each.at("seeing"), 1, 0, (c_float * 9)(*gpu._columns(stage.seeing)))
            self._each.set("square", stage.square)
            self._each.set("ground", stage.ground)
            self._tell([value for cell in stage.cells for value in (*cell, *(0.0,) * (EACH - 2))])
        else:
            self._each.set("unit", k)
        gl.glBindBuffer(sheet.BUFFER, self._buffer)
        if gl.glGetError():
            raise gpu.Missing("the graphics chip does not take this")

    def _spot(self, x, y):
        """Where in this picture that point of the panel is."""
        return x * self._unit - self._left, y * self._unit - self._top

    def _told_first(self, program):
        """What never changes: how it is seen, and the palette."""
        stage, stops = self._stage, heat.shown(self._stage.colours, self._stage.look)
        stops = [*stops, *((stops[-1][0] + more, *stops[-1][1:]) for more in range(1, 8 - len(stops)))]
        program.use()
        for name in ("eye", "right", "up", "fore"):
            program.set(name, *getattr(stage, name))
        program.set("lens", *self._lens)
        program.set("tall", 0.0)
        program.set("box", *stage.box3)
        program.whole("domed", not stage.corners)
        program.many("ink", [value for level, _, colour in stops for value in (*(each / 255.0 for each in colour), level)], 4)
        program.many("seen", [opacity for _, opacity, _ in stops], 1)
        return program

    def _target(self, wide, high):
        """(a picture to be read by the next program, what it is made in, its size)."""
        gl, made, frame = self._gl, self._glass.texture(wide, high), c_uint()
        for way in (0x2800, 0x2801):
            gl.glTexParameteri(gpu.TEXTURE, way, sheet.LINEAR)
        for way in (0x2802, 0x2803):
            gl.glTexParameteri(gpu.TEXTURE, way, 0x812F)
        gl.glGenFramebuffers(1, byref(frame))
        gl.glBindFramebuffer(gpu.FRAME, frame)
        gl.glFramebufferTexture2D(gpu.FRAME, gpu.COLOUR, gpu.TEXTURE, made, 0)
        if gl.glCheckFramebufferStatus(gpu.FRAME) != gpu.COMPLETE:
            raise gpu.Missing("the graphics chip does not take this size")
        return made, frame, wide, high

    def _airy(self):
        """What the fog needs: how much louder each place's has to be, and room for its air and its small pictures."""
        maps, homes = self._maps, self._stage.homes
        self._homes = [value for home in homes for value in (*home, 0.0)]
        maps.many("homes", self._homes, 4)
        maps.set("grid", *(float(each) for each in GRID))
        maps.set("ear", *self._stage.ear)
        steps = [0.0015 * k for k in range(-2000, 2001)]
        maps.set("cross_", sum(10.0 ** (-2.4 * (math.sqrt(a * a + 0.0144) - 0.12)) for a in steps) * 0.0015)
        gains = self._target(len(homes), 1)
        self._whole(GAIN, gains)
        self._gl.glActiveTexture(0x84C1)
        self._gl.glBindTexture(gpu.TEXTURE, gains[0])
        self._gl.glActiveTexture(0x84C0)
        self._air = self._target(GRID[0] * GRID[2], GRID[1])
        small = math.ceil(self.wide / LESS), math.ceil(self.high / LESS)
        self._small = [self._target(*small) for _ in range(1 if self._stage.corners else 2)]

    def _whole(self, part, target, under=None):
        """Have that part of "maps" made, in that picture."""
        gl, (_, frame, wide, high) = self._gl, target
        gl.glBindVertexArray(self._arrays[0])
        gl.glBindFramebuffer(gpu.FRAME, frame)
        gl.glViewport(0, 0, wide, high)
        gl.glUseProgram(self._maps.number)
        gl.glBindTexture(gpu.TEXTURE, under or self._from)  # never the one it is made in
        self._maps.whole("part", part)
        gl.glDrawArrays(gpu.TRIANGLES, 0, 3)
        gl.glBindVertexArray(0)

    def _tell(self, values):
        """The balls, or the pieces, to be drawn: EACH numbers of each."""
        gl, told = self._gl, array.array("f", values)
        gl.glBindBuffer(sheet.BUFFER, self._instances)
        data, size = told.buffer_info()
        gl.glBufferData(sheet.BUFFER, 4 * size, data, sheet.STREAM)

    def _pieces(self, first, count):
        """Draw so many of them, from that one on."""
        if count <= 0:
            return
        gl = self._gl
        gl.glUseProgram(self._each.number)
        gl.glBindVertexArray(self._arrays[1])
        gl.glBindBuffer(sheet.BUFFER, self._instances)
        for number in range(3):
            gl.glVertexAttribPointer(number, 4, sheet.FLOAT, 0, 4 * EACH, c_void_p(4 * EACH * first + 16 * number))
        gl.glDrawArraysInstanced(sheet.STRIP, 0, 4, count)
        gl.glBindVertexArray(0)
        gl.glBindBuffer(sheet.BUFFER, self._buffer)

    # ---- for each picture
    def draw(self, drawn, scale=1.0):
        """Have the picture made of a heatstage.Heat."""
        gl, under = self._gl, len(drawn.under)
        self._before(drawn)
        gl.glBindBuffer(sheet.BUFFER, self._buffer)
        there = self._open([*drawn.under, *drawn.over], scale)
        gl.glEnable(sheet.BLEND)
        self._some(0, under)
        self._map(drawn.told, 0)
        self._some(under, there - under)
        if not self._stage.corners:
            self._map(drawn.told, 1)
        gl.glDisable(sheet.BLEND)
        self._close()

    def _before(self, drawn):
        """What the map needs to be drawn from."""
        look, told = self._stage.look, drawn.told
        if look in ("sheet", "balls"):
            program = (self._maps or self._each).use()
            program.whole("count", len(told))
            program.many("from", [value for x, y, power in told for value in (x, y, power, 0.0)], 4)
            if look == "sheet" and told:
                program.set("small", *(float(each) for each in WARMTH))
                self._whole(WARM, self._warm)
        elif look == "fog":
            self._homes[3::4] = told
            if not any(told):
                return
            maps = self._maps.use()
            maps.many("homes", self._homes, 4)
            self._whole(CELL, self._air)
            maps.set("when", drawn.when % 36000.0)
            maps.set("lens", *(each / LESS for each in self._lens))
            for side, small in enumerate(self._small):
                maps.whole("side", side + 1 if len(self._small) > 1 else 0)
                self._whole(FOG, small, self._air[0])
            maps.set("lens", *self._lens)
            maps.set("small", *(float(each) for each in self._small[0][2:]))
            maps.set("size", *(float(each * LESS) for each in self._small[0][2:]))
        else:
            values = [[value for piece in part for value in self._piece(piece)] for part in told]
            self._counts = [len(each) // EACH for each in values]
            if any(self._counts):
                self._tell(values[0] + values[1])

    def _piece(self, piece):
        """A piece of a comet, in this picture's points."""
        ax, ay, bx, by, wide, wider, *more = piece
        return (*self._spot(ax, ay), *self._spot(bx, by), wide * self._unit, wider * self._unit, *more)

    def _map(self, told, before):
        """Draw the map: what is beyond the head, or before it."""
        gl, look, here = self._gl, self._stage.look, (None, self._frame, self.wide, self.high)
        if look == "fog":
            if any(told):
                self._whole(SHOWN, here, self._small[before][0])
        elif look == "sheet":
            if told and not before:
                self._whole(FLOOR, here, self._warm[0])
        elif look == "balls":
            half, count = self._stage.half, len(self._stage.cells)
            first, last = (half, count) if before else (0, half if not self._stage.corners else count)
            self._pieces(first, last - first)
        else:
            gl.glBlendEquation(BRIGHTER)
            self._pieces(self._counts[0] if before else 0, self._counts[before])
            gl.glBlendEquation(ADD)
