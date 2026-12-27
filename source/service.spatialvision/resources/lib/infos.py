"""« Infos de lecture », the service's side: over the video, on the web page, or both.

What Kodi tells is looked at about once a second (infofacts.py), by a thread of its own and only while someone looks: over the
video, that thread also draws what has changed (infosheet.py). Never two views over the video: the viewer sees to that.
"""

import os
import shutil
import tempfile
import threading
import time

import xbmc
import xbmcgui

import infoboxes
import infofacts
import infosheet
import modules
import quickmenu

FULLSCREEN_VIDEO = 12005
IN_FRONT = "Window.IsActive(fullscreenvideo)"
EACH = 1.0  # seconds between two looks
AGAIN = 2.0  # seconds before the panel is made again, should Kodi have taken it away with a skin
RAISED = 258  # how far up it goes, of 1080 lines, while something else is at the bottom:
BAR = "[Window.IsVisible(seekbar)|Window.IsVisible(videoosd)|[!String.IsEmpty(Window(Home).Property(%s))+String.IsEmpty(Window(Home).Property(%s))]]" % (quickmenu.OPEN, modules.SIDE_OPEN)
# the skin's own bar (paused, after a jump) and buttons, which Kodi opens as each skin says, or our menu, but not the settings at the side
SEEN = 0.5  # seconds between two looks at whether the video is in front


class Panel:
    """Its pictures over the video: the ground, its lines, and what is written, in as many controls as infosheet.boxes().
    `opacity`: the ground's, in %."""

    def __init__(self, media, opacity=90):
        self._sheet, self._media, self._opacity = infosheet.Panel(media), media, opacity
        self.window = xbmcgui.Window(FULLSCREEN_VIDEO)
        k = (self.window.getHeight() or 1080) / 1080.0  # skins lay their windows out at 1080 or 720 lines
        self._controls = {}
        whole = (0, 0, infosheet.WIDE, infosheet.HIGH)
        for name, (x, y, wide, high) in dict({"ground": whole, "lines": whole}, **infosheet.boxes()).items():
            left, top = round((infosheet.LEFT + x) * k), round((infosheet.TOP + y) * k)
            right, foot = round((infosheet.LEFT + x + wide) * k), round((infosheet.TOP + y + high) * k)
            self._controls[name] = xbmcgui.ControlImage(left, top, right - left, foot - top, "")
        self._controls["ground"].setColorDiffuse(self._ground())
        self.window.addControls(list(self._controls.values()))
        self._raise = [("conditional", "effect=slide end=0,%d time=250 tween=cubic easing=out condition=%s" % (-round(RAISED * k), BAR))]
        self._dir = tempfile.mkdtemp(prefix="spatialvision-")
        self._files, self._count, self.gone, self.took = {}, 0, False, []

    def _ground(self):
        return "0x%02XFFFFFF" % round(2.55 * self._opacity)

    def look(self, opacity):
        """Its ground as opaque as that, at once; the words' shadow with the next look."""
        if opacity == self._opacity or self.gone:
            return
        self._opacity = opacity
        try:
            self._controls["ground"].setColorDiffuse(self._ground())
        except RuntimeError:
            self.gone = True  # as in show()

    def draw(self, text, facts):
        """What has changed: its files, for show()."""
        began, files = time.monotonic(), {}
        try:
            for name, data in self._sheet.draw(text, facts, self._opacity).items():
                self._count += 1
                files[name] = os.path.join(self._dir, "%s-%d.png" % (name, self._count))
                with open(files[name], "wb") as file:
                    file.write(data)
        except OSError:
            if not self.gone:
                raise
        if self.gone:  # closed meanwhile: what has just been written goes too
            shutil.rmtree(self._dir, ignore_errors=True)
            return {}
        self.took.append(time.monotonic() - began)
        return files

    def show(self, files):
        if self.gone:
            return
        first = not self._files
        if first:
            files = dict({"ground": os.path.join(self._media, "infos_ground.png"), "lines": os.path.join(self._media, "infos.png")}, **files)
        try:
            if first:
                for control in self._controls.values():
                    control.setAnimations(self._raise)
            for give, path in [(self._controls[name].setImage, path) for name, path in files.items()]:
                give(path, False)  # one right after the other: Kodi takes them all for the same picture of its own
        except RuntimeError:
            self.gone = True  # the skin was reloaded and took them with it
            return
        self._keep(files)

    def _keep(self, files):
        """Those that are on show now; the ones before go."""
        for name, path in files.items():
            kept = self._files.setdefault(name, [])
            kept.append(path)
            if len(kept) > 2 and name not in ("ground", "lines"):  # Kodi may still be loading the last one
                try:
                    os.unlink(kept.pop(0))
                except OSError:
                    pass

    def close(self):
        self.gone = True
        try:
            self.window.removeControls(list(self._controls.values()))
        except RuntimeError:
            pass
        shutil.rmtree(self._dir, ignore_errors=True)


