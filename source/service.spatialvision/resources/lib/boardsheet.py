"""The pictures of the levels and of the plan of the objects (boards.py), made by the box's graphics chip as the room's are
(sheet.py): all by one, of the size of the largest, each taking as much of it as it needs.
"""

import math
import os

import boards
import sheet
import stage

SCISSOR = 0x0C11
INKED = bytes(min(255, 17 * each) for each in range(256))  # letters.py has 16 steps


def _white(wide, high, opacity):
    points = bytearray(b"\xff" * (4 * wide * high))
    points[3::4] = bytes(min(255, max(0, round(255 * opacity(x, y)))) for y in range(high) for x in range(wide))
    return wide, high, bytes(points)


def round_corners(name, r, line=0, around=False):
    """{name + "tl"...: a quarter of a disc, or of a line around it that thick, or what is `around` it}."""
    def part(x, y):
        far = math.hypot(r - x - 0.5, r - y - 0.5)
        inside = min(1.0, max(0.0, r - far + 0.5))
        return 1.0 - inside if around else inside - (min(1.0, max(0.0, r - line - far + 0.5)) if line else 0.0)

    return {name + which: _white(r, r, lambda x, y, across=across, down=down: part(r - 1 - x if across else x, r - 1 - y if down else y))
            for which, across, down in (("tl", 0, 0), ("tr", 1, 0), ("bl", 0, 1), ("br", 1, 1))}


def whole(r, line=0.0):
    """A disc as large as that, or the line around it that thick."""
    wide, r = 2 * math.ceil(r), float(r)

    def light(x, y):
        far = math.hypot(x + 0.5 - wide / 2.0, y + 0.5 - wide / 2.0)
        return min(1.0, max(0.0, r - far + 0.5)) - (min(1.0, max(0.0, r - line - far + 0.5)) if line else 0.0)
    return _white(wide, wide, light)


def soft_corners(r, each):
    """{"softl", "softr"}: the upper corners of a bar whose picture has two points only where they are, `each` pixels at 1080 lines
    apart: as light as the round corner lets them be, once Kodi has made them wide. The first is outside of the bar, a little."""
    second = each - (boards.GAP - each) / 2.0  # how far the other one is in it
    part = second * second / (2.0 * each)

    def light(x, y):
        up = boards.ROUND * (1.0 - (y + 0.5) / r)
        cut = boards.ROUND - math.sqrt(max(0.0, boards.ROUND ** 2 - up * up))  # what the corner takes of the bar in this row
        return max(0.0, 1.0 - cut / part) if not x else min(1.0, max(0.0, (second + each / 2.0 - cut) / (second - part + each / 2.0)))

    return {"softl": _white(2, r, light), "softr": _white(2, r, lambda x, y: light(1 - x, y))}


def _glow(k):
    """The light around a line 2 high, as a browser makes it: box-shadow 0 0 6px 1px."""
    high = 2 * round(boards.GLOW * k)
    spread = lambda at: math.erf(at / (3.0 * math.sqrt(2.0)))  # noqa: E731
    return _white(4, high, lambda x, y: boards.GLOWS * 0.5 * (spread((y + 0.5) / k - boards.GLOW + 2.0) - spread((y + 0.5) / k - boards.GLOW - 2.0)))


class Slate(sheet.Sheet):
    """What all of these boards are drawn on; `letters`: all there may be to write."""

    most = 4096

    def __init__(self, made, media, letters):
        pictures = {name: stage.read_png(os.path.join(media, name)) for name in ("white.png",)}
        kept = made[0].letters
        for name, told in kept.told.items():
            for letter in letters & set(told["glyphs"]):
                wide, high, points = kept.points(name, letter)
                if wide and high:
                    of = bytearray(b"\xff" * (4 * wide * high))
                    of[3::4] = points.translate(INKED)
                    pictures[name + letter] = wide, high, bytes(of)
        for board in made:
            if board.kind == "objects":
                k, r = board.fine[boards.ROOM_OF], (boards.LEAST_R + boards.MORE_R) * board.at["k"] * board.fine["objects"]
                pictures.update(round_corners("plan", round(8 * k)))
                pictures.update(round_corners("edge", round(8 * k), max(1, round(k))))
                pictures.update({"dot": whole(r), "hoop": whole(r, 2.0 * board.at["k"] * board.fine["objects"]), "disc-of": whole(6 * k), "ring-of": whole(6 * k, 2 * k)})
                continue
            k = board.fine[boards.NAMES_OF]
            r = max(2, round(boards.ROUND * k))
            pictures.update(round_corners("disc", r))
            pictures.update(round_corners("ring", r, max(1, round(k))))
            pictures.update(round_corners("out", r, around=True))
            pictures.update(soft_corners(board._r, board.areas["meters"][2] / board.size("meters")[0]), glow=_glow(board.fine["meters"]))
        sizes = [board.size(name) for board in made for name in board.areas]
        super().__init__(max(wide for wide, _ in sizes), max(high for _, high in sizes), pictures)

    def make(self, quads, size, path):
        gl = self._gl
        self._glass.use()
        gl.glEnable(SCISSOR)
        gl.glScissor(0, 0, *size)
        self.draw(quads)
        self.write(path, *size)
