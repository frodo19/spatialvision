"""Follow Kodi's playback and keep the overlay in step with it."""

import collections
import io
import json
import os
import threading
import time

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

import colours
from bluray import Disc, Leads, find_disc
from channels import Memory, Survey, around, decide, guess
from clock import DiscClock, FilmClock
from container import open_container
from engine import CODECS as DECODED, ENGINE_DIR
from feeder import Feeder, candidates
from heat import palette as heat_palette
from heatoverlay import HeatOverlay
from overlay import Overlay
from panel import View
from scene import (
    FRAMES, LOUDNESS_MADE, ROOMS, SEAT_KINDS, STANDS, Layout, Scene, room_told, set_ball_colours, set_speaker_colours,
    room_tall, use_room,
)
from tap import Tap
from web import Web, player_wish
from words import LANGUAGES, Menu, sayer
from worker import RemoteFeeder, drop_spares, spare

ADDON_ID = "service.spatialvision"
# A draw ends just after one of Kodi's GUI frames, the only moment it lets
# add-ons in. Waiting less than a frame from there meets the very next one.
TICK = 0.02
RUN_UP = 0.8  # seconds decoded before the moment at which the film is paused
SHORT_RUN_UP = 0.3  # and before any other, as a pause may come at once
TRIAL = 3.0  # seconds of a track without objects before the next is tried
FORMATS = ("Dolby Atmos", "DTS:X", "Auro-3D")  # those in which sound comes from above, too
# What the engine calls a format -> its logo_*.png; any other is written out.
LOGOS = {
    "Dolby Atmos": "dolby_atmos", "DTS:X": "dts_x", "Auro-3D": "auro_3d",
    "Dolby TrueHD": "dolby_truehd", "Dolby Digital Plus": "dolby_digital_plus",
    "Dolby Digital": "dolby_digital", "DTS-HD MA": "dts_hd_ma", "DTS-HD HRA": "dts_hd_hra", "DTS": "dts",
}
LOOK = 0.5  # seconds between two looks at what a Blu-ray plays
DISC_TICK = 0.1  # seconds between two looks at the time it tells, while nothing is shown
IDLE_TICK = 0.1  # and at whether a film starts: what is streamed has to be met at once
LISTEN = 1.0  # seconds between two looks at which audio track is listened to
AGAIN = 2.0  # seconds between two tries to go on after a part of a streamed film was missed
STREAMED = ("http://", "https://", "plugin://")
GONE = 2.0  # seconds without an answer after which nothing is on any more
GUESS_AFTER = 0.2  # seconds of sound it takes to see which objects there are, and where
COUNT_EVERY = 0.2  # seconds between two looks at how many objects are seen, for the title
LENGTH_EVERY = 5.0  # and at how long the video is, for the web page's play bar
COMING_UP = 1.5  # seconds it takes the balls to come up, one after the other
SURVEY_AFTER = 1.0  # seconds the room is there before the rest of the film is looked at
# Hidden by hand, the room's film stays open for so long, with a process ready to decode it: shown again
# meanwhile, it is there as after a seek. Nothing is decoded meanwhile; the process waits, idle.
KEEP = 30.0
# Seconds after a start of the decoding from which on another process waits beside it, Python started and
# the engine open, if the box has the memory: a seek or another track then takes half a second less.
# Idle, it takes no time.
SPARE_AFTER = 2.0
# Where that cannot be done, as with streamed films, moments are kept of what is played.
MOMENT_EVERY = 3.0  # seconds
MOMENTS = (6, 96)  # the fixed channels are told anew from so many, then from twice as many, up to
# In one scene an object may well rest at a place above, and all channels may be elsewhere, though
# most films have them: it takes so many moments to believe that.
MANY = 48
# The film's window is laid out when it first comes up. Before, it tells a size of its own: after
# a start of Kodi the first film had a small room, somewhere in the middle.
FILM_WINDOW = "Window.IsVisible(fullscreenvideo)"
NO_ENGINE = "no-engine"  # an empty file in the add-on's data: that this Kodi has no engine was said
CORNERS = ("bottomright", "bottomleft", "topright", "topleft")  # 4, the whole screen up to 0.22: the first
CUBES = ("glass", "solid", "heights")  # the last: glass if the film is in one of these formats
FLAT_HEAT = ("sheet", "balls")  # what the heat map of a film without objects is
OBJECT_HEAT = ("fog", "dots")  # and of one with
HEAT_COLOURS = colours.PALETTES  # of any of them: two made, or one's own
MARKS = ("none", "moving", "all")  # which of the objects have a line to the floor
# How many objects there are, in Kodi's language: none, one, several. In English until Kodi has
# started once more, as it only reads an add-on's new texts then.
COUNTS = ((32024, "0 Objects"), (32025, "1 Object"), (32026, "%d Objects"))
HEIGHTS = ("atmos", "_x")  # in what Kodi calls their codecs, as "truehd_atmos" or "dtshd_ma_x"
# What those begin with -> what Matroska calls them.
CODECS = {"truehd": "A_TRUEHD", "eac3": "A_EAC3", "ac3": "A_AC3", "dts": "A_DTS", "dca": "A_DTS"}

_Track = collections.namedtuple("_Track", "number codec language")  # of a streamed film


def log(text, level=xbmc.LOGINFO):
    xbmc.log("[%s] %s" % (ADDON_ID, text), level)