class Own(Panel):
    """Modules of it, each in a box of one of one's own views: [(module, box)], as views.boxes() has them. Their pictures
    (infoboxes.py) are known once the video has told what it is; they stay where they are, whatever comes up over the video.
    `edged`: whether each has a line around it."""

    def __init__(self, media, opacity, modules, edged=True):
        self._sheet, self._opacity = infoboxes.Boxes(media, modules, edged), opacity
        self.window = xbmcgui.Window(FULLSCREEN_VIDEO)
        self._k = (self.window.getHeight() or 1080) / 1080.0
        self._controls, self._at = {}, {}  # and where each is, in the skin's points
        self._dir = tempfile.mkdtemp(prefix="spatialvision-")
        self._files, self._count, self.gone, self.took = {}, 0, False, []

    def look(self, opacity):
        self._opacity = opacity  # with the next look

    def show(self, files):
        if self.gone or not files:
            return
        at = {}
        for name, (x, y, wide, high) in self._sheet.places.items():
            left, top = round(x * self._k), round(y * self._k)
            at[name] = left, top, round((x + wide) * self._k) - left, round((y + high) * self._k) - top
        try:
            new = {name: xbmcgui.ControlImage(*box, "") for name, box in at.items() if name not in self._controls}
            self._controls.update(new)
            if new:
                self.window.addControls(list(new.values()))
            for name, box in at.items():
                if name not in new and box != self._at[name]:
                    self._controls[name].setPosition(*box[:2]), self._controls[name].setWidth(box[2]), self._controls[name].setHeight(box[3])
            for give, path in [(self._controls[name].setImage, path) for name, path in files.items()]:
                give(path, False)
            old = [self._controls.pop(name) for name in [name for name in self._controls if name not in at]]
            if old:
                self.window.removeControls(old)
        except RuntimeError:
            self.gone = True  # as in Panel.show()
            return
        self._at = at
        self._keep(files)


