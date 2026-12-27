"""A small picture of each of one's own views (views.py), for the shortcut's menu and for the web page: its modules, each at its
place over the darkened film, from the ready-made pictures of resources/media/views.bin (tools/make_views_media.py).

Drawn once, when a view is saved, on the side, a little at a time, and kept in the add-on's data: as large as the menu's own
pictures, with round corners and with square ones, as those are. Under another name each time a view changes: Kodi, as a browser,
remembers the pictures it has shown.

Only Python here, no library: a row of a picture is taken as one number with two bytes for each of its points, so that rows are
added up, some more than others, a whole one at once.
"""

import json
import os
import struct
import threading
import time
import zlib

import views

WIDE, HIGH, ROUND, LINE = 524, 296, 28, 2  # tools/make_menu_media.py's, at 2160 lines
EDGE = 52, 57, 68  # around a module
# How much wider or higher than it is a module's picture may be drawn to fill its place: words less than charts
STRETCHED = {"scene": 1.0, "picture": 1.0, "infos": 1.25, "facts": 1.25, "cell": 1.15, "column": 1.25, "rows": 1.25, "objects": 1.25, "cie": 1.2, "vector": 1.1, "meters": 6.0}
CHART = 3.0
FOLDER, MADE = "views", 1  # in the add-on's data; higher whenever they are drawn otherwise
PAUSE = 0.004  # seconds left to the others after each module


def _weights(from_, to):
    """For each of `to` rows made of `from_`: [(which one, how much of 256)]."""
    found, step = [], from_ / to
    for k in range(to):
        if step >= 1:  # smaller: all that is there
            start, end = k * step, (k + 1) * step
            parts = [(row, min(end, row + 1) - max(start, row)) for row in range(int(start), min(from_, int(end) + 1)) if min(end, row + 1) > max(start, row)]
        else:
            middle = max(0.0, min(from_ - 1.0, (k + 0.5) * step - 0.5))
            row = int(middle)
            parts = [(row, 1 - middle + row)] + ([(row + 1, middle - row)] if middle > row else [])
        whole = sum(part for _, part in parts)
        parts = [[row, round(256 * part / whole)] for row, part in parts]
        max(parts, key=lambda each: each[1])[1] += 256 - sum(part for _, part in parts)
        found.append(parts)
    return found


def _higher(points, wide, high, to):
    """Rows of `wide` points: `to` of them."""
    if to == high:
        return points
    rows, out = {}, []

    def row(k):
        if k not in rows:
            spread = bytearray(2 * wide)
            spread[::2] = points[k * wide : (k + 1) * wide]
            rows[k] = int.from_bytes(spread, "little")
        return rows[k]

    half = int.from_bytes(b"\x80\0" * wide, "little")
    for parts in _weights(high, to):
        total = half
        for k, part in parts:
            total += part * row(k)
        out.append(total.to_bytes(2 * wide, "little")[1::2])
        for k in [k for k in rows if k < parts[0][0]]:
            del rows[k]
    return b"".join(out)


def _turned(points, wide):
    """Its columns as rows."""
    return b"".join(points[k::wide] for k in range(wide))


def _sized(points, wide, high, to_wide, to_high):
    points = _turned(_higher(points, wide, high, to_high), wide)  # its columns
    return _turned(_higher(points, to_high, wide, to_wide), to_high)


class _Pieces:
    """views.bin."""

    def __init__(self, media):
        with open(os.path.join(media, "views.bin"), "rb") as file:
            self._told, self._data = json.loads(file.readline()), file.read()

    def of(self, module):
        """The name of the picture there is of that module."""
        kind = module["kind"]
        return next((name for name in ("%s-%s" % (kind, module.get("shows") or module.get("cell") or ""), kind) if name in self._told), None)

    def planes(self, name):
        """(red, green, blue: its points, one byte each; how wide; how high)"""
        at, long, wide, high, many = self._told[name]
        data = zlib.decompress(self._data[at : at + long])
        points = data[3 * many :]
        return [points.translate(data[k * many : (k + 1) * many].ljust(256, b"\0")) for k in range(3)], wide, high


def _fits(wide, high, box_wide, box_high, most):
    """How large it is drawn to fill the box, or two of its sides, no more than `most` times out of its shape."""
    across, down = box_wide / wide, box_high / high
    across, down = min(across, down * most), min(down, across * most)
    return max(1, round(wide * across)), max(1, round(high * down))


def drawn(pieces, boxes, pause=time.sleep):
    """The picture of those modules (views.boxes()): red, green, blue."""
    ground, wide, high = pieces.planes("ground")
    planes, part = [bytearray(each) for each in ground], WIDE / views.SCREEN[0]
    for module, (left, top, across, down) in boxes:
        x, y = round(left * part), round(top * part)
        across, down = min(WIDE, round((left + across) * part)) - x, min(HIGH, round((top + down) * part)) - y
        name = pieces.of(module)
        if across < 6 or down < 6 or not name:
            continue
        points, wide, high = pieces.planes(name)
        inner_wide, inner_high = across - 2, down - 2
        to_wide, to_high = _fits(wide, high, inner_wide, inner_high, STRETCHED.get(module["kind"], CHART))
        before, over = (inner_wide - to_wide) // 2, (inner_high - to_high) // 2
        for plane, own, edge in zip(planes, points, EDGE):
            card = own[4 * wide + 4]  # its ground, for what of the place it does not fill
            own = _sized(own, wide, high, to_wide, to_high)
            line, none = bytes((edge,)) * across, bytes((edge,)) + bytes((card,)) * inner_wide + bytes((edge,))
            for row in range(down):
                k = row - 1 - over
                if row in (0, down - 1):
                    made = line
                elif 0 <= k < to_high:
                    made = none[: 1 + before] + own[k * to_wide : (k + 1) * to_wide] + none[1 + before + to_wide :]
                else:
                    made = none
                at = (y + row) * WIDE + x
                plane[at : at + across] = made
        pause(PAUSE)
    return planes


