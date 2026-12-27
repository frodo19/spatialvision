"""The settings on one large page: at the left a tab for each subject (allsettings.TABS), beside them its rows, and at the right the 3D
view, the heat map, the binaural view or the picture's analysis as they will be with these values. RunScript(service.spatialvision,settings).

Up and down go from row to row, left and right change the value of the one the remote is on. Back goes to the tabs from whichever row
it is on, and there it leaves the page: what was changed is kept. « Tout annuler » puts all back as it was when it was opened. It opens
with the remote on the tabs.

The preview is made by a thread (_work()), so that the words are there at once whatever it takes. The sounds in it are drawn in a
process of their own (pageshow.py, showcase.py). Over the room's still pictures they are one of the preview's pieces. There are two
sets of these: what is new goes to the one that is not seen, and is seen in place of the other once all of it is there.
"""

import json
import os
import threading

import xbmc
import xbmcgui
import xbmcvfs

import allsettings
import colours
import infosheet
import layoutwindow  # its ACCENT, which the made-up film's windows are drawn with
import pageshow
import scene as s
from colourwindow import HEAD_LOGO, VIEW_MARGIN, _Infos, _Paints, save
from menuwindow import _Sample as MenuSample
from picturewindow import STEPS, Sample
from settingsface import (
    BACK, CENTRE, DIM, EMPTY, GO_DOWN, GO_LEFT, GO_RIGHT, GO_UP, INK, NEXT, PAGE_DOWN, PAGE_UP, PREVIOUS, SELECT, SOFT, VIEW_BACK, WHITE,
    Lines, Rows, argb,
)
from words import language_of

PROPERTY = "spatialvision.settings"

GROUND, SIDE, RULE = "0xFF0B0C0F", "0xFF111318", "0xFF20242C"
MENU, ROWS_WIDE = 264, 640  # how wide the tabs' column is, and that of the rows
VIEW_X = MENU + ROWS_WIDE  # from there on the preview
TAB_X, TAB_FIRST, TAB_EACH = 38, 141, 62  # a tab's name: from where, the first one's middle, from one to the next: as the rows beside them
TAB_BACK = (12, 240, 58)  # behind it: from where, how wide, how high
UNDO_Y = 1032  # « Tout annuler »
WORDS_X, WORDS_WIDE = VIEW_X + 44, 928  # what is said of the row, and what the keys do: their middles
TITLE_Y, UNDER_Y, KEYS_Y = 908, (954, 986), 1032
SCALE = 1.72  # the skin's pixels for each of the panel's
PANEL = (round((VIEW_X + 1920 - s.PANEL_W * SCALE) / 2), 128)  # where the panel's corner is
FILM = (VIEW_X + 44, 200, 928)  # the made-up film: left, top, width
NOTE_Y = 772
PIECES = 20  # the preview's pictures, at the most
LIVE = "live"  # in place of a file: that of the sounds, wherever it is


