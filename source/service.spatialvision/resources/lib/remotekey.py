"""The remote key that shows or hides the room during a film.

Kept in Kodi's own folder for keys, in the file where tools that edit keys have theirs, userdata/keymaps/gen.xml:
<keymap><fullscreenvideo><keyboard><key id="61616" mod="longpress">runaddon(service.spatialvision)</key>
So each sees and changes what the other did, and a tool that moves any other file of that folder
aside leaves it in place. Nothing else in the file is touched.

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
WINDOW = "fullscreenvideo"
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


def _ours(text):
    return "".join((text or "").split()).lower() in OURS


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


def current(tree):
    """(code, long press) of our key during a film, or None."""
    for window in tree.getroot():
        if not isinstance(window.tag, str) or window.tag.lower() != WINDOW:
            continue
        for section in window:
            if not isinstance(section.tag, str):
                continue
            for key in section:
                if isinstance(key.tag, str) and _ours(key.text):
                    return _code(section, key), _held(key)
    return None


def taken(trees, code, held):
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
                    if not isinstance(key.tag, str) or _ours(key.text):
                        continue
                    if _code(section, key) == code and _held(key) == held and (key.text or "").strip():
                        return key.text.strip()
    return None


def forget(tree):
    """Takes our key away, and what that leaves empty. True when there was one."""
    root, gone = tree.getroot(), False
    for window in list(root):
        if not isinstance(window.tag, str):
            continue
        for section in list(window):
            if not isinstance(section.tag, str):
                continue
            mine = [key for key in section if isinstance(key.tag, str) and _ours(key.text)]
            for key in mine:
                section.remove(key)
            if mine:
                gone = True
                if not any(isinstance(k.tag, str) for k in section):
                    window.remove(section)
        if gone and not any(isinstance(s.tag, str) for s in window):
            root.remove(window)
    return gone


def choose(tree, code, held):
    """Our key becomes this one, pressed long or not, in place of what it did in a film in this file."""
    forget(tree)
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
    key.text = ACTION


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

    import words as said  # the add-on's language (the setting « Language »)

    words = said.sayer(addon)
    title = words(32061)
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
        code = _Listen(xbmcgui, background, (words(32067), words(32068))).wait(xbmc.Monitor())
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
        if not dialog.yesno(title, words(32073)):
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
    dialog.ok(title, words(32075 if held else 32076))