def _corners(round_):
    """[(where, how much of the picture there is, how much of its line)] of the points at its edge, 0 to 1."""
    found = {}
    for down in range(HIGH):
        inner = LINE <= down < HIGH - LINE and (not round_ or ROUND <= down < HIGH - ROUND)
        for across in list(range(LINE)) + list(range(WIDE - LINE, WIDE)) if inner else range(WIDE):
            if round_ and min(across, WIDE - 1 - across) < ROUND and min(down, HIGH - 1 - down) < ROUND:
                far = ((ROUND - 0.5 - min(across, WIDE - 1 - across)) ** 2 + (ROUND - 0.5 - min(down, HIGH - 1 - down)) ** 2) ** 0.5
                there, within = (min(1.0, max(0.0, r + 0.5 - far)) for r in (ROUND, ROUND - LINE))
            else:
                there, within = 1.0, float(LINE <= across < WIDE - LINE and LINE <= down < HIGH - LINE)
            if there < 1 or within < 1:
                found[down * WIDE + across] = there, there - within
    return found


def png(planes, round_):
    """That picture as a file, its line drawn, its corners round or square."""
    planes, corners = [bytearray(plane) for plane in planes], _corners(round_)
    clear = bytearray(b"\xff") * (WIDE * HIGH)
    for at, (there, line) in corners.items():
        for plane in planes:
            plane[at] += round((255 - plane[at]) * line * 0.2)
        clear[at] = round(255 * there)
    if round_:
        planes.append(clear)
    each = len(planes)
    points = bytearray(each * WIDE * HIGH)
    for k, plane in enumerate(planes):
        points[k::each] = plane
    rows = b"".join(b"\0" + points[at : at + each * WIDE] for at in range(0, len(points), each * WIDE))

    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return b"".join((b"\x89PNG\r\n\x1a\n", part(b"IHDR", struct.pack(">IIBBBBB", WIDE, HIGH, 8, 6 if round_ else 2, 0, 0, 0)),
                     part(b"IDAT", zlib.compress(rows, 6)), part(b"IEND", b"")))


class Pictures:
    """Those of the views there are, in a folder of the add-on's data."""

    def __init__(self, profile, media, log):
        self._folder, self._media, self._log = os.path.join(profile, FOLDER), media, log
        self._lock, self._wanted, self._thread = threading.Lock(), {}, None
        self.files, self._square = {}, {}  # {a view's id: its picture's file}, of those made; whose name says which one it is
        try:
            told = os.stat(os.path.join(media, "views.bin"))
            self._stamp = "%d-%d-%d" % (MADE, told.st_size, told.st_mtime)
        except OSError:
            self._stamp = ""  # none can be made

    def want(self, found):
        """Those of these views: made on the side if they are not there, the others taken away."""
        wanted = {}
        for view in found:
            boxes = views.boxes(view)
            wanted[view["id"]] = "%s-%08x" % (view["id"], zlib.crc32(repr((self._stamp, boxes)).encode())), boxes
        with self._lock:
            self._wanted = wanted
            self._look()
            if self._stamp and len(self.files) < len(wanted) and not self._thread:
                self._thread = threading.Thread(target=self._make, name="spatialvision-views", daemon=True)
                self._thread.start()

    def _look(self):
        """What is there of them."""
        try:
            kept = set(os.listdir(self._folder))
        except OSError:
            kept = set()
        self._have({one: name for one, (name, _) in self._wanted.items() if {name + ".png", name + "_square.png"} <= kept})
        names = {name for name, _ in self._wanted.values()}
        for file in kept:
            if file.endswith((".png", ".part")) and file.partition(".")[0].replace("_square", "") not in names:
                try:
                    os.remove(os.path.join(self._folder, file))
                except OSError:
                    pass

    def _have(self, names):
        self._square = {one: os.path.join(self._folder, name + "_square.png") for one, name in names.items()}
        self.files = {one: os.path.join(self._folder, name + ".png") for one, name in names.items()}

    def _make(self):
        pieces = None
        failed = set()
        while True:
            with self._lock:
                left = [(one, *made) for one, made in self._wanted.items() if one not in self.files and made[0] not in failed]
                if not left:
                    self._thread = None
                    return
            one, name, boxes = left[0]
            try:
                pieces = pieces or _Pieces(self._media)
                planes = drawn(pieces, boxes)
                os.makedirs(self._folder, exist_ok=True)
                for round_, end in ((True, ".png"), (False, "_square.png")):
                    path = os.path.join(self._folder, name + end)
                    with open(path + ".part", "wb") as file:
                        file.write(png(planes, round_))
                    os.replace(path + ".part", path)
                    time.sleep(PAUSE)
            except (OSError, ValueError, KeyError, zlib.error) as err:
                failed.add(name)
                self._log("a view's small picture cannot be made: %s: %s" % (type(err).__name__, err))
                continue
            with self._lock:
                if self._wanted.get(one, ("",))[0] == name:
                    self._have({of: made for of, (made, _) in self._wanted.items() if of in self.files or of == one})

    def of(self, view, square=False):
        """Where a view's picture is, "" while there is none."""
        return (self._square if square else self.files).get(view, "")