def _ask_restart(language):
    """« Language » was changed: Kodi's settings dialog speaks it from its next start (words.Menu). Asked in
    that language, aside, so that the service goes on meanwhile."""
    say = sayer(xbmcaddon.Addon(ADDON_ID), language)

    def ask():
        if xbmcgui.Dialog().yesno("Spatial Vision", say(32437), nolabel=say(32439), yeslabel=say(32438)):
            log("Kodi restarted for the settings menu in %s" % language)
            xbmc.executebuiltin("RestartApp")

    threading.Thread(target=ask, name="spatialvision-language", daemon=True).start()


class _VfsFile(io.RawIOBase):
    """A Kodi VFS file (smb://, nfs://...) as a Python one."""

    def __init__(self, path):
        self._file = xbmcvfs.File(path)
        if self._file.size() <= 0:
            raise OSError("cannot open the file a second time")

    def readable(self):
        return True

    def seekable(self):
        return True

    def readinto(self, buffer):
        data = self._file.readBytes(len(buffer))
        buffer[: len(data)] = data
        return len(data)

    def seek(self, offset, whence=0):
        self._file.seek(offset, whence)
        return self._file.tell()

    def tell(self):
        return self._file.tell()

    def close(self):
        if not self.closed:
            self._file.close()
        super().close()


def open_media(path):
    if path.startswith("/"):
        return open(path, "rb", buffering=1 << 17)
    return io.BufferedReader(_VfsFile(path), 1 << 18)


class Settings:
    def __init__(self):
        addon = xbmcaddon.Addon(ADDON_ID)

        def pick(table, key):  # a value kept by an older version may be past the choices of this one
            return table[min(max(0, addon.getSettingInt(key)), len(table) - 1)]

        self.remember = addon.getSettingBool("remember")  # the room shown or not from one video to the next
        self.prefer_truehd = addon.getSettingBool("prefer_truehd")
        self.streams = addon.getSettingBool("streamed")
        corner = addon.getSettingInt("corner")
        self.corner = CORNERS[corner] if 0 <= corner < len(CORNERS) else CORNERS[0]
        # The listener's room, as its own window keeps it (layoutwindow.py).
        self.layout = Layout.of(addon)
        self.seat_kind = pick(SEAT_KINDS, "seat")
        self.room = pick(ROOMS, "room")  # how the room is drawn (« Hauteur »)
        self.frame = pick(FRAMES, "room_frame")  # and its walls: through the speakers, against them or around them (« Position »)
        self.tall = room_tall(self.layout.pairs)  # its ceiling higher, with « Height alignée » (scene.room_tall())
        self.rounded = addon.getSettingBool("rounded")
        self.size = addon.getSettingInt("size")
        self.cubes = pick(CUBES, "cubes")
        self.opacity = addon.getSettingInt("opacity") / 100.0
        self.room_opacity = min(100, max(0, addon.getSettingInt("room_opacity"))) / 100.0  # the room's own
        self.studio_opacity = min(100, max(0, addon.getSettingInt("studio_opacity"))) / 100.0  # its lines' (« Opacité du studio »)
        self.logo_opacity = min(100, max(0, addon.getSettingInt("logo_opacity"))) / 100.0  # of the format's logo
        self.channels_opacity = min(100, max(0, addon.getSettingInt("channels_opacity"))) / 100.0  # of "7.1.4" beside it
        self.logo_inside = addon.getSettingBool("logo_inside")  # the logo and channels on the picture surface
        self.edge = addon.getSettingBool("room_edge")  # the room against the screen's side (« Contre le bord »)
        self.seat =max(1, addon.getSettingInt("seat_opacity")) / 100.0  # hidden by the seat "none" only
        # The picture surface on the front wall: how opaque, 0 when hidden.
        self.screen = max(1, addon.getSettingInt("screen_opacity")) / 100.0 if addon.getSettingBool("screen") else 0.0
        self.lines = addon.getSettingBool("speaker_lines")
        self.wave = addon.getSettingBool("sub_wave")  # « Onde des caissons »
        self.stands = pick(STANDS, "speaker_stands")  # « Pieds des enceintes », in the high room
        self.object_lines = pick(MARKS, "object_marks")
        # The objects' colours from ear height to the ceiling, and those of the heat map (colourwindow.py).
        self.balls = colours.ball_rgbs(*colours.ball_setting(addon.getSettingString("ball_colours")))
        self.loudness = colours.loudness(*colours.speaker_setting(addon.getSettingString("speaker_colours")),
                                         stops=LOUDNESS_MADE)  # the speakers' colours as they light up
        self.only_objects = addon.getSettingBool("only_objects")
        self.logo = addon.getSettingBool("logo")
        self.channels = addon.getSettingBool("channels")  # « Disposition des canaux »: "5.1" beside the logo
        self.count = addon.getSettingBool("count")  # the web page's only: the TV never shows the number
        self.heat = addon.getSettingBool("heatmap")
        self.flat_heat = pick(FLAT_HEAT, "heat_flat")
        self.object_heat = pick(OBJECT_HEAT, "heat_objects")
        colours_at = addon.getSettingInt("heat_colours")  # the weather map at first
        self.heat_colours = HEAT_COLOURS[colours_at] if 0 <= colours_at < len(HEAT_COLOURS) else "weather"
        self.heat_custom = colours.numbers(addon.getSettingString("heat_custom"), 2, 4, colours.HEAT_FIRST)
        # The heat maps show the sound as the listener's speakers play it, or the original mix. A change of
        # either, or of the speakers, restarts the room as any setting does (_restarting).
        self.heat_room = None if addon.getSettingBool("heat_original") else self.layout.kept()
        self.offset = addon.getSettingInt("offset_ms") / 1000.0
        self.web = addon.getSettingBool("web")  # the page for a tablet, a phone or a PC
        self.web_port = addon.getSettingInt("web_port")
        # "0 Objects", "1 Object", "%d Objects" in each language: the page speaks its own (app.js)
        self.counts = {language: [sayer(addon, language)(number) or english for number, english in COUNTS]
                       for language in LANGUAGES}
        self.media = os.path.join(
            xbmcvfs.translatePath(addon.getAddonInfo("path")), "resources", "media"
        )


