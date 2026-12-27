"""What takes long the first time after an install or an update, done ahead: this add-on's programs compiled,
and the pictures of the window "Apparence de l'analyse" (picturewindow.py) drawn. Else whoever opens a window
first waits for them.

    python3 ahead.py <options, as JSON>

In a process of its own, at the lowest priority, and only while nothing plays: a film that starts ends it, and
it goes on from there once nothing plays again. Each file is there whole or not at all, so it may end at any
moment. With all of it there, it ends at once.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LOOKS = ("language", "picture_view", "picture_display", "picture_corner", "picture_size", "picture_opacity", "picture_curve", "picture_cie", "picture_wave", "picture_wide")
SWITCHES = ("picture_black", "picture_edges", "picture_names", "picture_peak")
TOOLS = ("picture_tools", "picture_tools_wide", "picture_tools_alone")
TRIES = 3  # times it is started, at the most


def uncompiled(folder, level):
    """The programs in `folder` without a compiled file of their own as Kodi's Python, which leaves out as much as
    `level` says (sys.flags.optimize), would use it."""
    from importlib.util import MAGIC_NUMBER, cache_from_source

    found = []
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".py"):
            continue
        path = os.path.join(folder, name)
        told = os.stat(path)
        wanted = MAGIC_NUMBER + b"\0\0\0\0" + (int(told.st_mtime) & 0xFFFFFFFF).to_bytes(4, "little") + (told.st_size & 0xFFFFFFFF).to_bytes(4, "little")
        try:
            with open(cache_from_source(path, optimization=level or ""), "rb") as file:
                if file.read(16) == wanted:
                    continue
        except OSError:
            pass
        found.append(path)
    return found


class Ahead:
    """The service's: look() at each of its rounds, until `done`."""

    def __init__(self, addon, profile, log):
        self._log, self._proc, self._tries = log, None, 0
        self.done = False
        self._options = {"level": sys.flags.optimize, "magic": sys.implementation.cache_tag, "profile": profile,
                         "path": addon.getAddonInfo("path"),
                         "settings": dict({name: addon.getSettingInt(name) for name in LOOKS}, **{name: addon.getSettingBool(name) for name in SWITCHES},
                                          **{name: addon.getSettingString(name) for name in TOOLS})}

    def look(self, playing):
        if self._proc:
            code = self._proc.poll()
            if code is None:
                if playing:
                    self.close()
                    self._tries -= 1  # it was not its fault
                return
            self._proc, self.done = None, code == 0
            if self.done:
                self._log("the windows are ready ahead")
            return
        if playing:
            return
        if self._tries >= TRIES:
            self.done = True
            return
        self._tries += 1
        self._start()

    def _start(self):
        import shutil
        import subprocess

        # Kodi's own Python settings are not for another Python.
        env = {name: value for name, value in os.environ.items() if not name.startswith("PYTHON")}
        try:
            self._proc = subprocess.Popen(
                ["nice", "-n", "19", shutil.which("python3") or "/usr/bin/python3", "-B", os.path.abspath(__file__), json.dumps(self._options)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
        except OSError as err:
            self._log("the windows are not made ready ahead: %s" % err)
            self.done = True

    def close(self):
        if self._proc:
            self._proc.kill()
            self._proc.wait()
            self._proc = None


class _Addon:
    """What picturewindow.py and words.py ask of an add-on, without Kodi."""

    def __init__(self, path, settings):
        self._path, self._settings = path, settings

    def getAddonInfo(self, name):
        return self._path if name == "path" else ""

    def getSettingInt(self, name):
        return int(self._settings[name])

    def getSettingBool(self, name):
        return bool(self._settings[name])

    def getSettingString(self, name):
        return str(self._settings[name])

    def getLocalizedString(self, number):
        return ""


def main(options):
    import py_compile

    kept = os.path.join(HERE, "__pycache__")
    for name in os.listdir(kept) if os.path.isdir(kept) else ():
        if ".pyc." in name:  # half written, by one that was ended
            try:
                os.remove(os.path.join(kept, name))
            except OSError:
                pass

    def compiled(level):
        for path in uncompiled(HERE, level):
            try:
                py_compile.compile(path, optimize=level)
            except OSError:
                return  # the add-on's folder cannot be written: each Python compiles what it needs each time

    if sys.implementation.cache_tag == options["magic"]:  # else what this Python compiles is not for Kodi's
        compiled(options["level"])
    import picturewindow
    from words import sayer

    addon = _Addon(options["path"], options["settings"])
    media = os.path.join(options["path"], "resources", "media")
    picturewindow.Sample(media, sayer(addon), options["profile"]).files(picturewindow.PictureChoice.read(addon))
    compiled(0)  # and for the add-on's processes beside Kodi, as this one


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    main(json.loads(sys.argv[1]))
