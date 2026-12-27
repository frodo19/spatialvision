"""The remote key that shows or hides the room during a film, or its menu. Another, for the picture's analysis, is known where one was
written: it is not chosen here.

Kept in Kodi's own folder for keys, in the file where tools that edit keys have theirs, userdata/keymaps/gen.xml:
<keymap><fullscreenvideo><keyboard><key id="61616" mod="longpress">runaddon(service.spatialvision)</key>
So each sees and changes what the other did, and a tool that moves any other file of that folder
aside leaves it in place. Nothing else in the file is touched. A file of our own comes beside it only while a video is
in front (Above).

Kodi finds a key by its number alone, whatever the section: a key of the box's remote (61440 and up,
seen as a keyboard's) or of a TV's remote through HDMI-CEC (1 to 255) both work under <keyboard>.
Only the first may be pressed long: Kodi never tells a long press of the others.

The pure part (reading and changing the file's text) needs no Kodi, for the tests on a PC.
"""

import os
import xml.etree.ElementTree as ET

ACTION = "runaddon(service.spatialvision)"
OURS = (ACTION, "runscript(service.spatialvision)", "runaddon(\"service.spatialvision\")",
        "runscript(\"service.spatialvision\")")
# What each key does, as this file writes it, and as it may be written. The first is the room's.
ROOM, PICTURE = "room", "picture"
DOES = {ROOM: (ACTION, OURS),
        PICTURE: ("runscript(service.spatialvision,picture)",
                  ("runscript(service.spatialvision,picture)", "runscript(\"service.spatialvision\",picture)"))}
# The words of the first: its title, what it will do, only with a short press, done with a long press, with a short one.
SAID = 32061, 32068, 32073, 32075, 32076
WINDOW = "fullscreenvideo"
LEAVE = "NotifyAll(service.spatialvision,leave)"  # what those that go back do while one of our views is to be left first
LONG = 0x01000000
KEYBOARD = 0xF000  # from here on, keys seen as a keyboard's: those may be pressed long

# Names of the <remote> section, with their numbers (Kodi's IRTranslator), to tell a key already used.
REMOTE = {
    "left": 169, "right": 168, "up": 166, "down": 167, "select": 11, "back": 216, "menu": 247,
    "info": 195, "display": 213, "title": 229, "play": 234, "pause": 230, "reverse": 226,
    "forward": 227, "skipplus": 223, "skipminus": 221, "stop": 224, "zero": 207, "one": 206,
    "two": 205, "three": 204, "four": 203, "five": 202, "six": 201, "seven": 200, "eight": 199,
    "nine": 198, "power": 196, "mytv": 49, "mymusic": 9, "mypictures": 6, "myvideo": 7,
    "record": 232, "start": 37, "volumeplus": 208, "volumeminus": 209, "channelplus": 210,
    "channelminus": 211, "pageplus": 210, "pageminus": 211, "mute": 192, "recordedtv": 101,
    "guide": 50, "livetv": 24, "liveradio": 248, "epgsearch": 246, "star": 40, "hash": 41,
    "clear": 249, "enter": 22, "xbox": 213, "playlist": 255, "teletext": 250, "red": 251,
    "green": 252, "yellow": 253, "blue": 254, "subtitle": 44, "language": 45, "eject": 235,
    "contentsmenu": 236, "rootmenu": 237, "topmenu": 238, "dvdmenu": 239, "print": 240,
}


def usable(code):
    """A key Kodi can find again: a remote's, a game pad's or a keyboard's, not the mouse."""
    code &= ~LONG
    return 0 < code <= 0xFFFFFF and not (0xD000 <= code < 0xF000) and (code & 0xFFFF) != 0xFFFF


def can_hold(code):
    return (code & ~LONG) >= KEYBOARD


def _ours(text, which=ROOM):
    return "".join((text or "").split()).lower() in DOES[which][1]


def _code(section, key):
    """The number of a key of the file, or None when written by a name Kodi alone knows."""
    if key.get("id"):
        try:
            return int(key.get("id"), 0)
        except ValueError:
            return None
    if section.tag.lower() == "remote":
        return REMOTE.get(key.tag.lower())
    return None


def _held(key):
    return "longpress" in [m.strip() for m in (key.get("mod") or "").lower().split(",")]