# Those that only change how the room looks: the film's sound, already followed, goes on; the room on the
# TV alone is made again.
LOOKS = frozenset((
    "corner", "seat_kind", "room", "frame", "rounded", "size", "cubes", "opacity", "room_opacity", "studio_opacity", "logo_opacity", "channels_opacity", "edge", "logo_inside", "seat", "screen",
    "lines", "wave", "stands",
    "object_lines",
    "balls", "loudness", "only_objects", "logo", "channels", "count", "heat", "flat_heat", "object_heat", "heat_colours",
    "heat_custom", "heat_room",
))


def _restarting(settings):
    """Those of the settings that restart the room when one changes: all but whether to remember the
    last choice, which only counts when a video ends. As read, before the viewer changes any."""
    return dict(vars(settings), remember=None)


def _has_objects(feeder):
    return feeder.has_objects or any(name in feeder.label for name in FORMATS)


class _Monitor(xbmc.Monitor):
    def __init__(self):
        super().__init__()
        self.changed = False
        self.toggled = False

    def onSettingsChanged(self):
        self.changed = True

    def onNotification(self, sender, method, data):
        if sender == ADDON_ID and method == "Other.toggle":  # from default.py
            self.toggled = True


class _Player(xbmc.Player):
    """Kodi signals a pause at once; its time only shows it a third of a second later."""

    def __init__(self):
        super().__init__()
        self.paused = False
        # A video was stopped or came to its end: the next one starts without the room, unless the
        # settings say to remember the last choice.
        self.ended = False

    def onPlayBackStopped(self):
        self.ended = True

    def onPlayBackEnded(self):
        self.ended = True

    def onPlayBackError(self):
        self.ended = True

    def onPlayBackPaused(self):
        self.paused = True

    def onPlayBackResumed(self):
        self.paused = False

    def onPlayBackSpeedChanged(self, speed):
        self.paused = speed == 0

    def onAVStarted(self):
        self.paused = False


