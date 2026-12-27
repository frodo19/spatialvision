"""The add-on's own windows, given to Kodi as one file of a skin rather than control by control.

Each call a script makes to a control waits for Kodi's GUI and, after it, for the other scripts to let
it go on: some 5 ms each while another add-on is busy, and a window has up to a thousand controls, each
with the condition it is seen with. So a window made from Window, of the controls Image and Label, is
written as Kodi's skins are, and Kodi makes all of it by itself in one go, as it opens. For the window's
code nothing differs: Image and Label are made and changed as xbmcgui.ControlImage and ControlLabel are.
What is changed before the window is there goes in the file; after, Kodi's own control is told. Those that
may change are asked for as soon as the window is there (will_change()): each is given in an instant then, but
only once a picture is drawn while the window changes. And as Kodi lets calls in only for a moment of each
picture, as long as one follows the other, the many changes of a key are worked out first, then told one right
after the other (gather(), give()).

A window closed goes to keep(), and leave() at the script's end frees it.
"""

import os
import re
import time
from _thread import allocate_lock, get_ident  # few modules, and small ones: each takes time before the window is there

import xbmcgui
import xbmcvfs

SKIN, SIZE = "default", "720p"  # the folders of the file; 1280 x 720, as a window without a file has it
SIZES = {"720p": (1280, 720), "1080i": (1920, 1080)}
FIRST_ID = 3000  # as Kodi numbers the controls a script adds
PREFIX = "spatialvision-window-"  # the folders the files are in
FORGOTTEN = 3600.0  # seconds after which such a folder is one of a Kodi that did not end well
KEPT = 1.0  # seconds a closed window is kept: another add-on may just be reading the window on top
RIGHT, CENTRE_X = 0x1, 0x2  # Kodi's XBFONT_*, in an alignment

_KEPT = []  # (a window closed, when)
_SPECIAL = {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}


def _safe(text):
    return re.sub('[&<>"]', lambda m: _SPECIAL[m.group()], text)


def _words(text):
    """A label's text in the file: a number alone would be one of the skin's strings, and Kodi's reader
    takes away spaces at the ends and those after another."""
    if text.strip().isdigit():
        text = "$NUMBER[%s]" % text
    return re.sub(r"^ | $|(?<= ) | (?= )", "&#32;", _safe(text))


def _animated(animations):
    for event, effect in animations:
        fields = (field.split("=", 1) for field in effect.split(" "))
        yield "<animation %s>%s</animation>" % (" ".join('%s="%s"' % (name, _safe(value)) for name, value in fields), event)


class Group:
    """Controls that go together, added one after the other: its animations are for all of them. It may be inside another."""

    def __init__(self, animations, inside=None):
        self.animations, self.inside = animations, inside

    def path(self):
        """The groups it is in, the outermost first, and itself."""
        return (self.inside.path() if self.inside else []) + [self]


class _Control:
    """A control as it is to be; once Kodi has made it, every change is told to Kodi's own too."""

    window = number = condition = group = _real = None
    animations = ()

    def __init__(self, x, y, wide, high):
        self.box = [x, y, wide, high]

    def _tell(self, change, *said):
        if self.window:
            self.window.tell(self, change, said)

    def real(self):
        """Kodi's own."""
        if self._real is None:
            self._real = self.window.getControl(self.number)
        return self._real

    def setPosition(self, x, y):
        if self.box[:2] != [x, y]:
            self.box[:2] = x, y
            self._tell("setPosition", x, y)

    def setWidth(self, wide):
        if self.box[2] != wide:
            self.box[2] = wide
            self._tell("setWidth", wide)

    def setHeight(self, high):
        if self.box[3] != high:
            self.box[3] = high
            self._tell("setHeight", high)

    def setVisibleCondition(self, condition):
        self.condition = condition
        self._tell("setVisibleCondition", condition)

    def setAnimations(self, animations):
        self.animations = animations
        self._tell("setAnimations", animations)

    def lines(self):
        """The control in the file."""
        x, y, wide, high = self.box
        yield '<control type="%s" id="%d"><left>%d</left><top>%d</top><width>%d</width><height>%d</height>' % (
            self.kind, self.number, x, y, wide, high)
        yield self.own()
        if self.condition:
            yield "<visible>%s</visible>" % _safe(self.condition)
        yield from _animated(self.animations)
        yield "</control>\n"


class Image(_Control):
    """As xbmcgui.ControlImage, stretched to its box."""

    kind = "image"

    def __init__(self, x, y, wide, high, file, colorDiffuse="0xFFFFFFFF"):
        super().__init__(x, y, wide, high)
        self.file, self.colour = file, colorDiffuse

    def setImage(self, file, useCache=True):
        self.file = file
        self._tell("setImage", file, useCache)

    def setColorDiffuse(self, colour):
        self.colour = colour
        self._tell("setColorDiffuse", colour)

    def own(self):  # all a skin may have defaults of its own for
        return ("<texture>%s</texture><colordiffuse>%s</colordiffuse><aspectratio>stretch</aspectratio><fadetime>0</fadetime>"
                % (_safe(self.file), self.colour[2:]))