class _Preview:
    """What is shown on the left: pieces(live) -> [(file or LIVE, box, colour, how much it is turned)], from the first drawn to the last."""

    def __init__(self, media, profile, paints, put):
        self._media, self._profile, self._paints, self._put = media, profile, paints, put
        self._say = self._infos = self._film = self._menu = None
        self._written = {}

    def speak(self, say):
        """All that is written in it is in that language from now on."""
        if self._say and language_of(say) == language_of(self._say):
            return
        self.close()
        self._say, self._written = say, {}
        self._film, self._menu = Sample(self._media, say, self._profile), MenuSample(self._media, say, self._profile)
        self._infos = _Infos(self._media, say, language_of(say), self._paints, self._drawn)

    def _drawn(self, part, path):
        self._written[part] = path
        self._put()

    def close(self):
        if self._infos:
            self._infos.close()
            self._film.clear()

    def near(self, tab):
        """That tab is shown, or the one beside: what takes long is begun."""
        if tab == "picture":
            self._film.measure()
        if tab == "window":
            self._infos.near()

    def kind(self, c, tab, row):
        """What the left is about: "room", "dome", "window", "infos", "picture" or "menu"."""
        part, _, name = row.partition(".")
        if tab in ("speakers", "scene", "heat"):
            return "room"
        if tab == "binaural":
            return "dome"
        if tab == "picture":
            return "picture"
        if part == "menu":
            return "menu"
        return "infos" if name == "infos_opacity" else "window"

    def scale(self, c, kind):
        return c.window.size / 100.0 * FILM[2] / 1920.0 if kind == "window" else SCALE

    def visible(self, c, kind):
        """What of the 3D view the film's picture has room for, as stageoverlay.py has it."""
        if kind != "window":
            return None
        left, top, k = self._place(c)
        return [round(each, 2) for each in (FILM[0] - left, FILM[1] - top, FILM[0] + FILM[2] - left, FILM[1] + FILM[2] * 9 / 16 - top)]

    def _place(self, c):
        """(left, top, the skin's pixels for each of its own) of the 3D view over the film, as panel.py puts it."""
        x, y, wide = FILM
        w, f = c.window, wide / 1920.0
        part = w.size / 100.0
        blank = w.blank()[0]
        left = VIEW_MARGIN - blank if "left" in w.corner else 1920 - s.PANEL_W * part - VIEW_MARGIN + blank
        top = VIEW_MARGIN if "top" in w.corner else 1080 - s.PANEL_H * part - VIEW_MARGIN
        return x + left * f, y + top * f, part * f

    def _over(self, found):
        """What is over a video of 1920 x 1080, on the made-up film."""
        x, y, wide = FILM
        f = wide / 1920.0
        return [("film.png", (x, y, wide, wide * 9 / 16), WHITE, 0.0)] + [
            (file, (x + box[0] * f, y + box[1] * f, box[2] * f, box[3] * f), colour, 0.0) for file, box, colour in found]

    def _room(self, c, left, top, k, fill, grid):
        whole = (left, top, s.PANEL_W * k, s.PANEL_H * k)
        found = [(s.room_file(self._media, "studio_fill.png"), whole, argb(VIEW_BACK, fill), 0.0), (s.room_file(self._media, "studio.png"), whole, argb((255,) * 3, grid), 0.0)]
        if c.scene.screen and s.surface():
            found.append((s.room_file(self._media, "screen.png"), whole, argb((255,) * 3, c.scene.screen_opacity / 100.0), 0.0))
        return found

    def pieces(self, c, tab, row, live):
        """`live`: (its file, its box from the panel's corner), None while there is none."""
        kind = self.kind(c, tab, row)
        layoutwindow.ACCENT = colours.ACCENTS[c.general.accent][0]
        s.use_room(*pageshow.room_of(c))
        if kind == "picture":
            return self._over(self._film.files(c.picture))
        if kind == "menu":
            return self._over(self._menu.files(c.menu))
        if kind == "infos":
            whole = (infosheet.LEFT, infosheet.TOP, infosheet.WIDE, infosheet.HIGH)
            found = [("infos_ground.png", whole, argb((255,) * 3, c.window.infos_opacity / 100.0)), ("infos_small.png", whole, WHITE)]
            for name, (x, y, wide, high) in infosheet.boxes().items():
                for part, light in ("words", 1.0), ("shaded", infosheet.shade(c.window.infos_opacity) / infosheet.DARKEST):
                    if light and (part, name) in self._written:
                        found.append((self._written[part, name], (whole[0] + x, whole[1] + y, wide, high), argb((255,) * 3, light)))
            return self._over(found)
        if kind == "dome":
            whole, view = (*PANEL, s.PANEL_W * SCALE, s.PANEL_H * SCALE), c.binaural.view
            found = [("dome_back_%s.png" % view, whole, WHITE, 0.0)]
            return found + self._live(live, *PANEL) + [("dome_front_%s.png" % view, whole, WHITE, 0.0)]
        if kind == "room":
            return self._room(c, *PANEL, SCALE, 1.0, 1.0) + self._live(live, *PANEL)
        w, (left, top, k) = c.window, self._place(c)
        x, y, wide, high = w.ground()
        found = self._over(()) + [("panel.png" if w.rounded else "white.png", (left + x * k, top + y * k, wide * k, high * k), argb(VIEW_BACK, w.opacity / 100.0), 0.0)]
        found += self._room(c, left, top, k, w.room_opacity / 100.0, w.grid_opacity / 100.0)
        logo, at = "logo_dolby_atmos.png", w.logo_at()
        shape = s.logo_width(os.path.join(self._media, logo), HEAD_LOGO[3])
        if at == "inside":
            (x, y, wide, high), turn = s.logo_inside("dolby_atmos", shape / HEAD_LOGO[3])
            found.append((logo, (left + x * k, top + y * k, wide * k, high * k), WHITE, turn))
        found += self._live(live, left, top)
        if at == "top":
            found.append((logo, (left + HEAD_LOGO[0] * k, top + HEAD_LOGO[1] * k, shape * k, HEAD_LOGO[3] * k), WHITE, 0.0))
        return found

    @staticmethod
    def _live(live, left, top):
        return [(LIVE, (left + live[1][0], top + live[1][1], *live[1][2:]), WHITE, 0.0)] if live else []

    def note(self, c, kind):
        if kind == "picture" and (c.picture.held or c.picture.grid and c.picture.at in c.picture.places()):
            return self._say(32639 if c.picture.held else 32640)
        if kind == "menu" and len(c.menu.offered) < 2:
            return self._say(32621)
        return self._say(32395) if kind in ("window", "infos", "picture", "menu") else ""