def parse(text):
    """The file's tree, its comments kept; a new one when there is no file."""
    if not (text or "").strip():
        return ET.ElementTree(ET.Element("keymap"))
    root = ET.fromstring(text, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
    if root.tag.lower() != "keymap":
        raise ValueError("not a keymap")
    return ET.ElementTree(root)


def current(tree, which=ROOM):
    """(code, long press) of our key during a film, or None."""
    for window in tree.getroot():
        if not isinstance(window.tag, str) or window.tag.lower() != WINDOW:
            continue
        for section in window:
            if not isinstance(section.tag, str):
                continue
            for key in section:
                if isinstance(key.tag, str) and _ours(key.text, which):
                    return _code(section, key), _held(key)
    return None


def taken(trees, code, held, which=ROOM):
    """What the key already does during a film in these files, not counting ours: a text or None."""
    code &= ~LONG
    for tree in trees:
        for window in tree.getroot():
            if not isinstance(window.tag, str) or window.tag.lower() != WINDOW:
                continue
            for section in window:
                if not isinstance(section.tag, str) or section.tag.lower() not in ("keyboard", "remote"):
                    continue
                for key in section:
                    if not isinstance(key.tag, str) or _ours(key.text, which):
                        continue
                    if _code(section, key) == code and _held(key) == held and (key.text or "").strip():
                        return key.text.strip()
    return None


def forget(tree, which=ROOM):
    """Takes our key away, and what that leaves empty. True when there was one."""
    root, gone = tree.getroot(), False
    for window in list(root):
        if not isinstance(window.tag, str):
            continue
        for section in list(window):
            if not isinstance(section.tag, str):
                continue
            mine = [key for key in section if isinstance(key.tag, str) and _ours(key.text, which)]
            for key in mine:
                section.remove(key)
            if mine:
                gone = True
                if not any(isinstance(k.tag, str) for k in section):
                    window.remove(section)
        if gone and not any(isinstance(s.tag, str) for s in window):
            root.remove(window)
    return gone


def choose(tree, code, held, which=ROOM):
    """Our key becomes this one, pressed long or not, in place of what it did in a film in this file."""
    forget(tree, which)
    root = tree.getroot()
    plain = code & ~LONG
    for window in root:
        if not isinstance(window.tag, str) or window.tag.lower() != WINDOW:
            continue
        for section in window:
            if not isinstance(section.tag, str):
                continue
            for key in [k for k in section if isinstance(k.tag, str)]:
                if _code(section, key) == plain and _held(key) == held:
                    section.remove(key)
    window = next((w for w in root if isinstance(w.tag, str) and w.tag.lower() == WINDOW), None)
    if window is None:
        window = ET.SubElement(root, WINDOW)
    section = next((s for s in window if isinstance(s.tag, str) and s.tag.lower() == "keyboard"), None)
    if section is None:
        section = ET.SubElement(window, "keyboard")
    key = ET.SubElement(section, "key", {"id": str(code & ~LONG & 0xFFFFFF)})
    if held:
        key.set("mod", "longpress")
    key.text = DOES[which][0]


def over(trees, windows):
    """Our keys of a film in these files, as they are written there, for these windows too (their numbers): a tree, None if
    there are none."""
    mine = [(section.tag, key) for tree in trees for window in tree.getroot() if isinstance(window.tag, str) and window.tag.lower() == WINDOW
            for section in window if isinstance(section.tag, str)
            for key in section if isinstance(key.tag, str) and any(_ours(key.text, which) for which in DOES)]
    if not mine:
        return None
    root = ET.Element("keymap")
    for number in sorted(windows):
        window = ET.SubElement(root, "window%d" % number)
        for tag, key in mine:
            own = ET.SubElement(ET.SubElement(window, tag), key.tag, dict(key.attrib))
            own.text = key.text
    return ET.ElementTree(root)


def going_back(trees):
    """The keys that go back everywhere, or in a film, in these files: [(their section's name, the key)]. Not those held down for that."""
    return [(section.tag, key) for tree in trees for window in tree.getroot() if isinstance(window.tag, str) and window.tag.lower() in ("global", WINDOW)
            for section in window if isinstance(section.tag, str) and section.tag.lower() in ("keyboard", "remote")
            for key in section if isinstance(key.tag, str) and (key.text or "").strip().lower() == "back" and not _held(key)]


def leaving(tree, keys):
    """The same tree, or a new one, with those keys of a film telling our service instead; those of a keyboard held down too: as Kodi
    has them, that stops the video."""
    tree = tree or ET.ElementTree(ET.Element("keymap"))
    window = ET.SubElement(tree.getroot(), WINDOW)
    there = {(section, key.tag.lower(), *sorted(key.attrib.items())): key for section, key in keys}
    for (section, *_), key in there.items():
        short = ET.SubElement(ET.SubElement(window, section), key.tag, dict(key.attrib))
        short.text = LEAVE
        if section.lower() == "keyboard":
            held = ET.SubElement(window[-1], key.tag, dict(key.attrib, mod=",".join(filter(None, (key.get("mod"), "longpress")))))
            held.text = LEAVE
    return tree


def text(tree):
    return ET.tostring(tree.getroot(), encoding="unicode")


# Kodi's part ---------------------------------------------------------------------------------

def _read(path):
    try:
        with open(path, encoding="utf-8") as file:
            return file.read()
    except FileNotFoundError:
        return ""


def _others(folders, mine):
    """The other keymaps Kodi reads, to tell a key already used: none may stop the choice."""
    trees = []
    for folder in folders:
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        for name in names:
            path = os.path.join(folder, name)
            if not name.lower().endswith(".xml") or os.path.abspath(path) == os.path.abspath(mine):
                continue
            try:
                trees.append(parse(_read(path)))
            except (ET.ParseError, ValueError, OSError):
                pass
    return trees


def _save(path, tree):
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    old = _read(path)
    if old:  # the version before, beside it: another tool's gen.xml.old stays as it was
        with open(path + ".spatialvision.bak", "w", encoding="utf-8") as file:
            file.write(old)
    with open(path + ".tmp", "w", encoding="utf-8") as file:
        file.write(text(tree))
    os.replace(path + ".tmp", path)


class Above:
    """What our file of keys has while a video is in front, taken away as the video ends or is left.

    An add-on's window may be over the video: that of a player with a bar of its own, there as long as the video, or our own
    menu. Kodi then looks for a key in that window's part of its keymaps, not in the film's, and does what the key does everywhere
    if it has nothing there: our menu open, one that goes back in the film did that. Which window it will be is not known before:
    our keys are given to all that add-ons may have, by their numbers.

    And while one of our views that are to be left first is over it (look()'s `leaves`), the keys that go back tell our service,
    whatever they do to the film else."""

    FILE = "spatialvision.xml"
    OTHERS = range(13000, 13100)  # the windows of add-ons (Kodi's WINDOW_PYTHON_START)
    SOON, LATER = 0.5, 5.0  # seconds between two looks at whether the video is in front: before, and after
    HELD = 0.7  # seconds after such a key before it does what it did again: held down, it comes again and again, the second time after half a second

    def __init__(self, folder, log, system=None):
        """`system`: the folder of Kodi's own keymaps."""
        self._folder, self._log, self._system = folder, log, system
        self._path = os.path.join(folder, self.FILE)
        self._made, self._next = None, 0.0  # what the file was made for: the keymaps there were, as another key may be chosen meanwhile, and `leaves`
        self._leaves, self._until = False, 0.0  # as last looked at; until when they stay ours
        self._known = None  # Kodi's own keys that go back
        if os.path.exists(self._path):  # Kodi did not end well
            self._take_away()

    def pressed(self, now):
        """One of those that go back was."""
        self._until = now + self.HELD

    def look(self, playing, now, leaves=False):
        """At each turn of the service. `playing`: whether a video is; `now`: time.monotonic(); `leaves`: whether what is over the
        video goes away first with the key that goes back."""
        if not playing:
            self.clear()
            return
        leaves = leaves or now < self._until
        if now < self._next and leaves == self._leaves:
            return
        import xbmc

        front = bool(xbmc.getCondVisibility("Window.IsVisible(fullscreenvideo)"))
        self._leaves, self._next = leaves, now + (self.LATER if front else self.SOON)
        wants = (self._keymaps(), leaves) if front else None
        if wants == self._made:
            return
        keymaps = _others([self._folder], self._path) if front else []
        tree = over(keymaps, self.OTHERS)
        if front and leaves:
            if self._known is None:
                self._known = going_back(_others([self._system], self._path) if self._system else [])
            tree = leaving(tree, self._known + going_back(keymaps))
        self._made = wants
        if not tree:
            if os.path.exists(self._path):
                self._take_away()
            return
        try:
            with open(self._path + ".tmp", "w", encoding="utf-8") as out:
                out.write(text(tree))
            os.replace(self._path + ".tmp", self._path)
        except OSError as err:
            self._log("the keys only do over the video what they do without a window or a view there: %s" % err)
            return
        xbmc.executebuiltin("Action(reloadkeymaps)")

    def _keymaps(self):
        """Which there are but ours, and since when."""
        found = []
        try:
            with os.scandir(self._folder) as files:
                for file in files:
                    if file.name.endswith(".xml") and file.name != self.FILE:
                        found.append((file.name, file.stat().st_mtime_ns))
        except OSError:
            pass
        return sorted(found)

    def clear(self):
        """The video is over, or left, or the service is."""
        if self._made and os.path.exists(self._path):
            self._take_away()
        self._made, self._next, self._until = None, 0.0, 0.0

    def _take_away(self):
        import xbmc

        try:
            os.remove(self._path)
        except OSError as err:
            self._log("the keys given to what is over the video stay there: %s" % err)
            return
        xbmc.executebuiltin("Action(reloadkeymaps)")


class _Listen:
    """Waits for one key, then for the end of its repeats so that none reaches the window below."""

    def __init__(self, xbmcgui, background, words):
        class Window(xbmcgui.WindowDialog):
            def __init__(self):
                super().__init__()  # drawn on 1280 x 720, whatever the screen
                self.code, self.cancelled, self.last = None, False, 0.0
                self.addControl(xbmcgui.ControlImage(0, 0, 1280, 720, background))
                # A label does not wrap: two short lines, as wide as the screen allows. font13 is in every skin.
                self.addControl(xbmcgui.ControlLabel(40, 300, 1200, 40, "[B]%s[/B]" % words[0], "font13",
                                                     "0xFFFFFFFF", alignment=0x00000002))
                self.addControl(xbmcgui.ControlLabel(40, 356, 1200, 40, words[1], "font13",
                                                     "0xFF9AA3AE", alignment=0x00000002))

            def onAction(self, action):
                import time
                self.last = time.monotonic()
                if self.code is None and not self.cancelled:
                    if action.getId() in (10, 92):  # back: nothing chosen
                        self.cancelled = True
                    else:
                        self.code = action.getButtonCode()

        self.window = Window()

    def wait(self, monitor, seconds=20):
        """The key's number (0 when Kodi gives none), "back", or "none" after a while without any."""
        import time
        window = self.window
        window.show()
        start = time.monotonic()
        try:
            while not monitor.abortRequested():
                now = time.monotonic()
                if (window.code is not None or window.cancelled) and now - window.last > 0.6:
                    break
                if window.code is None and not window.cancelled and now - start > seconds:
                    return "none"
                monitor.waitForAbort(0.05)
            else:
                return "back"  # Kodi is closing
        finally:
            window.close()
        return "back" if window.cancelled else window.code


def run(addon):
    """The setting's button: shows the key chosen, lets another be chosen or it be taken away."""
    import xbmc
    import xbmcgui
    import xbmcvfs

    import skinfile
    import words as said  # the add-on's language (the setting « Language »)

    words = said.sayer(addon)
    title, will_do, only_short, done_long, done_short = (words(number) for number in SAID)
    dialog = xbmcgui.Dialog()
    path = os.path.join(xbmcvfs.translatePath("special://userdata/keymaps/"), "gen.xml")
    try:
        tree = parse(_read(path))
    except (ET.ParseError, ValueError):
        dialog.ok(title, words(32078) % "userdata/keymaps/gen.xml")
        return
    now = current(tree)
    if now is not None:
        state = words(32063 if now[1] else 32064)
        picked = dialog.select("%s - %s" % (title, state), [words(32065), words(32066)])
        if picked < 0:
            return
        if picked == 1:
            forget(tree)
            _save(path, tree)
            xbmc.executebuiltin("Action(reloadkeymaps)")
            dialog.notification("Spatial Vision", words(32077), os.path.join(addon.getAddonInfo("path"), "resources", "icon.png"), 4000)
            return
    background = os.path.join(addon.getAddonInfo("path"), "resources", "media", "dim.png")
    while True:
        listen = _Listen(xbmcgui, background, (words(32067), will_do))
        code = listen.wait(xbmc.Monitor())
        skinfile.keep(listen.window)  # freed at the script's end
        del listen
        if code == "back":
            return
        if code != "none" and usable(code):
            break
        again = words(32069 if code == "none" else 32070)  # nothing pressed, or a key Kodi gives no number for
        if not dialog.yesno(title, again, nolabel=words(32079), yeslabel=words(32080)):
            return
    if can_hold(code):
        picked = dialog.select(title, [words(32071), words(32072)])
        if picked < 0:
            return
        held = picked == 0
    else:
        if not dialog.yesno(title, only_short):
            return
        held = False
    others = _others([xbmcvfs.translatePath("special://xbmc/system/keymaps/"),
                      xbmcvfs.translatePath("special://userdata/keymaps/")], path)
    busy = taken([tree] + others, code, held)
    if busy and not dialog.yesno(title, words(32074) % busy):
        return
    choose(tree, code, held)
    _save(path, tree)
    xbmc.executebuiltin("Action(reloadkeymaps)")
    dialog.ok(title, done_long if held else done_short)