class Label(_Control):
    """As xbmcgui.ControlLabel, its words centred on its box's height."""

    kind = "label"

    def __init__(self, x, y, wide, high, text, font, textColor, alignment):
        super().__init__(x, y, wide, high)
        self.text, self.font, self.colour = text, font, textColor
        self.align = "right" if alignment & RIGHT else "center" if alignment & CENTRE_X else "left"

    def setLabel(self, text):
        self.text = text
        self._tell("setLabel", text)

    def own(self):
        return ("<label>%s</label><font>%s</font><textcolor>%s</textcolor><shadowcolor>00000000</shadowcolor><align>%s</align>"
                "<aligny>center</aligny><scroll>false</scroll><wrapmultiline>false</wrapmultiline>"
                % (_words(self.text), self.font, self.colour[2:], self.align))


def _remove(place):
    for path, folders, files in os.walk(place, topdown=False):
        try:
            for name in files:
                os.remove(os.path.join(path, name))
            os.rmdir(path)
        except OSError:
            pass


def _new_place(size=SIZE):
    """(a folder of its own for a window's file, the folder in it where the file goes)."""
    error = None
    for folder in ("/tmp", xbmcvfs.translatePath("special://temp/")):
        place = os.path.join(folder, "%s%x" % (PREFIX, time.time_ns()))  # Kodi remembers what is in a folder: a new one
        inner = os.path.join(place, "resources", "skins", SKIN, size)
        try:
            os.makedirs(inner)
        except OSError as err:
            error = err
            continue
        try:
            for name in os.listdir(folder):  # those of windows whose Kodi did not end well
                old = os.path.join(folder, name)
                if name.startswith(PREFIX) and time.time() - os.path.getmtime(old) > FORGOTTEN:
                    _remove(old)
        except OSError:
            pass  # another window's, just gone
        return place, inner
    raise error


class Window(xbmcgui.WindowXMLDialog):
    """In place of xbmcgui.WindowDialog, with Image and Label for its controls."""

    size = SIZE  # or "1080i": 1920 x 1080

    def __new__(cls, *args, **kwargs):
        place, folder = _new_place(cls.size)
        name = os.path.basename(place) + ".xml"  # no skin has a window of that name
        path = os.path.join(folder, name)
        with open(path, "w", encoding="utf-8") as file:  # Kodi wants it there now, and reads it as the window opens
            file.write("<window/>")
        window = super().__new__(cls, name, place, SKIN, cls.size)
        window._place, window._path = place, path
        window._made, window._changing, window._waiting, window._state, window._lock = [], [], [], "new", allocate_lock()
        window._gathered = {}  # {a thread that gathers: its changes}
        return window

    def __init__(self):
        super().__init__()

    def addControls(self, controls):
        for control in controls:
            control.window, control.number = self, FIRST_ID + len(self._made)
            self._made.append(control)

    def will_change(self, specs):
        """The window's code says which of its specs' controls may change while it is open."""
        self._changing = [spec.control for spec in specs]

    def tell(self, control, change, said):
        """A control was changed: in the file until it is written, then told once Kodi has made the controls."""
        with self._lock:
            if self._state == "written":
                self._waiting.append((control, change, said))
            if self._state != "there":
                return
        mine = self._gathered.get(get_ident())
        if mine is not None:  # the changes made aside, as the heat map's pictures, are told at once
            mine.append((control, change, said))
        else:
            self._told([(control, change, said)])

    @staticmethod
    def _told(changes):
        calls = [(getattr(control.real(), change), said) for control, change, said in changes]
        for call, said in calls:
            call(*said)

    def gather(self):
        """The changes this thread makes from now on are kept until its give()."""
        self._gathered[get_ident()] = []

    def give(self):
        self._told(self._gathered.pop(get_ident(), []))

    def _write(self):
        with self._lock:
            if self._state != "new":
                return
            self._state = "written"
            lines = ['<?xml version="1.0" encoding="UTF-8"?>\n<window type="dialog">\n<controls>\n']
            within = []  # the groups being written
            for control in self._made:
                path = control.group.path() if control.group else []
                while within != path[:len(within)]:
                    lines.append("</control>\n")
                    within.pop()
                for group in path[len(within):]:
                    lines += ['<control type="group"><left>0</left><top>0</top><width>%d</width><height>%d</height>' % SIZES[self.size],
                              *_animated(group.animations), "\n"]
                    within.append(group)
                lines += control.lines()
            lines += ["</control>\n"] * len(within)
            lines.append("</controls>\n</window>\n")
        with open(self._path + ".new", "w", encoding="utf-8", newline="\n") as file:
            file.write("".join(lines))
        os.replace(self._path + ".new", self._path)

    def onInit(self):
        """Kodi has made the controls."""
        for control in self._changing:
            control.real()
        with self._lock:  # what waits first, then what is changed from now on
            waiting, self._waiting = self._waiting, []
            self._told(waiting)
            self._state = "there"

    def show(self):
        self._write()
        super().show()

    def doModal(self):
        self._write()
        super().doModal()

    def clean(self):
        _remove(self._place)


def keep(window):
    """A window that was closed, any: freed by leave(), not at once."""
    _KEPT.append((window, time.monotonic()))
    if isinstance(window, Window):
        window.clean()


def leave():
    """At the script's end: free the windows closed, KEPT seconds after."""
    while _KEPT:
        window, closed = _KEPT[0]
        time.sleep(max(0.0, closed + KEPT - time.monotonic()))
        _KEPT.pop(0)
        del window