class Count:
    """How many objects to say there are: faint ones come and go several times a second.

    That is the middle of the last looks, once it has been another one twice in a row.
    """

    def __init__(self):
        self.began, self.looked = time.monotonic(), 0.0
        self.said, self._other = None, 0
        self._last = collections.deque(maxlen=5)

    def due(self, at):
        return at - self.looked >= COUNT_EVERY or self._none_yet(at)

    def _none_yet(self, at):
        return not self.said and at - self.began < COMING_UP

    def look(self, at, count):
        self.looked = at
        if count and self._none_yet(at):
            self.said = None
            self._last.clear()
        self._last.append(count)
        middle = sorted(self._last)[len(self._last) // 2]
        self._other = self._other + 1 if middle != self.said else 0
        if self.said is None or self._other >= 2:
            self.said, self._other = middle, 0


class Viewer:
    def __init__(self):
        self.monitor = _Monitor()
        self.player = _Player()
        self.menu = Menu(xbmcaddon.Addon(ADDON_ID), log)  # Kodi's settings dialog in « Language »
        self.settings = Settings()
        self.read = _restarting(self.settings)  # to tell, when Kodi says they changed, whether one of those did
        # Nothing on the TV until it is asked for, by the key, Kodi's menus or the web page, and again
        # after each video unless the last choice is remembered: whoever installs the add-on sees the
        # room only when they want it. Each start of Kodi begins without it, remembered or not.
        self.shown = False
        self.wanted_at = self.opened_at = time.monotonic()  # when it was last asked for, and the film noticed
        self.hidden_at = None  # when it was hidden by hand, while its film stays open (KEEP)
        self.disc = None  # the Blu-ray being played
        self.tap = None  # on what Kodi downloads of a streamed film
        self.memory = Memory(
            xbmcvfs.translatePath(xbmcaddon.Addon(ADDON_ID).getAddonInfo("profile"))
        )
        self.page = None  # the web page's process, for a tablet, a phone or a PC
        self._forget()
        self._serve()

    def _serve(self):
        """Start the web page's process, or stop it, as the settings say."""
        wanted = self.settings.web and self.settings.web_port
        if self.page and (not wanted or self.page.port != self.settings.web_port or self.page.due_again()):
            self.page.close()
            self.page = None
        if wanted and not self.page:
            try:
                self.page = Web(self.settings.web_port, log)
            except OSError as err:
                log("the web page cannot start: %s" % err, xbmc.LOGERROR)
                self.settings.web = False  # until the settings change

    def _no_engine(self):
        """This Kodi cannot show the room: said in a window the first time only, then in the log alone."""
        log("this Kodi does not have the audio engine the 3D view needs", xbmc.LOGERROR)
        if self.page:
            self.page.close()
            self.page = None
        told = os.path.join(xbmcvfs.translatePath(xbmcaddon.Addon(ADDON_ID).getAddonInfo("profile")), NO_ENGINE)
        if os.path.exists(told):
            return
        try:
            os.makedirs(os.path.dirname(told), exist_ok=True)
            open(told, "w").close()
        except OSError as err:
            log("it will be said again at the next start: %s" % err)
        xbmcgui.Dialog().ok("Spatial Vision", sayer(xbmcaddon.Addon(ADDON_ID))(32453))

    @staticmethod
    def _forget_no_engine():
        """The engine is there: if it goes one day, that is said again."""
        try:
            os.remove(os.path.join(xbmcvfs.translatePath(xbmcaddon.Addon(ADDON_ID).getAddonInfo("profile")), NO_ENGINE))
        except OSError:
            pass  # as nearly always: it was never said

    def _forget(self):
        """Nothing is playing, or nothing is wanted."""
        self.path = None
        self.film_tracks = []  # all audio tracks of the open file
        self.listened, self.asked = 0, 0.0  # which of them is listened to, and when Kodi last told
        self.tracks = []  # those worth showing, best candidate first
        self.choice = 0  # the track shown
        self.trying = 0  # the last one tried, or being tried, for objects
        self.settled = False  # there is no track left to try
        self.objects = False  # whether the one shown has had any
        self.feeder = None
        self.scout = None  # tries a track behind the one shown
        self.overlay = None
        self.parked = None  # the room hidden by hand a moment ago, its controls kept, if it can be
        self.channels = None  # the fixed ones of an Atmos track, {place: object or None}
        self.survey = None  # finds them
        self.survey_at = None  # when it may start, None when there is no need
        self.likely = None  # the channels of the track shown before, in another language
        self.moments, self.enough = None, 0  # kept instead, and how many it takes next
        self.moment_at = 0.0  # when the last one was kept
        self.heights = None  # whether the film has Atmos or DTS:X, once Kodi was asked
        self.title = ""  # the film's, for the web page
        self.length, self.length_at = 0.0, 0.0  # how long the video is, for its play bar, and when last asked
        self.said = ("", "")  # what the room's title says: (its logo or "", the words)
        self.counting = False  # whether those words say how many objects are seen
        self.scene = Scene(None, self.settings.layout)
        self.count = Count()
        self.clock = FilmClock()
        self.now_at = 0.0  # when the film's time was read last, on this computer's monotonic clock
        self.leads = None  # of the time told, for a Blu-ray

    def stop(self):
        self.hidden_at = None  # nothing is kept any more
        for feeder in (self.feeder, self.scout):
            if feeder:
                feeder.close()
        self._drop_survey()
        drop_spares()
        if self.leads:
            self.leads.close()
        if self.overlay:
            self._close_overlay()
        self._drop_parked()
        if self.page:
            self.page.idle()
        self._forget()

    def _close_overlay(self):
        self.overlay.close()
        log(self.overlay.report())
        self.overlay = None

    def _park_or_close(self, kept):
        """Off the TV: for a while, the room keeps its controls if it can, to come again at once.
        A heat map cannot, nor a room just made."""
        if kept and hasattr(self.overlay, "park") and self.overlay.park():
            log(self.overlay.report())
            self.parked, self.overlay = self.overlay, None
        else:
            self._close_overlay()

    def _drop_parked(self):
        if getattr(self, "parked", None):
            self.parked.close()
            self.parked = None

    def _want(self, shown):
        """The room asked for on the TV, or off it, by hand or from the web page."""
        self.shown = shown
        self.wanted_at = time.monotonic()
        self.hidden_at = None if shown else self.wanted_at

    def _drop_survey(self):
        if self.survey:
            self.survey.close()
        self.survey = self.survey_at = self.moments = None

    def run(self):
        if not os.path.exists(ENGINE_DIR + "/omniphony-helper"):
            self._no_engine()
            return
        self._forget_no_engine()
        try:
            while not self.monitor.waitForAbort(
                TICK if self.feeder else DISC_TICK if self.disc else IDLE_TICK
            ):
                try:
                    self._tick()
                except RuntimeError as err:
                    # The player calls throw this when playback ends under them.
                    log("playback ended: %s" % err)
                    self.stop()
        finally:
            self.stop()
            if self.tap:
                self.tap.close()
            if self.page:
                self.page.close()

    def _follow_stream(self):
        """Be there when Kodi starts to download a film: it soon is half a minute ahead."""
        path = None
        if self.settings.streams and self.player.isPlaying() and not self.player.isPlayingAudio():
            path = self.player.getPlayingFile()
            path = path if path.startswith(STREAMED) else None
        if self.tap and self.tap.path != path:
            self.stop()
            self.tap.close()
            self.tap = None
        if path and not self.tap:
            size = self._ask("Settings.GetSettingValue", setting="filecache.memorysize").get("value")
            self.tap = Tap(path, (size or 20) << 20, log, lambda: open_media(path))
        if self.tap and not self.feeder:
            self.tap.poll(self.player.getTime() if self.player.isPlayingVideo() else None)

    def _tick(self):
        if self.player.ended:
            self.player.ended = False
            self.hidden_at = None  # the next video is another film
            if self.shown and not self.settings.remember:
                self.shown = False
                log("room hidden: the video stopped")
        if self.monitor.toggled:  # the add-on run, by a key or from Kodi's menus
            self.monitor.toggled = False
            self._want(not self.shown)
            log("room %s by hand" % ("shown" if self.shown else "hidden"))
        if self.monitor.changed:
            self.monitor.changed = False
            self.menu.look(xbmcaddon.Addon(ADDON_ID), log, _ask_restart)
            self.settings = Settings()
            self._drop_parked()  # made with the settings before
            read = _restarting(self.settings)
            changed = {name for name in read if read[name] != self.read.get(name)}
            if changed - LOOKS:  # else the room goes on as it is, without a blink
                self.stop()
            elif changed and self.overlay:
                self._close_overlay()  # _show makes it again at once, as the settings now want it
            self.read = read
        self._serve()
        if self.page:
            self.page.poll()  # how many pages are open, what to log, and what they ask for
            for wish in self.page.wishes:
                if wish != self.shown:
                    self._want(wish)
                    log("room %s from the web page" % ("shown on the TV" if wish else "taken off the TV"))
            self.page.wishes = []
            for wish in self.page.player_wishes:
                self._play(wish)
            self.page.player_wishes = []
            self.page.tv(self.shown)
            wish, self.page.remember_wish = self.page.remember_wish, None
            if wish not in (None, self.settings.remember):
                # Kodi then tells of a change of the settings, as after its own dialog: it restarts nothing.
                if xbmcaddon.Addon(ADDON_ID).setSettingBool("remember", wish):
                    self.settings.remember = wish
                    log("from the web page: the room %s" % (
                        "stays as it is from one video to the next" if wish else "is hidden after each video"))
            self.page.remember(self.settings.remember)  # Kodi's dialog may have changed it, too
        self._follow_stream()
        # Off the TV the room goes on for the pages that are open, if any, and for a while after it was
        # hidden by hand.
        watched = bool(self.page and self.page.pages)
        kept = self.hidden_at is not None and time.monotonic() - self.hidden_at < KEEP
        if self.parked and not (kept or self.shown):
            self._drop_parked()  # as when the web page goes on with the film
        if not (self.shown or watched or kept) or not self.player.isPlayingVideo():
            if self.path:
                self.stop()
            self.hidden_at = None
            self.disc = None
            return
        if not self.shown and self.overlay:
            self._park_or_close(kept)

        path = self._media(self.player.getPlayingFile())
        if path != self.path:
            self.stop()  # and what was kept is of another film
            if path and (self.shown or watched):
                self._open(path)
        if not (self.shown or watched):
            self._rest()
            return
        self._follow_language()
        if not self.tracks:
            return

        told = self.player.getTime()
        self.now_at = time.monotonic()  # what is drawn next takes a while: the web page is told when it was
        now, sought = self.clock.update(told, self.now_at, self.player.paused)
        if self.feeder is None or sought:
            self._start_feeder(now)
        self.feeder.poll(now)
        if self.tap and self.feeder.error and time.monotonic() - self.fed_at > AGAIN:
            self._start_feeder(now)
        elif self.path.startswith("/") and time.monotonic() - self.fed_at > SPARE_AFTER:
            spare(self.tracks[self.choice].codec)  # for the next seek, or the next track
        self._look_for_objects(now)
        self._settle_channels()
        self._show(now + self.settings.offset)

    def _media(self, path):
        """The file to read for what Kodi plays: for a Blu-ray the playlist that is on, if any."""
        root, playlist = find_disc(path)
        if not root or playlist:
            self.disc = None
            return playlist or path
        at = time.monotonic()
        if not self.disc or self.disc.root != root:
            self.disc = Disc(root)
            self.disc_path, self.disc_told, self.disc_asked = None, at, 0.0
        if at - self.disc_asked >= LOOK:
            self.disc_asked = at
            found = self.disc.playing(self.player.getTime(), self.player.getTotalTime())
            if found or at - self.disc_told > GONE:  # between two streams none is open
                self.disc_path = found
            if found:
                self.disc_told = at
        in_menu = self.disc.in_menu(self.player.getTime(), at, self.player.paused)
        return None if in_menu else self.disc_path

    def _open(self, path):
        self.path, self.opened_at = path, time.monotonic()
        self.player.paused = xbmc.getCondVisibility("Player.Paused")
        self.title = xbmc.getInfoLabel("VideoPlayer.Title")
        if self.tap:
            tracks = self._streamed_tracks()
            if not tracks:
                self.path = None  # Kodi does not know them yet
                return
            self._try_tracks(tracks)
            # All of them: another may be listened to before long.
            wanted = [t.number for t in tracks if t.codec in DECODED]
            self.tap.tell(tracks=[[t.codec for t in tracks], wanted])
            return
        if path.startswith(STREAMED):
            log("streamed file: left alone, see the add-on's settings")
            return
        try:
            with open_media(path) as source:
                tracks = open_container(source).audio_tracks()
            if path.lower().endswith(".mpls"):
                log("Blu-ray playlist %s" % os.path.basename(path))
                self.leads = Leads(path, self.player.getTime())
                self.clock = DiscClock(self.leads)
        except RuntimeError:
            raise  # playback ended meanwhile
        except Exception as err:  # noqa: BLE001 - any odd file is simply not shown
            log("cannot read this file's tracks: %s: %s" % (type(err).__name__, err))
            return
        self._try_tracks(tracks)

    def _streamed_tracks(self):
        """The film's audio tracks as Kodi tells them, numbered as it does."""
        return [
            _Track(
                number,
                next((name for start, name in CODECS.items() if each.get("codec", "").startswith(start)), ""),
                each.get("language", ""),
            ) for number, each in enumerate(self._ask_player("audiostreams") or [])
        ]

    def _try_tracks(self, tracks):
        self.film_tracks, self.asked = tracks, time.monotonic()
        self._choose(self._active_stream() or 0)

    def _choose(self, listened):
        self.listened = listened
        self.tracks = candidates(self.film_tracks, listened, self.settings.prefer_truehd)
        self.choice = self.trying = 0
        self.settled, self.heights, self.objects = False, None, False
        log("tracks to try: %s" % ", ".join("%d %s" % (t.number, t.codec) for t in self.tracks))

    def _follow_language(self):
        """Show the track that is listened to now, if it is another one."""
        if not self.film_tracks or time.monotonic() - self.asked < LISTEN:
            return
        self.asked, listened = time.monotonic(), self._active_stream()
        if listened in (None, self.listened):
            return
        shown = self.tracks[self.choice] if self.tracks else None
        if self.scout:
            self.scout.close()
            self.scout = None
        log("another audio track is listened to")
        self._choose(listened)
        if self.tracks and self.tracks[0] is shown:
            return  # as for a lesser dub beside the original's objects
        if self.feeder:
            self.feeder.close()
            self.feeder = None
        self._drop_survey()
        self.likely = dict.fromkeys(self.channels or {})
        self.channels = None
        if self.overlay and not self.tracks:
            self._close_overlay()  # nothing of this one can be shown

    @staticmethod
    def _ask(method, **params):
        request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        return json.loads(xbmc.executeJSONRPC(json.dumps(request))).get("result", {})

    def _ask_player(self, name):
        """One of its properties, None while it is still opening its streams."""
        return self._ask("Player.GetProperties", playerid=1, properties=[name]).get(name)

    def _active_stream(self):
        return (self._ask_player("currentaudiostream") or {}).get("index")

    def _has_heights(self):
        """Whether a track that may be shown is Atmos or DTS:X, known before any of it is decoded."""
        if self.settings.prefer_truehd:
            streams = self._ask_player("audiostreams") or []
        else:
            streams = [self._ask_player("currentaudiostream") or {}]
        return any(mark in each.get("codec", "") for each in streams for mark in HEIGHTS)

    def _rest(self):
        """Hidden by hand a moment ago: nothing is decoded, but the film stays open, and for one on
        this box's disks a process waits with the engine open. Shown again, the room starts at once."""
        if self.scout:
            self.scout.close()
            self.scout = None
            self.trying -= 1
        if self.feeder:
            self.feeder.close()
            self.feeder = None
        if self.path and self.path.startswith("/") and self.tracks:
            spare(self.tracks[self.choice].codec)

    def _start_feeder(self, now):
        if self.feeder:
            self.feeder.close()
        if self.scout:  # to be tried again, from here
            self.scout.close()
            self.scout = None
            self.trying -= 1
        self.started_at = now
        self._take(self._feed(self.choice, now))

    def _take(self, feeder):
        """Show what this one gives from now on."""
        self.feeder, self.fed_at = feeder, time.monotonic()
        self.scene = Scene(self.channels, self.settings.layout)
        self.count = Count()
        if self.overlay:
            self.overlay.restart()
        if self.page:
            self.page.restart()

    def _feed(self, choice, now):
        path, track = self.path, self.tracks[choice]
        # Paused, the room stays at this very moment: the sounds before it tell
        # what is there. Otherwise there is no time to lose.
        start = max(0.0, now - (RUN_UP if self.clock.held else SHORT_RUN_UP))
        if self.tap:
            return self.tap.feeder(track.number, start)
        if path.startswith("/"):
            return RemoteFeeder(path, track.number, start, log, track.codec)
        # Only Kodi itself can read it.
        return Feeder(lambda: open_media(path), track.number, start, log, codec=track.codec)

    def _look_for_objects(self, now):
        """Try the other tracks behind the one shown, until one has objects.

        Most films have none at all: finding that out takes seconds, in which
        the channels of the best track are there to be seen.
        """
        if self.settled:
            return
        if _has_objects(self.feeder):
            self._settle()
        elif self.scout:
            self.scout.poll(now)
            found = _has_objects(self.scout)
            if found or self.feeder.error and self.scout.label:
                self.feeder.close()
                self.channels = None  # those of another track
                self._take(self.scout)
                self.choice, self.scout = self.trying, None
                self.settled = found
            elif self.scout.error or self.scout.fed_until - self.scouted_from > TRIAL:
                self.scout.close()
                self.scout = None
        # The one shown comes first: it has to be on its way before another starts.
        elif self.feeder.label or self.feeder.error or self.feeder.fed_until - self.started_at > TRIAL:
            if self.trying + 1 < len(self.tracks):
                self.trying += 1
                self.scouted_from = now
                self.scout = self._feed(self.trying, now)
            else:
                self._settle()

    def _settle(self):
        self.settled = True
        if self.scout:
            self.scout.close()
            self.scout = None

    def _first_channels(self):
        """Which of the objects are fixed channels: as remembered, else a guess for a start."""
        self.channels = self.memory.get(self.path, self.tracks[self.choice].number)
        if self.channels is None:
            if not self.scene.complete(GUESS_AFTER):
                return
            self.channels = self.likely or guess(self.scene.places())
            if self.path.startswith("/"):  # only Kodi itself can read the others
                self.survey_at = time.monotonic() + SURVEY_AFTER
            else:
                self.moments, self.enough = [], MOMENTS[0]
                self.channels = around(self.channels)
        else:
            log("%d fixed channels, as remembered" % len(self.channels))
        self.scene.settle(self.channels)

    def _settle_channels(self):
        """Look at the rest of the film to tell them for good."""
        if self.survey_at and (self.overlay or not self.shown) and time.monotonic() > self.survey_at:
            self.survey_at = None
            self.survey = Survey(
                self.path, self.tracks[self.choice].number, self.player.getTotalTime()
            )
        if not self.survey or not self.survey.over():
            return
        found, took = self.survey.channels(), time.monotonic() - self.survey.begun
        self.survey.close()
        self.survey = None
        if found is None:
            log("the fixed channels cannot be told")
            return
        log("%d fixed channels, found in %.1f s, %d as guessed" % (
            len(found), took, len(found.keys() & self.channels.keys())))
        self.memory.put(self.path, self.tracks[self.choice].number, found)
        self._use(found)

    def _use(self, channels):
        if channels != self.channels:
            self.channels = channels
            self.scene.settle(channels)
            if self.overlay:  # none while the room is only on the web page
                self.overlay.restart(sought=False)
            if self.page:
                self.page.restart(sought=False)

    def _keep_moment(self, now):
        """Where all sounds are, every few seconds, to tell the fixed channels by and by."""
        at = time.monotonic()
        if self.moments is None or self.clock.held or at - self.moment_at < MOMENT_EVERY:
            return
        self.moment_at = at
        self.moments.append({
            index: ([place], self.scene.level(index, now))
            for index, place in self.scene.places().items()
        })
        found, count = self.channels, len(self.moments)
        if count >= self.enough:
            self.enough *= 2
            found = decide(self.moments)
        elif not found and count < MANY:  # the first guess was made where there were none
            found = guess(self.scene.places())
        if count < MANY:
            found = around(found) or self.channels
        if found.keys() != self.channels.keys():
            log("%d fixed channels, after %d moments of the film" % (len(found), count))
            self._use(found)
        if self.enough > MOMENTS[1]:
            self.moments = None

    def _show(self, now):
        if self.overlay:
            self.overlay.hear(self.feeder.events)
        if self.page:
            self.page.hear(self.feeder.events)
        self.scene.feed(self.feeder.events)
        if self.overlay is None or self.channels is None:
            self.scene.advance(now)
        ready = self.feeder.label and self.scene.complete()
        if ready and self.channels is None and "Atmos" in self.feeder.label:
            self._first_channels()
            if self.channels is None:
                return
        if ready and self.overlay and self.overlay.look != self._heat():
            self._close_overlay()  # objects were found meanwhile
        if self.overlay is None:
            if not ready or not xbmc.getCondVisibility(FILM_WINDOW):
                return
            if self.shown:  # else the room is only on the web page: nothing on the TV
                if self.settings.heat and _has_objects(self.feeder) and not (
                        self.scene.has_objects() or self.scene.complete(GUESS_AFTER)):
                    return  # they are about to come, and with them another heat map
                if self.parked and self.parked.look == self._heat():
                    self.overlay, self.parked = self.parked, None
                    self.overlay.unpark()
                else:
                    self._drop_parked()
                    self.overlay = self._make_overlay()
                    self.overlay.set_film(self.title, self.player.getTotalTime())
                log("room there %.1f s after it was asked for" % (time.monotonic() - self._asked_at()))
        if self.overlay:
            if ready:
                self.overlay.set_cubes(self._cubes())
            if ready and self.scene.complete(GUESS_AFTER):
                # In a film without any, the room would be empty.
                self.overlay.alone = self.settings.only_objects and self.scene.more_than_channels()
            self.overlay.draw(self.scene, now, self.clock.held)
        if ready and self.scene.complete(GUESS_AFTER):  # else keep the last, as after a seek
            self._keep_moment(now)
            self.said = self._title(now)
            if self.overlay:
                self.overlay.set_title(*self.said)
                self.overlay.set_bass(self.scene.has_bass())
        if self.page:
            self.page.tell(self.scene, now, self.now_at, self.clock.held, self._page_info())

    def _page_info(self):
        """What the web page shows besides the room: it draws it as the TV does."""
        logo, words = self.said
        return {
            "logo": logo, "words": words, "title": self.title,
            # When the words say how many objects there are, the page counts the balls it draws
            # itself, as its list does: the TV's number is that of a second ago, so it never blinks.
            "counts": self.settings.counts if self.counting else None,
            "cubes": self._cubes(),
            "lines": self.settings.lines, "wave": self.settings.wave, "stands": self.settings.stands,
            "marks": self.settings.object_lines,
            "alone": bool(getattr(self.overlay, "alone", False) if self.overlay else self.settings.only_objects
                          and self.scene.complete(GUESS_AFTER) and self.scene.more_than_channels()),
            "bass": self.scene.has_bass(),
            "seat": self.settings.seat,
            "seat_kind": self.settings.seat_kind,
            "room": room_told(self.settings.room, self.settings.frame, self.settings.tall),
            "screen": self.settings.screen,
            "balls": [list(each) for each in self.settings.balls],  # from ear height to the ceiling
            "loudness": [[level, opacity, list(rgb)] for level, opacity, rgb in self.settings.loudness],
            "layout": self._layout_info(),
            "heat": {"on": self.settings.heat, "objects": self.settings.object_heat,
                     "flat": self.settings.flat_heat, "colours": self.settings.heat_colours,
                     # One's own palette, that the page may show in place of the TV's.
                     "custom": [[level, opacity, list(rgb)]
                                for level, opacity, rgb in heat_palette(["custom", list(self.settings.heat_custom)])],
                     "original": self.settings.heat_room is None},
            # For its play bar: the film's time is in the clock it is told.
            "length": self._length(), "paused": bool(self.player.paused),
        }

    def _length(self):
        """How long the video is, in seconds, 0 if that is not known (some streams): looked at now and
        then, as it may be known only after a while."""
        at = time.monotonic()
        if at - self.length_at > LENGTH_EVERY:
            self.length_at = at
            try:
                self.length = round(max(0.0, self.player.getTotalTime()), 1)
            except RuntimeError:  # it ended meanwhile
                self.length = 0.0
        return self.length

    def _play(self, wish):
        """What a web page's play bar asks, checked again here: the video paused or played on, or sought
        to a film time, as with the remote. Nothing while no video plays."""
        try:
            wish = player_wish(wish)
        except ValueError:
            return
        if not self.player.isPlayingVideo():
            return
        try:
            if "pause" in wish:
                if wish["pause"] != bool(xbmc.getCondVisibility("Player.Paused")):
                    self.player.pause()  # Kodi's own: from one to the other
                    log("video %s from the web page" % ("paused" if wish["pause"] else "played on"))
                return
            total = self.player.getTotalTime()
            at = min(wish["seek"], max(0.0, total - 1.0)) if total > 0 else wish["seek"]
            self.player.seekTime(at)
            log("video sought to %d:%02d:%02d from the web page" % (at // 3600, at // 60 % 60, at % 60))
        except RuntimeError:  # it ended meanwhile
            pass

    def _layout_info(self):
        """The listener's room, for the web page: it draws the same speakers."""
        layout = self.settings.layout
        if getattr(self, "_layout_sent", (None,))[0] is not layout:
            self._layout_sent = (layout, layout.told())
        return self._layout_sent[1]

    def _asked_at(self):
        """When the room was asked for: by hand, or as the film came up."""
        return max(self.wanted_at, self.opened_at)

    def _heat(self):
        """The heat map to show in place of balls and cubes, None for those."""
        if not self.settings.heat:
            return None
        self.objects = self.objects or self.scene.has_objects()  # after a seek they come back one by one
        return self.settings.object_heat if self.objects else self.settings.flat_heat

    def _view(self):
        """How the settings want the room on the TV."""
        st = self.settings
        return View(st.corner, st.size, st.opacity, st.seat, st.seat_kind, rounded=st.rounded, layout=st.layout,
                    screen=st.screen, room=st.room_opacity, studio=st.studio_opacity, edge=st.edge,
                    inside=st.logo_inside, logo_opacity=st.logo_opacity, channels_opacity=st.channels_opacity)

    def _heat_colours(self):
        """The heat map's palette, as heat.palette() takes it: a name, or ["custom", its colours]."""
        st = self.settings
        return ["custom", list(st.heat_custom)] if st.heat_colours == "custom" else st.heat_colours

    def _make_overlay(self):
        use_room(self.settings.room, self.settings.frame, self.settings.tall)
        set_ball_colours(self.settings.balls)
        set_speaker_colours(self.settings.loudness)
        if self._heat():
            return HeatOverlay(self.settings.media, self._view(), self._heat(), self._heat_colours(), log,
                               self.settings.heat_room)
        return Overlay(
            self.settings.media, self._view(), self._cubes(), self.settings.lines,
            alone=self.settings.only_objects, object_lines=self.settings.object_lines, wave=self.settings.wave,
            stands=self.settings.stands,
        )

    def _cubes(self):
        """What the speakers look like in this film."""
        if self.settings.cubes != "heights":
            return self.settings.cubes
        if self.heights is None:
            self.heights = self._has_heights()
        return "glass" if self.heights or _has_objects(self.feeder) else "solid"

    def _objects_seen(self, now):
        """How many there are of late, None if the film has none at all."""
        if not self.scene.has_objects():
            return None
        at = time.monotonic()
        if self.count.due(at):
            # At first, those that are to come up are counted.
            coming = at - self.count.began < COMING_UP
            self.count.look(at, (self.scene if coming or self.overlay is None else self.overlay).balls(now))
        return self.count.said

    def _title(self, now):
        """(its logo or "", the words)"""
        label = self.feeder.label
        label = next((name for name in FORMATS if name in label), label)
        seen = self._objects_seen(now)
        # How many objects there are is for the web page alone, which counts them itself (_page_info).
        self.counting = seen is not None and self.settings.count
        # A film without objects: its channels, "5.1", unless « Disposition des canaux » hides them.
        words = self.scene.written() if seen is None and self.settings.channels else ""
        if not self.settings.logo:
            return "", words
        logo = LOGOS.get(label, "")
        return logo, words if logo else "  |  ".join(filter(None, (label, words)))
