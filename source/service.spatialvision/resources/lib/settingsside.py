"""The settings on a panel at the side of the video: what they change is seen beside it, on what plays.
RunScript(service.spatialvision,side), or down in the shortcut's menu.

It opens with the list of the tabs, the remote on the one of what is over the video; OK goes to its rows, in the same place, Back
leaves. The rows are those of the large page (settingspage.py), a tab at a time: up and down go from row to row, left and right change
the value of the one the remote is on, Back goes to the list again; the keys that skip in a film go to the tab beside from anywhere.

The view beside it is no picture of it but the service's own (viewer.py), where it always is: told which tab is open (tell()), it
shows the view that tab is about, and puts back what was there once the panel goes. Nothing is opened for the list, nor for
« Général »: what is over the video stays as it is until a tab with a view of its own is entered. The panel is at the left, or at the right while
the view is at the left. With the many windows of the picture's analysis it is where it hides the least of them, and never over
the one whose row the remote is on (_over()). A setting is written soon after it changed, and the service sees to it as always. The panel goes as the
shortcut's menu does: with its key, or as the video stops.
"""

import os
import threading
import time

import xbmc
import xbmcgui
import xbmcvfs

import allsettings
import modules
import quickmenu
import scopes
from colourwindow import _Paints, save
from picturewindow import STEPS
from settingsface import (
    BACK, DIM, EMPTY, GO_DOWN, GO_LEFT, GO_RIGHT, GO_UP, INK, NAME, NEXT, PAGE_DOWN, PAGE_UP, PLAY, PREVIOUS, SELECT, SOFT, Lines, Rows, argb,
)

PROPERTY = modules.SIDE_OPEN
X, Y, WIDE, HIGH = 44, 44, 520, 992  # the panel at the left; at the right it is as far from the edge
ROUND = 22  # how high its two ends are, each a picture
PAD = 34  # at its sides
TITLE = 92  # the middle of the tab's name
TAB_FIRST, TAB_EACH = 142, 68  # the list of the tabs: from where down, from one to the next
TAB_BACK = (60, 488, 60)  # behind the one the remote is on: from where, how wide, how high
LIST_KEYS = TAB_FIRST + TAB_EACH * len(allsettings.TABS) + 44  # the keys under that list; the panel ends there as well, and hides that much less
LINE, UNDER, EACH, KEYS = 874, (901, 927, 953), 452, 1002  # the line under the rows; those of the words below, and how long they may be; the keys
SHORT = {"general.prefer_truehd": 32897, "general.read_twice": 32899}  # names for where the letters are too large for theirs
SOON, LATER = 0.15, 1.2  # seconds from a change until it is written; for those of « Général », some of which make the service begin again
IDLE = 90.0  # without a key after which it goes
SLIDES = 260  # milliseconds in which all of it goes to the other side
WITH = {"speakers": "scene", "scene": "scene", "heat": "heat", "binaural": "binaural", "window": "window", "picture": "picture", "general": None}
OPENS = {"scene": "scene", "heat": "heat", "hdr": "picture", "wide": "picture", "tools": "picture", "board": "picture", "playback": "window"}


def tell(what):
    """The service: which view is to be over the video, "over" once the panel is gone."""
    xbmc.executebuiltin("NotifyAll(service.spatialvision,%s%s)" % (modules.SIDE_TOLD, what))


