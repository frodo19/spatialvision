"""How wide a text is in the letters of the skin Kodi has now: told by the skin's own list of them (Font.xml, with what it includes)
and by the letters' own file (TrueType: "cmap", "hmtx"). Where they cannot be read, layoutwindow.wide() at the largest size a skin
gives that name.
"""

import glob
import json
import os
import re
import struct
import xml.etree.ElementTree as tree

from layoutwindow import wide

MOST = {"font10": 23, "font12": 25, "font13": 30, "font14": 33, "font45": 45, "font60": 60}


class _File:
    """One file of letters: how far each goes, in parts of the size."""

    def __init__(self, path):
        with open(path, "rb") as file:
            self._data = data = file.read()
        count = struct.unpack(">H", data[4:6])[0]
        self._at = {data[k : k + 4]: struct.unpack(">I", data[k + 8 : k + 12])[0] for k in range(12, 12 + 16 * count, 16)}
        self._each = struct.unpack(">H", data[self._at[b"head"] + 18 : self._at[b"head"] + 20])[0]
        self._long = struct.unpack(">H", data[self._at[b"hhea"] + 34 : self._at[b"hhea"] + 36])[0]
        start = self._at[b"cmap"]
        for k in range(struct.unpack(">H", data[start + 2 : start + 4])[0]):
            table = start + struct.unpack(">I", data[start + 4 + 8 * k + 4 : start + 4 + 8 * k + 8])[0]
            if struct.unpack(">H", data[table : table + 2])[0] == 4:  # the usual one, of the first 65536 letters
                self._table = table
                break
        else:
            raise ValueError("no list of its letters")
        self._found = {}

    def _number(self, code):
        """Which of its drawings a letter has, 0 for none."""
        data, table = self._data, self._table
        twice = struct.unpack(">H", data[table + 6 : table + 8])[0]
        ends = struct.unpack(">%dH" % (twice // 2), data[table + 14 : table + 14 + twice])
        k = next((k for k, end in enumerate(ends) if code <= end), None)
        if k is None:
            return 0
        first, step, far = (struct.unpack(">H", data[at : at + 2])[0] for at in (table + 16 + n * twice + 2 * k for n in (1, 2, 3)))
        if code < first:
            return 0
        if not far:
            return (code + step) % 65536
        at = table + 16 + 3 * twice + 2 * k + far + 2 * (code - first)
        number = struct.unpack(">H", data[at : at + 2])[0]
        return (number + step) % 65536 if number else 0

    def wide(self, letter):
        if letter not in self._found:
            number = min(self._number(ord(letter)), self._long - 1)
            at = self._at[b"hmtx"] + 4 * number
            self._found[letter] = struct.unpack(">H", self._data[at : at + 2])[0] / self._each
        return self._found[letter]


def _filled(text, told):
    return re.sub(r"\$PARAM\[(\w+)\]", lambda found: told.get(found.group(1), ""), text or "").strip()


def _fonts(set_, parts, told, found):
    """{name: (its file, its size)} of a list of letters, with what it includes."""
    for each in set_:
        if each.tag == "font":
            name, file, size = (_filled(each.findtext(tag), told) for tag in ("name", "filename", "size"))
            if name and file and re.fullmatch(r"\d+(\.\d+)?", size):
                found.setdefault(name, (file, float(size)))
        elif each.tag == "include":
            part = parts.get(each.get("content") or _filled(each.text, told))
            if part is not None:
                given = {one.get("name"): one.get("default") if one.text is None else one.text for one in part.findall("param")}
                given.update({one.get("name"): _filled(one.get("value") or one.text, told) for one in each.findall("param")})
                body = part.find("definition")
                _fonts(part if body is None else body, parts, {name: value or "" for name, value in given.items()}, found)
    return found


class Letters:
    def __init__(self, skin="", chosen="Default", real=lambda path: path):
        """`skin`: its folder, `chosen`: which of its lists of letters, `real`: the path of a "special://" one."""
        self._fonts, self._files, self._told = {}, {}, {}
        try:
            self._read(skin, chosen, real)
        except (OSError, ValueError, KeyError, struct.error, tree.ParseError, AttributeError):
            self._fonts = {}

    def _read(self, skin, chosen, real):
        if not skin:
            return
        sizes = tree.parse(os.path.join(skin, "addon.xml")).getroot().findall("extension/res")
        size = next((each for each in sizes if each.get("default") == "true"), sizes[0])
        folder, high = os.path.join(skin, size.get("folder")), float(size.get("height"))
        parts = {}
        for path in glob.glob(os.path.join(glob.escape(folder), "*[Ff]ont*.xml")):
            for each in tree.parse(path).getroot().iter("include"):
                if each.get("name"):
                    parts[each.get("name")] = each
        sets = tree.parse(os.path.join(folder, "Font.xml")).getroot().findall("fontset")
        found = _fonts(next((each for each in sets if each.get("id") == chosen), sets[0]), parts, {}, {})
        for name in MOST:
            file, size = found.get(name) or found["font13"]  # as Kodi does for a name a skin does not have
            path = next((path for path in (real(file), os.path.join(skin, "fonts", file), real("special://xbmc/media/Fonts/" + file)) if os.path.isfile(path)), None)
            if path is None:
                raise ValueError("no such file of letters")
            if path not in self._files:
                self._files[path] = _File(path)
            self._fonts[name] = self._files[path], size * 1080 / high

    def wide(self, text, name):
        """How many pixels of 1920 x 1080 it takes."""
        key = text, name
        if key not in self._told:
            plain = text.replace("[B]", "").replace("[/B]", "")
            if name in self._fonts:
                file, size = self._fonts[name]
                self._told[key] = sum(map(file.wide, plain)) * size + (len(plain) * size / 24 if plain != text else 0)  # bold: each a 24th wider
            else:
                self._told[key] = wide(plain, MOST[name]) * (1.06 if plain != text else 1.0)
        return self._told[key]


def of_kodi():
    import xbmc
    import xbmcvfs

    try:
        asked = {"jsonrpc": "2.0", "id": 1, "method": "Settings.GetSettingValue", "params": {"setting": "lookandfeel.font"}}
        chosen = json.loads(xbmc.executeJSONRPC(json.dumps(asked)))["result"]["value"]
    except (KeyError, TypeError, ValueError):
        chosen = "Default"
    return Letters(xbmcvfs.translatePath("special://skin/"), chosen, xbmcvfs.translatePath)