class Page(Lines):
    def __init__(self, addon, media, profile, log, tab=""):
        super().__init__(media, PROPERTY)
        self._addon = addon
        self.c = allsettings.All.read(addon)
        self.opened = self.c.copy()  # as it all was
        self._kept = self.c.settings()  # what is written so far
        self.paints = _Paints(profile)
        self.rows = Rows(addon, self.paints, self.across)
        self.rows.speak(self.c)
        self.tab, self.place = tab if tab in allsettings.TABS else allsettings.TABS[0], "tabs"  # or "rows"
        self.at, self.top = dict.fromkeys(allsettings.TABS, 0), dict.fromkeys(allsettings.TABS, 0)
        self.item = self.tab  # of the column at the left, the one the remote is on
        self.preview = _Preview(media, profile, self.paints, self._more)
        self._latest = self._page = None  # the last live picture there is: (page, file, box); which one was asked for last
        self._asked, self._shown, self._set = {}, [], 0  # the number of each page asked for; the pieces seen, and in which of their sets
        self._wish, self._asks, self._done, self._bell = None, 0, 0, threading.Condition()  # what the preview is to be; how often it was told, and done
        self.gone = False
        self._build()
        try:
            points = max(1.0, xbmcgui.getScreenHeight() / 1080)
        except (AttributeError, RuntimeError, TypeError, ValueError):
            points = 1.0
        from showcase import LivePreview

        self._log = log
        self.live = LivePreview({"media": media, "points": points}, self._came, log, self._more)
        self.update()
        self._preview(*self._wish)  # the first one: the window opens with it
        self._done = self._asks
        self._worker = threading.Thread(target=self._work, name="spatialvision-preview", daemon=True)
        self._worker.start()

    # ---- all there is, once
    def _build(self):
        self.image("ground", (0, 0, 1920, 1080), "white.png", GROUND)
        self.image("light", (VIEW_X, 0, 1920 - VIEW_X, 1080), "set_light.png")
        for k in range(2 * PIECES):
            self.image("piece%d" % k, (0, 0, 10, 10), "", token="piece%d" % k)
        self.label("note", FILM[0] + FILM[2] / 2, NOTE_Y, FILM[2], "small", DIM, CENTRE)
        self.label("number", WORDS_X, 90, 500, "number", INK, token="number")
        self.label("whose", WORDS_X, 142, 600, "small", SOFT, token="number")
        self.image("column", (0, 0, MENU, 1080), "white.png", GROUND)
        self.image("side", (MENU, 0, ROWS_WIDE, 1080), "white.png", SIDE)
        for k, x in enumerate((MENU, VIEW_X)):
            self.image("sideline%d" % k, (x, 0, 1, 1080), "white.png", RULE)
        for k, name in enumerate((*allsettings.TABS, "undo")):
            self._tab_there(name, UNDO_Y if name == "undo" else TAB_FIRST + TAB_EACH * k)
        self._lines()
        self.image("fade", (MENU + 1, 1080 - 60, ROWS_WIDE - 1, 60), "set_fade.png", token="more")
        self.image("scroll", (self.SCROLL, self.FIRST, 3, 10), "white.png", EMPTY, token="scroll")
        self.label("title", WORDS_X, TITLE_Y, WORDS_WIDE, "title", INK)
        for k, middle in enumerate(UNDER_Y):
            self.label("under%d" % k, WORDS_X, middle, WORDS_WIDE, "small", SOFT)
        for k in range(2):
            self.label("key%d" % k, WORDS_X, KEYS_Y, 200, "small", INK)
            self.label("does%d" % k, WORDS_X, KEYS_Y, 300, "small", DIM)
        self.begin()

    def _tab_there(self, name, middle):
        """One of the column's names, once: what is seen of it is told by words alone, for it to be there at once."""
        left, wide, high = TAB_BACK
        self.image("tabback_" + name, (left, middle - high // 2, wide, high), "set_tab.png", token="at_" + name)
        if name in allsettings.TABS:
            self.image("tabmark_" + name, (left + 1, middle - 15, 4, 30), "white.png", token=name + "_on")
        for state, colour in ("off", SOFT), ("on", INK):
            self.label("%s_%s" % (name, state), TAB_X, middle, left + wide - TAB_X, "row", colour, token="%s_%s" % (name, state))

    # ---- what there is to see now
    def update(self, changed=False):
        """`changed`: a row has another value, and nothing else is new."""
        with self.door:
            self.gather()
            seen = self._column() | self._list(self.place == "rows") | self._words()
            self._show(seen | {each for each in self.tokens if each.startswith("piece")}, changed)
            self._wish = self.c.copy(), self.tab, self.row, self.rows.said.say
        self._more()

    def _column(self):
        """The tabs, and what is below them."""
        say, seen, items = self.rows.said.say, set(), self._items()
        for name in items:
            text = say(allsettings.TAB_WORD[name] if name in allsettings.TABS else 32881)
            here = self.place == "tabs" and self.item == name
            self.put(name + "_off", text=text)
            self.put(name + "_on", text="[B]%s[/B]" % text if name in allsettings.TABS else text)
            seen.add("%s_%s" % (name, "on" if here or name == self.tab else "off"))
            if here:
                seen.add("at_" + name)
        self.put("tabmark_" + self.tab, colour=argb(self.rows.accent(self.c)))
        return seen

    def _items(self):
        """What the remote may be on in the column at the left, from the first down."""
        return list(allsettings.TABS) + ["undo"] * (self.c.settings() != self.opened.settings())

    def _words(self):
        """Under the preview: the row in a few words, what is said of it, and what the keys do."""
        c, said, seen = self.c, self.rows.said, set()
        say, row = said.say, self.row
        self.put("title", text="[B]%s[/B]" % said.whole(c, row))
        lines = self._wrapped(said.row(c, row)[2], "small", WORDS_WIDE, len(UNDER_Y))
        for k in range(len(UNDER_Y)):
            self.put("under%d" % k, text=lines[k] if k < len(lines) else "")
        x, rows = WORDS_X, self.place == "rows"
        keys = ("OK", say(32869)) if c.opens(row) or not rows else ("‹  ›", say(32877 if c.picture.held else 32875)), (say(32876), say(32893 if rows else 32256))
        for k, (key, does) in enumerate(keys):
            for name, text, air in ("key", key, 10), ("does", does, 40):
                wide = self.across(text, "small")
                self.put("%s%d" % (name, k), text=text)
                self.reach("%s%d" % (name, k), x, wide + 8)
                x += wide + air
        if self.tab == "speakers":
            self.put("number", text="[B]%s[/B]" % said.number(c))
            self.put("whose", text=say(32201))
            seen.add("number")
        return seen

    # ---- the preview
    def _more(self):
        """There is something to do for it: another wish, a part of « Infos de lecture » drawn, a live picture, or there are no more."""
        with self._bell:
            self._asks += 1
            self._bell.notify_all()

    def _work(self):
        while True:
            with self._bell:
                self._bell.wait_for(lambda: self.gone or self._done != self._asks)
                if self.gone:
                    return
                now = self._asks
            try:
                self._preview(*self._wish)
            except Exception as err:  # noqa: BLE001 - the settings go on without this picture
                self._log("the settings' preview: %s: %s" % (type(err).__name__, err))
            with self._bell:
                self._done = now
                self._bell.notify_all()

    def settle(self, most=10.0):
        """Wait until the preview is as it was last asked for, but for a live picture that is still to come: whether it is."""
        with self._bell:
            return self._bell.wait_for(lambda: self._done == self._asks, most)

    def _ask(self, c, tab, row):
        """What the live picture is to be, None where there is none: told once for the same."""
        kind = self.preview.kind(c, tab, row)
        if kind not in ("room", "dome", "window"):
            return None
        s.use_room(*pageshow.room_of(c))
        asked = pageshow.asked(c, tab, row, round(self.preview.scale(c, kind), 5), self.preview.visible(c, kind), self.rows.accent(c))
        return dict(asked, page=self._asked.setdefault(json.dumps(asked, sort_keys=True), "p%d" % (len(self._asked) + 1)))

    def _preview(self, c, tab, row, say):
        """The pieces as they are to be: at once, or once the live picture of the new room is there (_came()). In _work()'s thread alone, but
        for the first one."""
        self.preview.speak(say)
        asked = self._ask(c, tab, row)
        if asked:
            self._page = asked["page"]
            self.live.show(**asked)
        live, there = self._latest, self.live.there
        pieces = self.preview.pieces(c, tab, row, live and live[1:])
        if asked and self._shown and there and (not live or live[0] != asked["page"]) and self._still(pieces) != self._still(self._shown):
            pieces = self._shown  # another room: what is there stays until the new one is
        else:
            kind = self.preview.kind(c, tab, row)
            self._draw(pieces, self.preview.note(c, kind) if there or not asked else say(32883))
        for each in self._beside(tab):
            self.preview.near(each)

    @staticmethod
    def _still(pieces):
        return [each for each in pieces if each[0] != LIVE]

    def _draw(self, pieces, note):
        """All of it at once: by one call to Kodi, or in the set of controls that is not seen, which then is in place of the other."""
        live = self._latest and self._latest[1]
        told = [(live if file == LIVE else file, box, colour, turn) for file, box, colour, turn in pieces[:PIECES]]
        here = self._set * PIECES
        if self._shown and (len(told) != len(self._shown) or sum(self.differs("piece%d" % (here + k), *each) for k, each in enumerate(told)) > 1):
            self._set = 1 - self._set
            here = self._set * PIECES
        self.gather()  # the remote does not wait for it
        for k, (file, box, colour, turn) in enumerate(told):
            self.put("piece%d" % (here + k), file=file, box=box, colour=colour, turn=turn)
        self.give()
        with self.door:
            if self.gone:
                return
            self.put("note", text=note)
            self._shown = pieces
            self.see({each for each in self.tokens if not each.startswith("piece")} | {"piece%d" % (here + k) for k in range(len(told))})

    def _came(self, page, file, box):
        """A live picture, told by the thread that listens to its process; an older one than that asked for is nothing any more."""
        if page == self._page:
            self._latest = page, file, box
            self._more()

    # ---- the remote
    def onAction(self, action):
        code = action.getId()
        with self.door:
            if self.c.picture.held:  # a window is being placed: the arrows are for it
                if code in STEPS:
                    self.c.picture.move(*STEPS[code])
                elif code == SELECT or code in BACK:
                    self.c.picture.held = None
                else:
                    return
                self.update()
                return
            if code in BACK:
                if self.place == "tabs":
                    self.close()
                    return
                self.place, self.item = "tabs", self.tab
                self.update()
                return
            before, was = self.c, (self.tab, self.row)
            if code in (PAGE_UP, PAGE_DOWN, NEXT, PREVIOUS):
                self._turn(1 if code in (PAGE_DOWN, NEXT) else -1)
            elif self.place == "tabs":
                if not self._on_tabs(code):
                    return
            elif not self._on_rows(code):
                return
            self.c.on(self.row)
            self.update(self.place == "rows" and code in (GO_LEFT, GO_RIGHT, SELECT) and self.c is before and was == (self.tab, self.row))

    @staticmethod
    def _beside(tab):
        k = allsettings.TABS.index(tab)
        return allsettings.TABS[max(0, k - 1):k + 2]

    def _turn(self, way):
        k = allsettings.TABS.index(self.tab) + way
        self.tab = self.item = allsettings.TABS[k % len(allsettings.TABS)]

    def _on_tabs(self, code):
        items = self._items()
        if self.item not in items:
            self.item = self.tab
        if code in (GO_UP, GO_DOWN):
            self.item = items[(items.index(self.item) + (1 if code == GO_DOWN else -1)) % len(items)]
            if self.item in allsettings.TABS:
                self.tab = self.item
        elif code == GO_RIGHT or code == SELECT and self.item in allsettings.TABS:
            self.place = "rows"
        elif code == SELECT:
            self.c, self.item = self.opened.copy(), self.tab
            self.rows.speak(self.c)
        else:
            return False
        return True

    def _on_rows(self, code):
        rows = self.c.rows(self.tab)
        at = min(self.at[self.tab], len(rows) - 1)
        if code in (GO_UP, GO_DOWN):  # after the last one is the first
            self.at[self.tab] = (at + (1 if code == GO_DOWN else -1)) % len(rows)
        elif code in (GO_LEFT, GO_RIGHT, SELECT):
            row = rows[at]
            if self.c.opens(row):
                if code == GO_LEFT:
                    return False
                self._open(row)
                return False
            before = self._place_of(row)
            if code == SELECT and self.c.part(row)[0] is self.c.picture and self.c.picture.hold(row.partition(".")[2]):
                self._stay(row, before)
                return True
            self.c.step(row, -1 if code == GO_LEFT else 1)
            self.rows.speak(self.c)
            self._stay(row, before)
        else:
            return False
        return True

    def _open(self, row):
        """Another window of the add-on's, over this one: it reads the settings as they are now."""
        self.write()
        xbmc.executebuiltin("RunScript(service.spatialvision,%s)" % allsettings.RUNS[row])

    def write(self):
        """Keep what was changed so far."""
        now = self.c.settings()
        save(self._addon, self._kept, now)
        self._kept = now

    def finish(self):
        with self._bell:
            self.gone = True
            self._bell.notify_all()
        self.live.close()
        self._worker.join(3)
        self.preview.close()
        self.paints.clear()
        self.over()


def window(addon, media=None, profile=None, tab=""):
    media = media or os.path.join(addon.getAddonInfo("path"), "resources", "media")
    profile = profile or xbmcvfs.translatePath(addon.getAddonInfo("profile"))
    return Page(addon, media, profile, lambda text: xbmc.log("[%s] %s" % (addon.getAddonInfo("id"), text), xbmc.LOGINFO), tab)


def run(addon, tab=""):
    import layoutwindow

    page = window(layoutwindow.fresh() or addon, tab=tab)
    try:
        page.doModal()
        page.write()
    finally:
        page.finish()