class Side(Lines):
    SLOT, FIRST, SLOTS = 48, 142, 15
    NAME_X, VALUE_X, INDENT = X + PAD, X + WIDE - 40, 18
    BACK, BACK_FILE, MARK = (60, 488), "set_line.png", (3, 13)
    NAMES, VALUES, HEAD_DOWN = "small", "head", 3
    LONG, SHORT, THICK, KNOB = 140, 50, 4, 13
    ARROW, CLEAR = 18, 6
    INKS = 0.7
    SCROLL = X + WIDE - 9

    def __init__(self, addon, media, profile, tab=""):
        super().__init__(media, PROPERTY)
        self._addon = addon
        self.c = allsettings.All.read(addon)
        self._kept = self.c.settings()  # what is written so far
        self._paints = _Paints(profile)
        self.rows = Rows(addon, self._paints, self.across)
        self.rows.speak(self.c)
        self.tab, self.place = tab if tab in allsettings.TABS else "scene", "tabs"  # or "rows"
        self.at, self.top = dict.fromkeys(allsettings.TABS, 0), dict.fromkeys(allsettings.TABS, 0)
        self.item = self.tab  # of the tabs' list, the one the remote is on
        self.touched, self._due, self.shows, self._right = time.monotonic(), None, "", False  # `shows`: what the service was told, "" for nothing yet
        self._writing = threading.Lock()
        with self.together([(1920 - 2 * X - WIDE, 0, "right", SLIDES)]):
            self._build()
        self.begin()
        self.update()

    # ---- all there is, once
    def _build(self):
        self.image("ground_top", (X, Y, WIDE, ROUND), "set_side_top.png")
        for place, foot in ("rows", Y + HIGH), ("tabs", LIST_KEYS + Y + HIGH - KEYS):
            self.image("ground_" + place, (X, Y + ROUND, WIDE, foot - Y - 2 * ROUND), "set_side.png", token=place)
            self.image("ground_foot_" + place, (X, foot - ROUND, WIDE, ROUND), "set_side_foot.png", token=place)
        self.label("title", X + PAD, TITLE, 360, "title", INK)
        self.label("number", X + PAD, TITLE + 1, 100, "small", SOFT, token="number")
        for k, name in enumerate(allsettings.TABS):
            self._tab_there(name, TAB_FIRST + TAB_EACH * k)
        self._lines()
        self.image("scroll", (self.SCROLL, self.FIRST, 3, 10), "white.png", EMPTY, token="scroll")
        self.image("line", (X + 1, LINE, WIDE - 2, 1), "white.png", "0xFF343944", token="rows")
        for k, middle in enumerate(UNDER):
            self.label("under%d" % k, X + PAD, middle, EACH + 10, "head", SOFT, token="rows")
        for place, middle in ("rows", KEYS), ("tabs", LIST_KEYS):
            for k in range(2):  # what the keys do: at the left, and at the right
                for name, colour in ("key", NAME), ("does", DIM):
                    self.label("%s_%s%d" % (name, place, k), 0, middle, 200, "head", colour, token="keys_%s%d" % (place, k))

    def _tab_there(self, name, top):
        """One of the tabs in their list, once: which one the remote is on is told by a word alone, for it to be seen at once."""
        left, wide, high = TAB_BACK
        self.image("tabback_" + name, (left, top, wide, high), "set_named.png", token="at_" + name)
        self.image("tabmark_" + name, (left + 1, top + 15, 4, high - 30), "white.png", token="at_" + name)
        for state, colour in ("off", NAME), ("on", INK):
            self.label("%s_%s" % (name, state), X + PAD, top + high // 2, EACH, "row", colour, token="%s_%s" % (name, state))

    # ---- what there is to see now
    def update(self, changed=False):
        """`changed`: a row has another value, and nothing else is new."""
        with self.door:
            self.gather()
            was, self.shows = self.shows, self._view()
            self._right = self._over(self._right and self.shows == was)
            seen = self._tab() | (self._list(True) | self._words() if self.place == "rows" else self._tabs())
            if self._right:
                seen.add("right")
            self._show(seen, changed)

    def _view(self):
        """What the service is to show: the view the tab is about; for the list and « Général », what there is already."""
        if self.place == "tabs":
            return self.shows
        return "infos" if self.row == "window.infos_opacity" else WITH[self.tab] or self.shows

    def _over(self, now):
        """Whether the panel is to be at the right; `now`: whether it is, and stays without a reason to go."""
        shows = self.shows or WITH[self.tab]  # nothing told yet: where the view of the tab it opened on is, or will be
        if shows != "picture":
            return shows != "infos" and "left" in self.c.window.corner
        here, there = X, 1920 - X - WIDE
        if now:
            here, there = there, here
        windows = self._windows()
        hidden = lambda x, box: max(0, min(box[0] + box[2], x + WIDE) - max(box[0], x)) * max(0, min(box[1] + box[3], Y + HIGH) - max(box[1], Y))  # noqa: E731
        own = windows.get(self._window_of(self.row))
        if own:
            return now != (hidden(there, own) < hidden(here, own))
        return now != (sum(hidden(there, box) for box in windows.values()) < 0.5 * sum(hidden(here, box) for box in windows.values()))

    def _windows(self):
        """{name: its box} of the analysis as the service has it over the video (picture.look_of()), but for a picture over all of it."""
        c = self.c.picture
        tools = c.tools if c.view or c.tools else [scopes.TOOLS[0]]
        found = scopes.arrangement(c.view, c.layout, c.corner, c.size, tools, True, c.places() if c.grid else None, c.names)
        return {name: box for name, box, _ in found if name not in ("ground", "picture")}

    def _window_of(self, row):
        """The window such a row is about, if it is about one."""
        name = row.partition(".")[2] if row.startswith("picture.") else ""
        return next((tool for tool, more in self.c.picture.OWN.items() if more == name), name)

    def _tab(self):
        """What is above the rows, or above the tabs."""
        c, said, seen = self.c, self.rows.said, {self.place}
        text = "[B]%s[/B]" % said.say(allsettings.TAB_WORD[self.tab] if self.place == "rows" else 32894)
        self.put("title", text=text)
        if self.tab == "speakers" and self.place == "rows":
            self.put("number", text=said.number(c))
            self.reach("number", X + PAD + self.across(text, "title") + 16, 160)
            seen.add("number")
        return seen

    def _tabs(self):
        """The list of them."""
        say, seen = self.rows.said.say, set()
        for name in allsettings.TABS:
            text = say(allsettings.TAB_WORD[name])
            self.put(name + "_off", text=text)
            self.put(name + "_on", text="[B]%s[/B]" % text)
            seen.add("%s_%s" % (name, "on" if name == self.item else "off"))
        self.put("tabmark_" + self.item, colour=argb(self.rows.accent(self.c)))
        self._fresh, self._taken = set(), set()
        return seen | {"at_" + self.item} | self._keys([(say(32876), say(32256)), ("OK", say(32869))])

    def _named(self, row, name, room):
        if row in SHORT and self.across("[B]%s[/B]" % name, self.NAMES) > room:
            return self.rows.said.say(SHORT[row])
        return name

    def _words(self):
        """What is said of the row, and what the keys do."""
        c, said, say, row = self.c, self.rows.said, self.rows.said.say, self.row
        held = c.picture.held
        lines = self._wrapped(say(32639) if held else said.row(c, row)[2], "head", EACH, len(UNDER))
        for k in range(len(UNDER)):
            self.put("under%d" % k, text=lines[k] if k < len(lines) else "")
        keys = [(say(32876), say(32893))]
        if c.opens(row):
            keys.append(("OK", say(32869)))
        elif c.picture.grid and c.picture.at in c.picture.places():
            keys.append(("OK", say(32877)))
        return self._keys(keys[:0] if held else keys)

    def _keys(self, keys):
        """The first one at the left, the other at the right."""
        seen = set()
        for k, (key, does) in enumerate(keys):
            wide = self.across(key, "head")
            x = X + PAD if k == 0 else X + WIDE - PAD - wide - 8 - self.across(does, "head")
            at = "%s%d" % (self.place, k)
            self.put("key_" + at, text=key)
            self.reach("key_" + at, x, wide + 6)
            self.put("does_" + at, text=does)
            self.reach("does_" + at, x + wide + 8, self.across(does, "head") + 6)
            seen.add("keys_" + at)
        return seen

    # ---- the remote
    def onAction(self, action):
        code = action.getId()
        self.touched = time.monotonic()
        with self.door:
            told, runs, picture, was = self.shows, None, self.c.picture, (self.place, self.tab, self.row)
            if code in PLAY:
                xbmc.executebuiltin("PlayerControl(Play)")
                return
            if picture.held:  # a window is being placed: the arrows are for it
                if code in STEPS:
                    picture.move(*STEPS[code])
                    self._change()
                elif code == SELECT or code in BACK:
                    picture.held = None
                else:
                    return
            elif code in BACK:
                if self.place == "tabs":
                    self.close()
                    return
                self.place, self.item = "tabs", self.tab
            elif code in (PAGE_UP, PAGE_DOWN, NEXT, PREVIOUS):
                self._turn(1 if code in (PAGE_DOWN, NEXT) else -1)
            elif self.place == "tabs":
                if code in (GO_UP, GO_DOWN):
                    self.item = self._beside(self.item, 1 if code == GO_DOWN else -1)
                elif code in (GO_RIGHT, SELECT):
                    self.place, self.tab = "rows", self.item
                else:
                    return
            elif code in (GO_UP, GO_DOWN):
                rows = self.c.rows(self.tab)  # after the last one is the first
                self.at[self.tab] = (min(self.at[self.tab], len(rows) - 1) + (1 if code == GO_DOWN else -1)) % len(rows)
            elif code in (GO_LEFT, GO_RIGHT, SELECT):
                runs = self._changed(self.row, code)
            else:
                return
            self.c.on(self.row)
            self.update(self.place == "rows" and was == (self.place, self.tab, self.row))
            if self.shows != told:
                tell(self.shows)
        if runs:
            self.write()
            xbmc.executebuiltin("RunScript(service.spatialvision,%s)" % runs)

    @staticmethod
    def _beside(tab, way):
        return allsettings.TABS[(allsettings.TABS.index(tab) + way) % len(allsettings.TABS)]

    def _turn(self, way):
        self.place, self.tab = "rows", self._beside(self.tab, way)

    def _changed(self, row, code):
        """The row's next value or the one before; what it opens, if it is one of those that do."""
        c, at = self.c, self._place_of(row)
        if c.opens(row):
            return allsettings.RUNS[row] if code != GO_LEFT else None
        if code == SELECT and c.part(row)[0] is c.picture:
            before = c.settings()
            if c.picture.hold(row.partition(".")[2]):
                if c.settings() != before:  # the window was not there yet
                    self._change()
                self._stay(row, at)
                return None
        c.step(row, -1 if code == GO_LEFT else 1)
        self.rows.speak(c)
        self._stay(row, at)
        self._change()
        return None

    def _change(self):
        """To be written soon, for it to be seen on the video."""
        self._due = time.monotonic() + (LATER if self.tab == "general" else SOON)

    def write(self, only_due=False):
        """Keep what was changed so far."""
        with self._writing:
            with self.door:
                if self._due is None and only_due or only_due and time.monotonic() < self._due:
                    return
                self._due, now = None, self.c.settings()
            before, self._kept = self._kept, now
            save(self._addon, before, now)

    def finish(self):
        self.write()
        if self.shows:
            tell("over")
        self._paints.clear()
        self.over()


def window(addon, media=None, profile=None, tab=""):
    media = media or os.path.join(addon.getAddonInfo("path"), "resources", "media")
    profile = profile or xbmcvfs.translatePath(addon.getAddonInfo("profile"))
    return Side(addon, media, profile, tab)


def tab_of(shown, binaural=False):
    """The tab for the view that is over the video: one of modules.MODULES, or nothing."""
    tab = OPENS.get(shown.partition("-")[0], "scene")
    return "binaural" if tab == "scene" and binaural else tab


def run(addon, tab=""):
    """Over the video, until it is left; nothing without one, nor if the shortcut's menu or the panel itself is there: they go."""
    import layoutwindow

    if not xbmc.getCondVisibility("Player.HasVideo") or quickmenu.away():
        return
    if not xbmc.getCondVisibility("Window.IsActive(fullscreenvideo)"):  # from Kodi's settings, over a menu: nothing would be seen beside it
        xbmc.executebuiltin("ActivateWindow(fullscreenvideo)", True)
    home = xbmcgui.Window(quickmenu.HOME)
    home.clearProperty(quickmenu.AGAIN)
    home.setProperty(quickmenu.OPEN, "%.1f" % time.monotonic())
    panel, over = window(layoutwindow.fresh() or addon, tab=tab), []

    def watch():
        """What was changed is written; and away with it once its key is pressed again, once nobody touches it, or as the video stops."""
        turn = 0
        while not over:
            time.sleep(0.05)
            turn += 1
            panel.write(only_due=True)
            if turn % 200 == 0:
                home.setProperty(quickmenu.OPEN, "%.1f" % time.monotonic())  # it is still there
            if not over and (home.getProperty(quickmenu.AGAIN) or time.monotonic() - panel.touched > IDLE
                             or turn % 5 == 0 and not xbmc.getCondVisibility("Player.HasVideo")):
                panel.close()
                return

    watcher = threading.Thread(target=watch, name="spatialvision settings", daemon=True)
    try:
        watcher.start()
        panel.doModal()
    finally:
        over.append(True)
        watcher.join(2)
        home.clearProperty(quickmenu.OPEN)
        home.clearProperty(quickmenu.AGAIN)
        panel.finish()