class Infos:
    def __init__(self, media, icon, log):
        self._media, self._icon, self._log = media, icon, log
        self.shown = False  # over the video
        self.own = None  # its modules, [(module, box)], while one of one's own views is what is shown
        self._say, self._language, self._sayer, self._opacity, self._edged = None, "en", None, 90, True
        self._panel, self._text, self._made = None, None, 0.0
        self._over, self._there = 0.0, False
        self._path, self._film, self._held = None, 0, False
        self._sure = 0.0  # from when what goes out is what this video needs, as the player has it
        self._wanted, self._pages = False, ()  # whether anybody looks; the languages the web pages are in
        self._told = None  # what those pages are to have: {language: infofacts.Text.page()}
        self._lock, self._wake, self._thread, self._leave = threading.Lock(), threading.Event(), None, False

    def settings(self, say, language, sayer, opacity=90, edged=True):
        """`say` speaks the add-on's language, `sayer(language)` gives one that speaks another; `opacity`: the ground's, in %; `edged`:
        whether modules in one of one's own views have a line around them."""
        if self._panel and (language != self._language or self.own and edged != self._edged):
            self._close()
        self._say, self._language, self._sayer, self._edged = say, language, sayer, edged
        self._text = infofacts.Text(say, language)
        if opacity != self._opacity:
            self._opacity = opacity
            with self._lock:
                if self._panel:
                    self._panel.look(opacity)
            self._wake.set()

    def want(self, on, playing=True, own=None):
        """Asked for over the video, or away from it. Without a video, why there is nothing to see. `own`: its modules in one of
        one's own views, [(module, box)] as views.boxes() has them, in place of the panel."""
        if on and not playing:
            xbmcgui.Dialog().notification("Spatial Vision", self._say(infofacts.WORDS["nothing"]), self._icon, 6000)
            return
        own = list(own) if on and own else None
        if own != self.own:
            self._close()
        self.shown, self.own = bool(on), own
        if not on:
            self._close()

    def ended(self, remember):
        """The video stopped: away with it, unless the last choice is remembered."""
        if not remember:
            self.shown, self.own = False, None
        self._close()

    @property
    def there(self):
        """Whether it is seen: its first pictures have been given to Kodi."""
        panel = self._panel
        return bool(panel and panel._files)

    def tick(self, player, page):
        """`player`: Kodi's, or None when no video plays; `page`: the web page's process, if any."""
        pages = tuple(page.infos_pages) if page else ()
        path = player.getPlayingFile() if player and (self.shown or pages) else None
        if path and path != self._path:
            self._path, self._film = path, self._film + 1  # each has a number: its name is nobody's business
        self._held, self._sure = bool(player and player.paused), player.sure if player else 0.0
        if self.shown and path and not self._panel:
            at = time.monotonic()
            if at - self._over > SEEN:
                self._over, self._there = at, xbmc.getCondVisibility(IN_FRONT)
            if self._there and at - self._made > AGAIN:
                self._made = at
                with self._lock:
                    self._panel = Own(self._media, self._opacity, self.own, self._edged) if self.own else Panel(self._media, self._opacity)
                self._wake.set()
        elif self._panel and not path:
            self._close()
        elif self._panel and self._panel.gone:
            made = self._made
            self._close()
            self._made = made  # not at once: AGAIN
        wanted = bool(path and (self._panel or pages))
        if pages != self._pages or wanted != self._wanted:
            self._pages, self._wanted = pages, wanted
            self._wake.set()
        if wanted and not self._thread:
            self._thread = threading.Thread(target=self._run, name="spatialvision-infos", daemon=True)
            self._thread.start()
        if page and pages:
            told = self._told if path else None
            page.infos({"state": "ready" if told else "wait" if path else "none", "shown": self.shown, "held": self._held, "told": told or {}})

    def _run(self):
        watch, film, first, slow = None, None, {}, 0.0
        while not self._leave:
            if not self._wanted:
                self._told = None
                self._wake.wait()
                self._wake.clear()
                continue
            began = time.monotonic()
            try:
                if film != self._film:  # what was seen of the last video is not this one's
                    film, watch = self._film, infofacts.Watch()
                facts = watch.add(infofacts.read(infofacts.ask(), began >= self._sure), self._held, began)
                panel, text = self._panel, self._text
                files = panel.draw(text, facts) if panel and not panel.gone else {}
                if files:
                    with self._lock:
                        if panel is self._panel:
                            panel.show(files)
                self._told = {language: infofacts.Text(self._sayer(language), language).page(facts) for language in self._pages} or None
            except Exception as err:  # noqa: BLE001 - the video ended just now; whatever else it is, it goes on with the next look
                if began - slow > 60:
                    slow = began
                    self._log("playback info: %s: %s" % (type(err).__name__, err))
            self._wake.wait(max(0.05, began + EACH - time.monotonic()))
            self._wake.clear()

    def _close(self):
        with self._lock:
            panel, self._panel = self._panel, None
            self._made = 0.0
            if panel:
                panel.close()
                if panel.took:
                    self._log("playback info closed: %d looks, the first drawn in %.0f ms, the others in %.0f ms" % (
                        len(panel.took), 1000 * panel.took[0], 1000 * sum(panel.took[1:]) / max(1, len(panel.took) - 1)))

    def close(self):
        """Kodi stops."""
        self._close()
        self._leave = True
        self._wake.set()
        if self._thread:
            self._thread.join(2)
