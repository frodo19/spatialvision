"""The letters of the sound's modules over the video (boards.py), and their names: from resources/media/sound.bin, made ready by
tools/make_sound_media.py.

Places and sizes are told at 1080 lines; the letters kept are those of 2160, as Kodi's pictures are drawn on these boxes.
"""

import json
import math
import os
import zlib

FINE = 2  # points of a letter kept for one at 1080 lines
FILE = "sound.bin"
INK, DIM = (236, 239, 244), (169, 176, 189)  # what is written, and what is of less weight: as in the HDR windows
NAME, SMALL = ("b", 20), ("r", 15)  # a module's name, and what is beside it
NAME_AT, NAME_HIGH, BESIDE = (15, 24), 44, 10  # where it stands: its left, the middle of its capitals; what it takes; after it
ROUND = 6  # how round a module's corners are

_LOADED = {}


def plain(words):
    return words.replace("\u202f", " ").replace("\u00a0", " ")


class Letters:
    """sound.bin. A size is (kind, how large at 1080 lines): "r" or "b", bolder; the letters kept that are nearest are made as
    large as that."""

    def __init__(self, path):
        with open(path, "rb") as file:
            self.told, self._data = json.loads(file.readline()), file.read()
        self._points, self._best = {}, {}

    def best(self, size):
        """(the size kept to make that one of, how much larger it is to be made): the next larger one, if there is any."""
        if size not in self._best:
            kind, wanted = size[0], size[1] * FINE
            kept = sorted(int(name[1:]) for name in self.told if name[0] == kind)
            one = next((each for each in kept if each >= wanted - 0.01), kept[-1])
            self._best[size] = "%s%d" % (kind, one), wanted / one
        return self._best[size]

    def wide(self, words, size, apart=0.0):
        """How wide that is, `apart` more after each letter."""
        name, k = self.best(size)
        glyphs = self.told[name]["glyphs"]
        return sum((glyphs.get(letter) or glyphs["?"])[3] for letter in plain(words)) * k / FINE + apart * len(words)

    def points(self, name, letter):
        """(width, rows, its points: 0 to 15 of the ink)."""
        if name not in self._points:
            told = self.told[name]
            self._points[name] = zlib.decompress(self._data[told["at"] : told["at"] + told["long"]])
        at, _, wide, _, _, rows = self.told[name]["glyphs"][letter]
        return wide, rows, self._points[name][at : at + wide * rows]

    def place(self, words, x, y, size, apart=0.0):
        """[(name of the size kept, letter, left, top, width, height)] of each letter there is something of: `y` is the middle
        of the capitals."""
        name, k = self.best(size)
        told, found = self.told[name], []
        for letter in plain(words):
            letter = letter if letter in told["glyphs"] else "?"
            _, first, wide, on, top, rows = told["glyphs"][letter]
            if rows:
                found.append((name, letter, x + first * k / FINE, y + (top - told["middle"]) * k / FINE, wide * k / FINE, rows * k / FINE))
            x += on * k / FINE + apart
        return found


def load(media):
    """Those of the add-on's folder of pictures, read once."""
    if media not in _LOADED:
        _LOADED[media] = Letters(os.path.join(media, FILE))
    return _LOADED[media]


def after(letters, words):
    """Where what is beside a module's name starts: in its place without one."""
    return NAME_AT[0] + (letters.wide(words, NAME) + BESIDE if words else 0.0)


def name_wide(media, words, small=""):
    """How far to the right a module's name goes, and what is beside it."""
    letters = load(media)
    return NAME_AT[0] + letters.wide(words, NAME) + (BESIDE + letters.wide(small, SMALL) if small else 0.0)


def ground(media, wide, high, words, small, rgb, opacity, line, rounded=True):
    """[(its picture, (left, top, width, height) at 1080 lines)]: what a module of that size stands on, `line` the colour of the one
    around it, None for none, with its name and what is beside it. Three: its head, what is below, to be made as high as it is, and its foot."""
    from scopes import mixed, png

    letters, r = load(media), ROUND * FINE if rounded else 0
    own = tuple(rgb) + (round(255 * opacity),)
    steps = range(1, 16)
    inks = [own, tuple(line) + (255,) if line else own, (0, 0, 0, 0)] + [mixed(own, ink, step / 15) for ink in (INK, DIM) for step in steps]
    across, words_at, small_at = wide * FINE, 3, 18
    edge = b"\1" * FINE
    plain_row = edge + bytes(across - 2 * FINE) + edge
    points = bytearray(edge * wide * FINE + plain_row * (FINE * (NAME_HIGH - 1)))  # its first lines are the one around it
    parts = [(words, NAME_AT[0], NAME, words_at)] if words else []
    if small:
        parts.append((small, after(letters, words), SMALL, small_at))
    for text, x, size, first in parts:
        table = bytes([0] + [first + step - 1 for step in steps]).ljust(256, b"\0")
        for name, letter, left, top, _, _ in letters.place(text, x, NAME_AT[1], size):
            long, rows, its = letters.points(name, letter)
            at, long_at = round(top * FINE) * across + round(left * FINE), long
            for row in range(rows):
                points[at : at + long_at] = its[row * long : (row + 1) * long].translate(table)
                at += across
    foot = bytearray(plain_row * (ROUND * FINE - FINE) + edge * wide * FINE)
    known = {}
    for y in range(r):
        for x in range(r):
            far = math.hypot(r - x - 0.5, r - y - 0.5)
            there = min(1.0, max(0.0, r - far + 0.5))
            inside = min(1.0, max(0.0, r - FINE - far + 0.5)) if line else there
            if inside >= 1.0:
                continue
            # Of this point `inside` is ground, `there` - `inside` the line, the rest nothing
            seen = (there - inside) + inside * opacity
            ink = tuple(round(((there - inside) * a + inside * opacity * b) / seen) for a, b in zip(line or rgb, rgb)) + (round(255 * seen),) if seen else inks[2]
            if ink not in known:
                known[ink] = len(inks)
                inks.append(ink)
            for picture, row in ((points, y), (foot, ROUND * FINE - 1 - y)):
                picture[row * across + x] = picture[(row + 1) * across - 1 - x] = known[ink]
    return [(png(across, NAME_HIGH * FINE, bytes(points), inks), (0, 0, wide, NAME_HIGH)),
            (png(across, FINE, plain_row * FINE, inks[:2]), (0, NAME_HIGH, wide, high - NAME_HIGH - ROUND)),
            (png(across, ROUND * FINE, bytes(foot), inks), (0, high - ROUND, wide, ROUND))]
