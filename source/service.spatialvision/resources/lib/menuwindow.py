"""The window "Menu du raccourci": which views the remote's shortcut key offers (modules.py), each on or off, and the corners of
their pictures, while the left
shows the menu as it comes over the video (quickmenu.py). Made as "Apparence de l'analyse" is (picturewindow.py)."""

import os
import zlib

import layoutwindow
import modules
import picturewindow
import quickmenu
import scopes
from words import language_of, sayer, words_path

UNDER = {"scene": 32618, "heat": 32619, "hdr": 32509, "wide": 32510, "tools": 32608, "board": 32620, "playback": 32666}
AROUND = {"scene": 32622, "heat": 32623}  # those of the sound once the binaural view is on
PIECES = 1 + 2 * len(modules.SECTIONS) + 3 * len(modules.MODULES)  # what darkens the video, the sections, the lines between, the frame; each view, its name, its frame


class MenuChoice:
    """The views offered, being chosen: one of them at least; and whether the corners of their pictures are square."""

    def __init__(self, offered, binaural=False, square=False, kinds=()):
        """`binaural`: whether Kodi plays for headphones; `kinds`: {view: the kind chosen last in the menu}, for the pictures alone."""
        self.offered, self.binaural, self.square, self.kinds = modules.of(" ".join(offered)), binaural, square, dict(kinds)

    @classmethod
    def read(cls, addon):
        kinds = {name: modules.KINDS[name][0][addon.getSettingInt(key) == 1][0] for name, key in (("heat", "heat_objects"), ("board", "board_view"))}
        return cls(modules.of(addon.getSettingString("remote_menu")), addon.getSettingBool("binaural"), addon.getSettingBool("menu_square"), kinds)

    def settings(self):
        return {"remote_menu": ("String", " ".join(self.offered)), "menu_square": ("Bool", self.square)}

    def rows(self):
        return list(modules.MODULES) + ["corners"]

    def step(self, row, way):
        if row == "corners":
            self.square = not self.square
            return
        found = [name for name in modules.MODULES if (name in self.offered) != (name == row)]
        self.offered = found or self.offered

    def options(self, row):
        return (False, True), self.square if row == "corners" else row in self.offered


class _MenuWords:
    def __init__(self, say):
        self.say = say

    def row(self, c, row):
        if row == "corners":
            return self.say(32383), self.say(32384 + c.square), self.say(32625 + c.square), None
        under = c.binaural and AROUND.get(row) or UNDER[row]
        return self.say(modules.WORDS[row]), self.say(32438 if row in c.offered else 32546), self.say(under), None

    def ends(self, c):
        return None


class _Sample:
    """The menu over the made-up film: files(choice), as picturewindow.Sample has it. Its words are drawn as those of the
    picture's analysis are: smaller than any of Kodi's letters."""

    def __init__(self, media, say, folder):
        self._media, self._say, self._folder, self._made = media, say, folder, {}
        here = os.path.dirname(os.path.abspath(__file__))
        told = [os.stat(path) for path in (os.path.join(media, "picture.bin"), os.path.abspath(__file__),
                                           words_path(os.path.dirname(os.path.dirname(here)), language_of(say)))]
        self._stamp = "menu-%s-%08x-" % (language_of(say), zlib.crc32(repr([(each.st_size, each.st_mtime_ns) for each in told]).encode()))
        try:
            os.makedirs(folder, exist_ok=True)
            for name in os.listdir(folder):
                if name.startswith("menu-") and not name.startswith(self._stamp):  # another version's
                    os.remove(os.path.join(folder, name))
        except OSError:
            pass

    def measure(self):
        pass

    def clear(self):
        pass

    def _words(self, number, wide, title):
        path = self._made[number] = os.path.join(self._folder, "%s%d.png" % (self._stamp, number))
        if not os.path.exists(path):
            sheet = scopes.Sheet(scopes.load(self._media), wide, 40, clear=True)
            if title:
                sheet.text(self._say(number).upper(), 2, 20, "r18", scopes.DIM)
            else:
                sheet.text(self._say(number), wide / 2, 20, "r22", scopes.INK, "center")
            with open(path, "wb") as file:
                file.write(sheet.png())
        return path

    def files(self, c):
        if len(c.offered) < 2:
            return []
        media, white = lambda name: os.path.join(self._media, name), picturewindow.WHITE_ALL
        q, (tiles, titles, lines, (wide, high), top) = quickmenu, quickmenu.places(c.offered)
        found = [(media("menu_shade.png"), (0, q.SHADE, 1920, 1080 - q.SHADE), white)]
        found += [(self._words(text, 300, True), (x, top - q.OVER - 20, 300, 40), white) for text, x in titles]
        found += [(media("white.png"), (line, top, 3, q.NAME + 14 - top), q.RULE) for line in lines]
        for name, x in tiles.items():
            found.append((media(q.picture_of(name, c.binaural, c.square, c.kinds.get(name, ""))), (x, top, wide, high), white))
            found.append((self._words(modules.SHORT[name], q.TILE[0], False), (x + (wide - q.TILE[0]) / 2, q.NAME - 20, q.TILE[0], 40), white))
        x = next(iter(tiles.values()))
        found.append((media(q.picture_of("frame", square=c.square)), (x - q.FAR, top - q.FAR, wide + 2 * q.FAR, high + 2 * q.FAR), q.frame(layoutwindow.ACCENT)))
        return found


def parts(addon, say, media, profile):
    note = lambda c: say(32395 if len(c.offered) > 1 else 32621)  # noqa: E731
    return (32612, MenuChoice.read(addon), _MenuWords(say), _Sample(media, say, profile),
            lambda plan: picturewindow.preview(plan, PIECES, note))


def window(addon, media=None, profile=None):
    return picturewindow.window(addon, media, profile, parts)


def run(addon):
    picturewindow.run(addon, parts)
