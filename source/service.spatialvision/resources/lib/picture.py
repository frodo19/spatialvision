"""The picture's analysis, as the service has it (viewer.py): the HDR heat map and its tools, over the video or
on the web page. It has nothing to do with the sound and its 3D view, but that only one of the two is over the
video at a time: the analysis shown hides the 3D view, which is back as it was once the analysis goes.

Nothing at all is done while the setting « Activer l'analyse » (picture) is off.
"""

import os
import time

import xbmc
import xbmcgui

import capture
import chip
import layer
import modules
import picturefacts
from pictureoverlay import PictureOverlay
from scopes import LAYOUTS, POSITIONS, SIZES, TOOLS, TOOLS_KEPT, VIEWS, places_of, tools_of

FILM_WINDOW = "Window.IsVisible(fullscreenvideo)"
LOOK = 2.0  # seconds between two looks at what the video says of itself
EACH = 0.05  # and at what Dolby Vision says of the picture shown now
SEEN = 0.25  # and at whether the video is in front
FAILED = 4.0  # seconds without a picture after which the analysis leaves the video
AGAIN = 3.0  # seconds until its process is started once more, should it have stopped
# Why there is nothing to see -> what is said: no video, one begun before the copy was asked for, one whose copy
# cannot be had, Dolby Vision 5, the setting off, a box without what it takes.
WHY = {"none": 32501, "restart": 32502, "codec": 32503, "profile": 32504, "missing": 32506, "failed": 32507}


def look_of(addon):
    """How the settings want the windows over the video."""
    def pick(table, key, first=0):
        number = addon.getSettingInt(key)
        return table[number] if 0 <= number < len(table) else table[first]

    view, corner = pick(VIEWS, "picture_view"), pick(POSITIONS, "picture_corner")
    layout, text = pick(LAYOUTS, "picture_display") if view else "inset", addon.getSettingString(TOOLS_KEPT[view])
    tools, grid = tools_of(text) or ([] if view else [TOOLS[0]]), layout == "full" or layout == "inset" and corner == "grid"
    return {"view": view, "layout": layout, "corner": corner,
            "places": places_of(text or " ".join(tools), layout == "inset" and view is not None) if grid else None,
            "size": min(SIZES[-1], max(SIZES[0], addon.getSettingInt("picture_size"))),
            "black": addon.getSettingBool("picture_black"), "opacity": min(100, max(0, addon.getSettingInt("picture_opacity"))),
            "edges": addon.getSettingBool("picture_edges"), "names": addon.getSettingBool("picture_names"),
            "peak": addon.getSettingBool("picture_peak"), "solid": addon.getSettingInt("picture_wide") == 1, "cie": min(3, max(0, addon.getSettingInt("picture_cie"))), "wave": min(3, max(0, addon.getSettingInt("picture_wave"))),
            "tools": tools,  # without a picture, one at least
            "values": min(3, max(0, addon.getSettingInt("picture_curve")))}


def whole(look, view=VIEWS[0]):
    """« Tableau de bord » of the shortcut's menu: that view of the picture and every tool, whatever the settings have."""
    return dict(look, view=view, layout="board", tools=list(TOOLS), places=None)


def owned(look, own):
    """What there is of it in one of one's own views (views.py): `own`, {"view": what the picture's window shows, None without one,
    "boxes": {"window" or a tool: (left, top, wide, high)}, "room": whether the 3D view is in it too}. The settings have the
    rest: grounds, edges, names, colours."""
    return dict(look, view=own["view"], layout="own", tools=[name for name in TOOLS if name in own["boxes"]], places=None, corner="", size=100, room=bool(own.get("room")),
                boxes={name: list(box) for name, box in own["boxes"].items()})


class Analysis:
    def __init__(self, folder, media, icon, log):
        self._media, self._icon, self._log = media, icon, log
        self.available = capture.available()
        self.decoder = capture.Decoder(folder, log)
        self.grabber, self._told_of, self._why_told = None, None, None
        if capture.LIVE and self.available:  # Kodi's own picture, for the processes that measure it (livecapture.py)
            import livecapture
            self.grabber = livecapture.Grabber(log)
            self.grabber.start()
        self.look, self.say, self.language = None, None, "en"
        self._look = None  # as the settings have it: self.look is what is shown
        self.shown = False  # over the video
        self.whole, self.board = False, VIEWS[0]  # with all there is (whole()), asked for by the shortcut's menu, and what of the picture
        self.own = None  # as one of one's own views has it (owned()), while that is shown
        self._crowds = None  # crowds, once it is known
        self.room_before = False  # whether the 3D view was there when it came
        self.overlay = None
        self.began = None  # when the video started, None if it was there before this add-on
        self.film, self._path = 0, None  # each video has a number: its name is nobody's business
        self.facts, self._codec, self._decoder, self._looked, self._each = None, "", "", 0.0, 0.0
        self._stated, self._over, self._there = picturefacts.Stated(), 0.0, False
        self._closed = 0.0
        self._plain = 0  # times its process stopped before a first picture: started again, it does without gpu.py, then filters.py
        self.chip = chip.Chip(log)  # draws the heat map over the whole video itself, where the next one cannot
        self.layer = layer.Layer(log)  # draws that and « Couleurs étendues », each point by its own light
        self.loan, self._refused = None, {}  # while one does; for each view and each of them, the video it could not go on with
        self._later = False  # whether « Couleurs étendues » is drawn from the copy until the video goes on (layer.py)
        self.lights = None  # what Dolby Vision's second layer adds to the copy of the picture (secondlayer.Lights), once one has it

    def settings(self, look, say, language, board=VIEWS[0]):
        """As the settings have it now. The windows are made again if theirs changed. `board`: the dashboard's view."""
        self.say, self.language, self.board = say, language, board
        self.decoder.want(self.available)
        was, self._look = self._look, look
        if was and dict(was, values=0) != dict(look, values=0):
            self.whole = False  # what the settings now have is to be seen
        self._as_asked()

    def _as_asked(self):
        was, self.look = self.look, owned(self._look, self.own) if self.own else whole(self._look, self.board) if self.whole else self._look
        if was and dict(was, values=0) != dict(self.look, values=0):  # that one is told to the windows as they are
            self._close(self.loan if self._goes_on(was) else None)

    def _goes_on(self, was):
        """Whether what the chip draws over the whole video stays for the windows that come next: as it is, or it draws the other instead."""
        look = self.look
        if all(was[each] == look[each] for each in ("view", "layout", "solid")) and was.get("boxes", {}).get("window") == look.get("boxes", {}).get("window") \
                and was.get("room") == look.get("room"):
            return True
        return bool(self.loan and self.loan.on and self.loan.lender is self.layer and was["layout"] == look["layout"] == "full" and look["view"] in ("heat", "wide")
                    and self._refused.get((look["view"], self.layer)) != self.film and self.layer.turn(self._drawn(look)))

    @staticmethod
    def _drawn(look):
        return layer.HEAT if look["view"] == "heat" else layer.SOLID if look["solid"] else layer.REAL

    @property
    def module(self):
        """What it shows, as the shortcut's menu has it; "own" in one of one's own views."""
        return "own" if self.own else "board" if self.whole else modules.named(self.look["view"])

    @property
    def there(self):
        """Whether its windows are seen: they have had a first picture."""
        return bool(self.overlay and self.overlay.sets)

    @property
    def crowds(self):
        """Whether Kodi has the picture itself to load beside the 3D view, in one of one's own views with both: then they are both to be
        smaller. Not where the video chip draws it (layer.py). None while that is not known yet."""
        return self._crowds if self.own and self.look["room"] and self.look["view"] else False

    def state(self, playing):
        """"ready", or why there is nothing to see (WHY)."""
        if not self.available:
            return "missing"
        if not playing or not self.facts:
            return "none"
        why = picturefacts.why_not(self.facts, self._codec, self._decoder)
        return why or ("ready" if not capture.told_to(self._codec) or self.decoder.ready(self.began) else "restart")

    def want(self, on, room, playing, everything=False, own=None):
        """Asked for over the video, or away from it; `room`: whether the 3D view is there now; `everything`: whether
        with all there is. Gives back whether the 3D view is to be there from now on. `own`: as one of one's own views has it
        (owned()): then the 3D view stays as it is, for that view may have it too; away, if nothing in it is of the picture;
        with the next video, if none plays."""
        if on and own is not None:
            self._know(playing)
            state = self.state(playing) if own["boxes"] else "ready"
            if state == "none":
                self.keep(own)
                return room
            if state != "ready" or not own["boxes"]:
                if state != "ready":
                    self.tell_why(state)
                self.want(False, room, playing)
                return room
            self._shown_as(own)
            return room
        if on:
            self._know(playing)
            state = self.state(playing)
            if state != "ready":  # what is there stays
                self.tell_why(state)
                return room
            self.own = None
            if not self.shown:
                self.shown, self.room_before = True, room
            self.whole = everything
            self._as_asked()
            return False
        self.own = None
        if not self.shown:
            return room
        self.shown = self.whole = False
        self._close()
        self._as_asked()
        return room or self.room_before

    def keep(self, own):
        """As one of one's own views has it, with the next video, or once this one tells what it is: as far as it allows it, and
        without a word if it does not."""
        if own["boxes"]:
            self._shown_as(own)

    def _shown_as(self, own):
        self.shown, self.room_before, self.whole, self.own, self._crowds = True, False, False, own, None
        self._as_asked()

    def ended(self, remember):
        """The video stopped: away with it, unless the last choice is remembered."""
        if not remember:
            self.shown = self.room_before = self.whole = False
            self.own = None
        self._close()
        if self._look:
            self._as_asked()

    def tell_why(self, state):
        xbmcgui.Dialog().notification("Spatial Vision", self.say(WHY[state]), self._icon, 6000)
        self._log("picture analysis not shown: %s" % state)

    def _know(self, playing):
        """What plays, and what it says of itself: looked at now and then."""
        if not playing:
            self.facts, self._path, self.began = None, None, None
            return
        at = time.monotonic()
        path = playing.getPlayingFile()
        if path != self._path:
            self._path, self.facts, self._looked, self._stated = path, None, 0.0, picturefacts.Stated()
            self.film += 1
            self._crowds = None
            self._plain = 0  # what went wrong with the last one may not with this
        if at - self._looked > (LOOK if self.facts else 0.2):
            self._looked = at
            self._codec = xbmc.getInfoLabel("VideoPlayer.VideoCodec")
            if self._codec:  # else Kodi is still opening it
                self._decoder = xbmc.getInfoLabel("Player.Process(videodecoder)")
                self.facts = picturefacts.read(xbmc.getInfoLabel)
                if capture.LIVE and path != self._told_of:  # once for each film: what a box says of itself is to be seen in the log
                    self._told_of = path
                    self._log("picture analysis (Kodi's own picture): facts=%s cb1=%s" % (self.facts, picturefacts.cb1(xbmc.getInfoLabel)))

    def timed(self):
        """Whether the windows over the video have something to show at its moment: tick() is then wanted every EACH seconds."""
        return bool(self.overlay and self.facts and "dovi" in self.facts and self._stating)

    @property
    def _stating(self):
        """Whether one of the tools over the video has what Dolby Vision says of each picture."""
        return not {"facts", "time"}.isdisjoint(self.look["tools"])

    def tick(self, player, page):
        """`player`: Kodi's, or None when no video plays; `page`: the web page's process, if any."""
        watched = bool(page and page.picture_pages)
        if not (self.shown or watched):
            self._close()
            if page:
                state = self.state(None)
                page.picture({"state": "wait" if state == "none" and player else state, "shown": False})
            if not player:
                self._know(None)
            return
        self._know(player)
        state, held = self.state(player), bool(player and player.paused)
        if state not in ("ready", "none"):
            self._crowds = False
        at = time.monotonic()
        facts = self.facts
        if facts and "dovi" in facts and (watched or self._stating):
            if at - self._each > EACH:
                self._each = at
                self._stated.look(picturefacts.of_now(xbmc.getInfoLabel), at, held)
            facts = self._stated.within(facts, at, held)
        if self.shown and state == "ready" and self._over_film(at):
            self._draw(facts, held, at)
        elif (self.overlay or self.loan) and state != "ready":
            self._close()
            if state in WHY and state != "none" and self._why_told != self.film:  # it began, then the video said what it is: say why it is gone
                self._why_told = self.film
                self.tell_why(state)
        elif self.overlay:
            self.overlay.counted(None)  # away from the film's window, there is none
            self.overlay.drawn(False)
        if page:
            page.picture({"state": state, "shown": self.shown, "facts": facts, "film": self.film, "held": held,
                          "fine": bool(facts) and capture.size_of(self._codec, facts.get("points")) == capture.SHARP,
                          "kept": facts and capture.kept(self._codec, facts.get("points"))})
            if self.lights:
                page.lights(self.lights.number, self.lights.scenes)

    def layered(self, page):
        """Whether it is wanted what Dolby Vision's second layer adds: the copy has the first one only."""
        return bool(self.facts and self.facts.get("dovi", {}).get("whole") and self.facts["curve"] == "pq"
                    and (self.shown and (self.overlay or self._there) or page and page.picture_pages and page.picture_light))

    def follow(self, *film):
        """What plays, as secondlayer.Lights.follow() takes it, as long as that is wanted."""
        if self.lights is None:
            import secondlayer

            self.lights = secondlayer.Lights(self._log)
        self.lights.follow(*film)

    def leave(self):
        if self.lights:
            self.lights.stop()

    def _over_film(self, at):
        """Whether the video is in front: looked at now and then, for Kodi tells it between two of its frames only."""
        if at - self._over > SEEN:
            self._over, self._there = at, xbmc.getCondVisibility(FILM_WINDOW)
        return self._there

    def _draw(self, facts, held, at):
        if self.overlay and self.overlay.key != PictureOverlay.key_of(self.look, facts):
            self._close()  # another kind of video
        if self.overlay and self.overlay.gone:
            self._plain += not self.overlay.sets
            self._close(self.loan)
            self._closed = at
        if self.loan and self.loan.lost:
            self._refused[self.look["view"], self.loan.lender] = self.film
            self._close()  # by the other, or from the copy, from now on
        self.layer.whole, self.layer.held, self.layer.lights = facts.get("dovi", {}).get("whole", False), held, self.lights
        self.layer.tell()
        if self.overlay and self.crowds is None:  # another film: who is to draw it is known anew
            if self.loan and not self.layer.whole:
                self._crowds = False
            else:
                self._close()
        if self.overlay and self._later and not held:
            if self.loan and self.layer.picture:  # the same picture is behind these windows now: they give way to those that belong to it
                self._close(self.loan)
            elif not self.loan and self._lent(facts) is False:
                self._later = False
        if self.overlay is None:
            if at - self._closed < AGAIN:
                return
            if self.loan is None and self._lent(facts) is None:
                return  # the display is still changing over to this video
            self._crowds = not self.loan
            self._later = not self.loan and held and self.look["view"] == "wide" and self.look["layout"] == "full" and self.layer.whole
            time_left = picturefacts.leaves_time(facts, xbmc.getInfoLabel("Player.Process(videofps)") or "")
            colours = capture.colours_of(self._codec, facts.get("points")) if time_left else None
            copy = capture.SMALL if self.crowds else capture.size_of(self._codec, facts.get("points"))
            self.overlay = PictureOverlay(self._media, self.look, facts, self.say, self.language, self._log, self._plain, lent=bool(self.loan),
                                          copy=copy, colours=colours)
            self._made = at
        self.overlay.tell(facts, self.film, held, self.lights, self.look["values"])
        self.overlay.counted(self.layer.picture if self.look["view"] == "wide" else None, self.layer.wide)
        self.overlay.drawn(bool(self.layer.picture))
        if self.overlay.failed and not self.overlay.sets and at - self._made > FAILED:
            self._log("picture analysis: no picture can be read: %s" % self.overlay.failed)
            self._close()
            self.shown = False
            self.tell_why("failed")

    def _lent(self, facts):
        """Has the video chip draw the picture, if it may; None if that is not known yet."""
        if capture.LIVE:  # no video chip to lend: the picture is drawn from the copy
            return False
        view, kind = self.look["view"], self.chip.kind(facts["curve"], "dovi" in facts)
        own = self.look["layout"] == "own" and view and self.look["room"]
        if self.look["layout"] != "full" and not own or own and self.layer.whole:  # with the 3D view, an upper layer is too much for the box
            return False
        self.layer.what, self.layer.box = self._drawn(self.look), self._window(facts) if own else None
        for lender in {"heat": (self.layer, self.chip)[: 1 if own else 2], "wide": (self.layer,)}.get(view, ()):
            ready = self._refused.get((view, lender)) != self.film and lender.ready(kind, self.film, self.began)
            if ready:
                self.loan = chip.Loan(lender, kind, lambda: xbmc.getCondVisibility(FILM_WINDOW), self._log)
            if ready or ready is None:
                return ready
        return False

    def _window(self, facts):
        """Where the picture itself is in one of one's own views, in points of a display of 3840 x 2160: a point more on each side than
        the window leaves free, for the video not to be seen between the two."""
        import math

        import scopes

        look = self.look
        found = scopes.arrangement(look["view"], "own", "", 100, look["tools"], "dovi" in facts, None, look["names"], look["boxes"], look["cie"])
        x, y, wide, high = next(box for name, box, _ in found if name == "picture")
        left, top, right, bottom = math.floor(2 * x) - 1, math.floor(2 * y) - 1, math.ceil(2 * (x + wide)) + 1, math.ceil(2 * (y + high)) + 1
        return left - left % 2, top - top % 2, right - left + left % 2, bottom - top + top % 2

    def _close(self, kept=None):
        """`kept`: the chip goes on, for the windows that come next."""
        if self.loan and not kept:
            self.loan.close()
            self.loan = None
        if self.overlay:
            self.overlay.close()
            self.overlay = None

    def close(self):
        """Kodi stops: the decoder's setting is put back."""
        self._close()
        self.leave()
        self.layer.wait()
        self.decoder.want(False)
        if self.grabber:
            self.grabber.end()


def icon(addon):
    return os.path.join(addon.getAddonInfo("path"), "resources", "icon.png")