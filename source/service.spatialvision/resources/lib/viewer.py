"""Follow Kodi's playback and keep the overlay in step with it."""

import collections
import io
import json
import os
import time
import traceback

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

import backdrop
import boards
import colours
import dome
import firsts
import infofacts
import infos
import modules
import picture
import picturefacts
import quickmenu
import remotekey
import steps
import stageoverlay
import stagepainter
import viewpictures
import views
from ahead import Ahead
from bluray import Disc, Leads, find_disc
from channels import Memory, Survey, around, decide, guess
from clock import AWAY, DiscClock, Display, FilmClock
from container import open_container
from engine import CODECS as DECODED, ENGINE_DIR
from feeder import Feeder, candidates
from heat import palette as heat_palette
from heatoverlay import HeatOverlay
import online as onlines
from online import online, streamed
from overlay import Overlay
from panel import View
from stageoverlay import BesideOverlay, DomeOverlay, HeatStageOverlay, StageOverlay
from scene import (
    FRAMES, LOUDNESS_MADE, ROOMS, SEAT_KINDS, STANDS, VIEWS, Layout, Scene, room_told, set_ball_colours, set_speaker_colours,
    room_tall, use_room,
)
from tap import Tap
from web import Web, player_wish, show_wish
from words import LANGUAGES, chosen, follow, ours, sayer, tell
from worker import RemoteFeeder, drop_spares, spare

ADDON_ID = "service.spatialvision"
# A draw ends just after one of Kodi's GUI frames, the only moment it lets
# add-ons in. Waiting less than a frame from there meets the very next one.
TICK = 0.02
HOME, HEARD = 10000, 5.0  # Kodi's home window; seconds between two looks at Kodi's language
HEADPHONES, ASKED = "audiooutput.omniphony", 2.0  # « Binaural rendering for headphones » in Kodi's audio settings, where it has it; seconds between two looks at it
# Between two looks while all goes its own way: the scene is there, made by its process ahead of the film (stagepainter.py), and the
# film's sounds are known that many seconds ahead. Not quite a picture of any video, for its times not to be seen always as late.
CALM_TICK, CALM_AHEAD = 0.034, 1.5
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
FAULTS, AFTER_A_FAULT = 20, 3.0  # times it begins anew by itself after something unforeseen, and seconds before
DISC_TICK = 0.1  # seconds between two looks at the time it tells, while nothing is shown
IDLE_TICK = 0.1  # and at whether a film starts: what is streamed has to be met at once
LISTEN = 1.0  # seconds between two looks at which audio track is listened to
AGAIN = 2.0  # seconds between two tries to go on after a part of a streamed film was missed
# Any other film's sound that stopped in the middle of it (a disk or a network that did not answer) is begun again as well: after
# twice as long each time it did not get so many seconds further, and so many times in a row at most. Its sound may well be over
# a while before the film is.
FURTHER, FAILURES, ENDS = 10.0, 6, 20.0
# Kodi winds a video at 2, 4, 8, 16 or 32 times its speed, and as quickly back. The sound keeps up with 4 times.
KEPT_UP, WOUND_EVERY = 4, 0.2  # and seconds between two looks at whether it still is wound more quickly
GONE = 2.0  # seconds without an answer after which nothing is on any more
GUESS_AFTER = 0.2  # seconds of sound it takes to see which objects there are, and where
DECIDED = 3.0  # seconds it waits, in one of one's own views, to know who draws the picture beside it: then it may have to be smaller
COUNT_EVERY = 0.2  # seconds between two looks at how many objects are seen, for the title
LENGTH_EVERY = 5.0  # and at how long the video is, for the web page's play bar
FACTS_EVERY, FACTS_NEW = (0.3, 3.0), 6.0  # and at what else that bar says of it: until Kodi knows it all and for so long after it began, then
COMING_UP = 1.5  # seconds it takes the balls to come up, one after the other
SURVEY_AFTER = 1.0  # seconds the room is there before the rest of the film is looked at
# Hidden by hand, the room's film stays open for so long, with a process ready to decode it: shown again
# meanwhile, it is there as after a seek. Nothing is decoded meanwhile; the process waits, idle.
KEEP = 30.0
SMOOTH = 3.0  # seconds after the settings at the side are gone in which the room as it was comes back without a loading sign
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
BOARDS = picture.VIEWS[:2]  # what of the picture the dashboard has
MARKS = ("none", "moving", "all")  # which of the objects have a line to the floor
# How many objects there are: none, one, several.
COUNTS = ((32024, "0 Objects"), (32025, "1 Object"), (32026, "%d Objects"))
HEIGHTS = ("atmos", "_x")  # in what Kodi calls their codecs, as "truehd_atmos" or "dtshd_ma_x"
# What those begin with -> what Matroska calls them.
CODECS = {"truehd": "A_TRUEHD", "eac3": "A_EAC3", "ac3": "A_AC3", "dts": "A_DTS", "dca": "A_DTS"}

_Track = collections.namedtuple("_Track", "number codec language")  # of a streamed film


def log(text, level=xbmc.LOGINFO):
    xbmc.log("[%s] %s" % (ADDON_ID, text), level)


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
        self.twice = addon.getSettingBool("read_twice")  # « Double lecture en ligne »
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
        self.seat =max(1, addon.getSettingInt("seat_opacity")) / 100.0  # hidden by the seat "none" only
        # The picture surface on the front wall: how opaque, 0 when hidden.
        self.screen = max(1, addon.getSettingInt("screen_opacity")) / 100.0 if addon.getSettingBool("screen") else 0.0
        self.lines = addon.getSettingBool("speaker_lines")
        self.wave = addon.getSettingBool("sub_wave")  # « Onde des caissons »
        self.stands = pick(STANDS, "speaker_stands")  # « Pieds des enceintes », in the high room
        self.always = addon.getSettingBool("speakers_always")  # « Enceintes au repos »: seen with nothing to play too
        self.object_lines = pick(MARKS, "object_marks")
        self.sizes = addon.getSettingBool("object_sizes")  # « Taille des objets »: a globe around a sound that grows (swell.py)
        self.mixed = addon.getSettingBool("objects_original")  # « Mixage d'origine »: the objects where the film has them
        self.view = pick(VIEWS, "room_view")  # « Vue »: where the room is seen from, on the TV alone
        # The objects' colours from ear height to the ceiling, and those of the heat map (colourwindow.py).
        self.balls = colours.ball_rgbs(*colours.ball_setting(addon.getSettingString("ball_colours")))
        self.loudness = colours.loudness(*colours.speaker_setting(addon.getSettingString("speaker_colours")),
                                         stops=LOUDNESS_MADE)  # the speakers' colours as they light up
        self.only_objects = addon.getSettingBool("only_objects")
        self.grid = min(100, max(0, addon.getSettingInt("grid_opacity"))) / 100.0  # « Opacité du quadrillage »
        self.logo_opacity = min(100, max(0, addon.getSettingInt("logo_opacity"))) / 100.0  # of the format's logo
        self.channels_opacity = min(100, max(0, addon.getSettingInt("channels_opacity"))) / 100.0  # of "7.1.4" beside it
        self.edge = addon.getSettingBool("room_edge")  # « Contre le bord »
        self.logo = addon.getSettingBool("logo")
        self.inside = addon.getSettingBool("logo_inside")  # it and the channels on the picture surface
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
        # In place of the room, the view for those who listen with headphones (dome.py), None while Kodi does not play for them:
        # nobody chooses it here, the setting follows Kodi's own (Viewer._headphones())
        self.around, self.binaural = pick(dome.VIEWS, "binaural_view"), addon.getSettingBool("binaural")
        self.dome = self.around if self.binaural else None
        self.dome_look = pick(dome.LOOKS, "binaural_look")
        # « Couleurs de la couche de base », « ... de la couche haute », « ... des basses », « ... du casque »
        self.dome_layers = colours.layers({name: colours.layer_setting(addon, name) for name in colours.LAYERS}, self.loudness, LOUDNESS_MADE)
        self.headphones = addon.getSettingBool("binaural_headphones")  # « Casque »: the listener has them
        self.listener = min(100, max(0, addon.getSettingInt("binaural_listener"))) / 100.0
        self.offset = addon.getSettingInt("offset_ms") / 1000.0
        self.web = addon.getSettingBool("web")  # the page for a tablet, a phone or a PC
        self.web_port = addon.getSettingInt("web_port")
        self.modules = addon.getSettingString("remote_menu")  # what the shortcut key offers (modules.py)
        self.own_view = addon.getSettingString("own_view")  # which of one's own it showed last (views.py)
        self.square = addon.getSettingBool("menu_square")  # and the corners of its menu
        self.accent = addon.getSettingInt("accent")
        self.picture_look = picture.look_of(addon)  # the picture's analysis: nothing to do with the rest
        self.board = pick(BOARDS, "board_view")  # what of the picture is in « Tableau de bord »
        self.infos_opacity = min(100, max(0, addon.getSettingInt("infos_opacity")))  # the ground of « Infos de lecture », in %
        self.language = chosen(addon) or LANGUAGES[0]
        # "0 Objects", "1 Object", "%d Objects" in each language: the page speaks its own (app.js)
        self.counts = {language: [sayer(addon, language)(number) or english for number, english in COUNTS]
                       for language in LANGUAGES}
        self.media = os.path.join(
            xbmcvfs.translatePath(addon.getAddonInfo("path")), "resources", "media"
        )

    def beside(self, tab):
        """What is seen beside the settings, which are at that tab: its own view, whichever the shortcut has."""
        if tab in ("scene", "heat", "binaural"):
            self.heat = tab == "heat"
        if tab == "scene":
            self.dome = None  # « Enceintes » and « Scène 3D » are about the room
        elif tab == "binaural":
            self.dome = self.around  # and that one is about the view for headphones, whatever Kodi plays for
        return self


CHOSEN = "Other.show-"  # then the name of one of the shortcut's modules
LEAVE = "Other.leave"  # the key that goes back, over one of modules.LEFT (remotekey.LEAVE)
ON_SIDE = "Other." + modules.SIDE_TOLD  # then what is to be seen beside the settings (Viewer._only()), or "over"

# Those that only change how the room looks: the film's sound, already followed, goes on; the room on the
# TV alone is made again.
LOOKS = frozenset((
    "corner", "seat_kind", "room", "frame", "rounded", "size", "cubes", "opacity", "room_opacity", "seat", "screen",
    "lines", "wave", "stands", "always",
    "object_lines", "sizes", "mixed", "view", "grid", "edge", "inside", "logo_opacity", "channels_opacity",
    "balls", "loudness", "only_objects", "logo", "channels", "count", "heat", "flat_heat", "object_heat", "heat_colours",
    "heat_custom", "heat_room", "dome", "dome_look", "dome_layers", "headphones", "listener", "layout", "tall",
))


def _restarting(settings):
    """Those of the settings that restart the room when one changes: all but whether to remember the
    last choice, which only counts when a video ends, those of the shortcut's menu, and those of the picture's
    analysis and of the playback info, which have their own windows, and how the view for headphones looks while it is not
    there. As read, before the viewer changes any."""
    seen = dict(vars(settings), remember=None, picture=None, picture_look=None, board=None, infos_opacity=None, language=None, modules=None, own_view=None, square=None, accent=None,
                around=None, binaural=None)  # these two are told by "dome"
    return seen if settings.dome else dict(seen, dome_look=None, dome_layers=None, headphones=None, listener=None)


def _has_objects(feeder):
    return feeder.has_objects or any(name in feeder.label for name in FORMATS)


class _Monitor(xbmc.Monitor):
    def __init__(self):
        super().__init__()
        self.changed = False
        self.toggled = False
        self.picture_toggled = False
        self.module = None  # chosen in the shortcut's menu
        self.side = None  # what the settings at the side are about now
        self.leave = False

    def onSettingsChanged(self):
        self.changed = True

    def onNotification(self, sender, method, data):
        if sender == ADDON_ID and method == "Other.toggle":  # from default.py
            self.toggled = True
        elif sender == ADDON_ID and method == "Other.picture":  # the same, for the picture's analysis
            self.picture_toggled = True
        elif sender == ADDON_ID and method.startswith(CHOSEN):  # from quickmenu.py
            self.module = method[len(CHOSEN):]
        elif sender == ADDON_ID and method.startswith(ON_SIDE):  # from settingsside.py
            self.side = method[len(ON_SIDE):]
        elif sender == ADDON_ID and method == LEAVE:
            self.leave = True


DECODERS = "/sys/class/vdec/core"  # the box's, and how each is given the film
CALMED = 0.6  # seconds within which Kodi has done, and told, what calms it (_Pictures.calm())


class _Player(xbmc.Player):
    """Kodi signals a pause at once; its time only shows it a third of a second later."""

    def __init__(self):
        super().__init__()
        self.paused = False  # or one of clock.py's, while it goes on by a few pictures (steps.py)
        self.held_at = 0.0  # since when it is
        self.quiet = 0.0  # until when it is only calmed (_Pictures.calm()), not played on
        self.seeks = 0  # how many times it was sought
        self.began = None  # when the video started, None for one that was there before this add-on
        self.sure = 0.0  # from when what goes out is what the video needs: until then, still what Kodi's menus or the last one did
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
        if not self.paused:
            self.paused, self.held_at = True, time.monotonic()

    def onPlayBackResumed(self):
        if time.monotonic() >= self.quiet:
            self.paused = False

    def onPlayBackSpeedChanged(self, speed):
        # In whole numbers: 0 is told of a video that plays a little slower than usual, too.
        if speed or not xbmc.getCondVisibility("Player.Paused"):
            self.onPlayBackResumed()
        else:
            self.onPlayBackPaused()

    def onPlayBackSeek(self, *_):
        self.seeks += 1

    def onPlayBackStarted(self):  # before its first picture is decoded
        self.began = time.monotonic()
        self.sure = self.began + 60  # onAVStarted() says better

    def onAVStarted(self):
        self.paused = False
        self.sure = time.monotonic() + 5


class _Pictures:
    """The player, as steps.py asks it to go on by a few pictures, or back."""

    def __init__(self, player):
        self._player, self._display = player, Display()

    def film(self):
        return self._player.getPlayingFile(), self._player.began

    def told(self):
        return self._player.getTime()

    def shown(self):
        return self._display.read()

    def held(self):
        return time.monotonic() - self._player.held_at if self._player.paused else None

    def pause(self):
        self._player.pause()

    def seek(self, at):
        self._player.seekTime(at)

    def advance(self, count):
        xbmc.executebuiltin("PlayerControl(FrameAdvance(%d))" % count)

    def calm(self):
        """Played on and held again in one go: Kodi does both before the next picture, so it stays at this one, and asks the
        decoder for no more. Only for a film of two layers, read by two decoders as they come."""
        try:
            with open(DECODERS) as file:
                if file.read().count("STREAM_PARSER") < 2:
                    return False
        except OSError:
            return False
        self._player.quiet = time.monotonic() + CALMED
        for _ in range(2):
            xbmc.executebuiltin("PlayerControl(Play)")
        return True


class _Silent:
    """In the place of a Feeder while the video is wound: nothing is heard, and no moment lasts long enough to be decoded."""

    def __init__(self, last):
        self.events, self.error, self.over = collections.deque(), None, False
        self.label, self.has_objects = (last.label, last.has_objects) if last else ("", False)

    def poll(self, clock):
        pass

    def close(self):
        pass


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
        self._keep()
        self.tongue, self.kodis, self.heard_at = None, 0, 0.0  # Kodi's language: its name, which of ours it is, when it was last asked
        self._speak()
        self.settings, self.asked_at = None, 0.0  # when it was last asked whether Kodi plays for headphones
        self._headphones()
        self.settings = Settings()
        onlines.allow(self.settings.twice)
        self.read = _restarting(self.settings)  # to tell, when Kodi says they changed, whether one of those did
        # Nothing on the TV until it is asked for, by the key, Kodi's menus or the web page, and again
        # after each video unless the last choice is remembered: whoever installs the add-on sees the
        # room only when they want it. Each start of Kodi begins without it, remembered or not.
        self.shown = False
        self.wanted_at = self.opened_at = time.monotonic()  # when it was last asked for, and the film noticed
        self.hidden_at = None  # when it was hidden by hand, while its film stays open (KEEP)
        # What the shortcut last showed or hid, "" since Kodi started: its menu then opens on its first view, whatever is shown;
        # what it was last told of all this (_offer()).
        self.last, self.offered = "", None
        # What the settings at the side of the video are about while they are there, what was over the video before; what of the picture was last asked for it.
        self.side, self.before, self.tried = None, None, None
        self.leaving, self.smooth_until = None, 0.0  # the room another is about to take the place of; until when that is wanted once the settings are gone
        # Whether the heat map of the sound that plays is that of moving objects (_moving()), and if some were seen; which sound
        # that is, and when last looked at.
        self.moving, self.proven, self.sound, self.sound_at = False, False, None, 0.0
        self.disc = None  # the Blu-ray being played
        self.tap = None  # on what Kodi downloads of a streamed film
        self.memory = Memory(
            xbmcvfs.translatePath(xbmcaddon.Addon(ADDON_ID).getAddonInfo("profile"))
        )
        self.page = None  # the web page's process, for a tablet, a phone or a PC
        self.film_path, self.film_disc = None, None  # what its pages may be given whole: Kodi's name for it, the Blu-ray it is if it is one
        self.film_codec, self.film_asked = "", 0.0  # and what Kodi calls its video's codec, and when last asked
        self.steps, self.seeks = steps.Steps(_Pictures(self.player)), 0  # one picture further, or back; how often the video was sought before
        self.facts, self.facts_of, self.facts_at = None, None, 0.0  # what the page's play bar says of the video; of which, and when last asked
        addon = xbmcaddon.Addon(ADDON_ID)
        self.analysis = picture.Analysis(xbmcvfs.translatePath(addon.getAddonInfo("profile")), self.settings.media,
                                         picture.icon(addon), log)
        self.infos = infos.Infos(self.settings.media, picture.icon(addon), log)
        # One's own views, as the web page saves them; those of the shortcut's menu, each with its small picture; the one shown.
        self.folder = xbmcvfs.translatePath(addon.getAddonInfo("profile"))
        self.views, self.own_offered, self.own = views.load(self.folder), [], None
        self.own_sound = self.own_picture = None  # what that one has of the sound (_own_sound()), of the picture (picture.owned())
        self.own_whole, self.behind = False, None  # whether it takes all of the video, and what is behind it then
        self.view_pictures = viewpictures.Pictures(self.folder, self.settings.media, log)
        self._offer_own()
        self.ahead = Ahead(addon, xbmcvfs.translatePath(addon.getAddonInfo("profile")), log)  # the add-on's windows
        # The shortcut under another add-on's window, and the key that goes back.
        self.keys = remotekey.Above(xbmcvfs.translatePath("special://userdata/keymaps/"), log, xbmcvfs.translatePath("special://xbmc/system/keymaps/"))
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
        self.failures = 0  # times in a row it stopped soon after it was begun
        self.wound_at = 0.0  # when last looked at whether the video is wound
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
        self.scene = Scene(None, self.settings.layout, self.settings.mixed)
        self.count = Count()
        self.clock = FilmClock()
        self.display = Display()  # and what the display shows by then
        self.now, self.now_at = None, 0.0  # the film's time, and when it was read last, on this computer's monotonic clock
        self.leads = None  # of the time told, for a Blu-ray

    def stop(self):
        self.hidden_at = None  # nothing is kept any more
        self._drop_leaving()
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
        self._drop_leaving()
        self.overlay.close()
        log(self.overlay.report())
        self.overlay = None

    def _leave_overlay(self):
        """Another is to take its place at once. While the settings are changed over the video this one goes on until that has its first
        picture: what is seen changes in one frame, without a loading sign."""
        if not (self.side is not None or time.monotonic() < self.smooth_until) or self.own_sound or not (self.leaving or getattr(self.overlay, "lasts", False)):
            self._close_overlay()
            return
        if self.leaving:  # that one is there still: nothing was seen of this one yet
            self.overlay.close()
        else:
            self.leaving = self.overlay
        self.overlay = None

    def _prepare_next(self):
        """While the settings are changed over the video, what draws the next room waits beside, for it to be there soon."""
        if self.side is not None:
            if self.overlay and not self.leaving and getattr(self.overlay, "there", False):
                stagepainter.prepare()
        elif time.monotonic() > self.smooth_until:
            stagepainter.drop()

    def _drop_leaving(self):
        if self.leaving:
            self.leaving.close()
            log(self.leaving.report())
            self.leaving = None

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
        if shown:
            self.infos.want(False)
            self._want_own(None)
        self.wanted_at = time.monotonic()
        self.hidden_at = None if shown else self.wanted_at

    def _want_picture(self, on):
        """The picture's analysis asked for over the video, or away from it: never with the 3D view."""
        shown = self.analysis.want(on, self.shown, self.player if self.player.isPlayingVideo() else None)
        if shown != self.shown:
            self._want(shown)
        if self.analysis.shown and not self.analysis.own:
            self.infos.want(False)
            self._want_own(None)
        log("picture analysis %s" % ("over the video" if self.analysis.shown else "off"))

    def _want_infos(self, on):
        """« Infos de lecture » asked for over the video, in place of what is there, or away from it."""
        self.infos.want(on, self.player.isPlayingVideo())
        if self.infos.shown and not self.infos.own:
            self.analysis.want(False, False, None)
            self._want_own(None)
            if self.shown:
                self._want(False)
        log("playback info %s" % ("over the video" if self.infos.shown else "off"))

    def _want_own(self, view):
        """One of one's own views (views.sane()) asked for over the video, or none any more (None): that too whenever another view
        comes, whether one is there or not: then what has just taken its place stays. The same one again once its modules changed.
        Without a video, it comes with the next. All it has is there at once, unlike the others: the room, the picture's analysis
        and the playback info, each in its boxes."""
        if not view and not self.own:
            return
        self.own, self.own_whole = view and view["id"], bool(view) and views.whole(view)
        at = views.boxes(view) if view else []
        self._place_sound(self._own_sound(at))
        drawn = {"window" if module["kind"] == "picture" else module["kind"]: box for module, box in at if module["kind"] in views.PICTURE}
        shows = next((module["shows"] for module, _ in at if module["kind"] == "picture"), None)
        room = any(module["kind"] == "scene" for module, _ in at)
        self.own_picture = {"view": shows, "boxes": drawn, "room": room} if drawn else None
        if drawn:
            self.analysis.want(True, False, self.player if self.player.isPlayingVideo() else None, own=self.own_picture)
        elif self.analysis.own:
            self.analysis.want(False, False, None)
        written = [(module, box) for module, box in at if module["kind"] in views.INFOS]
        self._infos_settings()
        if written or self.infos.own:
            self.infos.want(bool(written), own=written)

    def _own_sound(self, at):
        """What there is of the sound at those places (views.boxes()), None for nothing: "shows", what the 3D view does, "scene" or
        "heat", None if it is not there; its "box"; "beside", the other modules, [(kind, box)]; "crowded", whether what is
        measured of the picture is there as well (the picture itself is told by picture.Analysis.crowds); the ground of them all, as
        the picture's windows have it; and in which language they are written."""
        there = {module["kind"]: (module, box) for module, box in at if module["kind"] in views.SOUND}
        if not there:
            return None
        module, box = there.pop("scene", ({"shows": None}, None))
        look = self.settings.picture_look
        return {"shows": module["shows"], "box": box, "beside": [(kind, place) for kind, (_, place) in there.items()],
                "crowded": any(module["kind"] in views.PICTURE and module["kind"] != "picture" for module, _ in at),
                "ground": look["opacity"] / 100.0, "black": look["black"], "edged": look["edges"], "named": look["names"],
                "language": self.settings.language}

    def _crowded(self):
        """Whether Kodi has more to load than what is of the sound: that is smaller then."""
        return self.own_sound["crowded"] or self.analysis.crowds is not False

    def _place_sound(self, sound):
        """That of the sound over the video, from now on: made anew if it is not what is there."""
        if sound == self.own_sound:
            return
        self.own_sound = sound
        if self.overlay:
            self._close_overlay()
        self._drop_parked()
        self.wanted_at = time.monotonic()
        self.hidden_at = None if sound else self.wanted_at

    def _stand(self):
        """What is behind one of one's own views: made before anything of it is; seen with the first, if it takes all of the video;
        away with the last, between two videos too."""
        if not self.own and not self.behind:
            return
        some = lambda: self.own_sound and self.overlay or self.analysis.overlay or self.infos.there  # noqa: E731
        playing = self.player.isPlayingVideo()
        if self.own and not self.behind and playing:
            self.behind = backdrop.Backdrop(self.settings.media)
        elif self.behind and (not self.own or not playing and not some()):
            self.behind.close()
            self.behind = None
        if self.behind:
            there = self.own_whole and some()
            self.behind.show(self.settings.picture_look["opacity"] if there else 0, self.analysis.overlay.hole if there and self.analysis.overlay else None)

    def _renew_own(self):
        """The settings changed: the one of one's own views that is shown goes by them, and nothing is said of what it cannot show."""
        view = self._own_view(self.own) if self.own else None
        if view:
            self._place_sound(self._own_sound(views.boxes(view)))
            if self.own_picture and not self.analysis.own:
                self.analysis.keep(self.own_picture)

    @property
    def sounding(self):
        """Whether the sound is followed for what is over the video: the room, or what one of one's own views has of it. Without the
        graphics chip, only a room can be drawn."""
        own = self.own_sound
        return self.shown or bool(own and (own["box"] or not stageoverlay.failed))

    def _offer_own(self):
        """Which of one's own views the shortcut's menu has now."""
        self.own_offered = views.offered(self.views)
        self.view_pictures.want(self.own_offered)

    def _save_views(self, wish):
        """What a web page saved: all of one's own views there are now. The one over the video follows, or goes with it."""
        try:
            wish = views.wish({"views": wish})  # again, on this side
        except ValueError:
            return
        before = next((views.boxes(view) for view in self.views if view["id"] == self.own), None)
        self.views = wish
        try:
            views.save(self.folder, wish)
        except (OSError, ValueError) as err:
            log("the views made on the web page cannot be kept: %s" % err, xbmc.LOGERROR)  # they are there until Kodi stops
        self._offer_own()
        log("%d views from the web page, %d in the shortcut's menu" % (len(wish), len(self.own_offered)))
        if self.own:
            view = next((view for view in self.own_offered if view["id"] == self.own), None)
            if not view or views.boxes(view) != before:
                self._want_own(view)
            self.own_whole = bool(view) and views.whole(view)

    def _own_view(self, name=""):
        """That one of those the shortcut's menu has; without a name the last chosen, else the first; None if there is none."""
        named = {view["id"]: view for view in self.own_offered}
        return named.get(name) if name else named.get(self.settings.own_view) or next(iter(named.values()), None)

    def _offered(self):
        """What the shortcut has to show, its own views as one, before the others."""
        return [modules.OWN] * bool(self.own_offered) + modules.of(self.settings.modules)

    def _module(self):
        """What is over the video now, or asked for: one of modules.MODULES, modules.OWN, "" for nothing."""
        if self.own:
            return modules.OWN
        if self.infos.shown:
            return modules.INFOS[0]
        if self.analysis.shown:
            return self.analysis.module
        return ("heat" if self.settings.heat else "scene") if self.shown else ""

    def _show_view(self, name):
        """What a web page asks for over the video, a view as the shortcut's menu has it, or None for nothing: there from now on,
        should it be there already."""
        try:
            name = show_wish({"view": name})
        except ValueError:
            return
        if self.side is not None:  # once the settings are gone
            self.before = name
            return
        now = self._shown_view()
        if name == now or name and "-" not in name and now and now.partition("-")[0] == name:
            return
        self._pick(name or now, "the web page")  # what is there goes, any other comes

    def _shown_view(self):
        """What is over the video now, "heat-fog" where there is more than one kind of it; None for nothing."""
        name, kinds = self._module(), self._kinds()
        return "%s-%s" % (name, kinds[name]) if name in kinds else name or None

    def _pick(self, name, by="the shortcut"):
        """What the shortcut's menu has, over the video, "heat-dots" for one of its kinds, else the last chosen; away from it if
        it is there already."""
        name, _, kind = name.partition("-")
        view = self._own_view(kind) if name == modules.OWN else None
        if not view and (name == modules.OWN or kind and not modules.beside(name, kind)):
            return
        if name == self._module() and kind in ("", self._kinds().get(name)):
            self.analysis.want(False, False, None)
            self.infos.want(False)
            self._want_own(None)
            self._want(False)
        elif view:
            if not self.own:  # else what both have stays
                self.analysis.want(False, False, None)
                self.infos.want(False)
            if self.shown:
                self._want(False)
            self._want_own(view)
            if view["id"] != self.settings.own_view:
                self.settings.own_view = view["id"]
                xbmcaddon.Addon(ADDON_ID).setSettingString("own_view", view["id"])
        elif name in modules.INFOS:
            self._want_infos(True)
        elif name in modules.SOUND:
            for key, setting, table in (("object_heat", "heat_objects", OBJECT_HEAT), ("flat_heat", "heat_flat", FLAT_HEAT)):
                if kind in table and kind != getattr(self.settings, key):  # _show() makes it again
                    setattr(self.settings, key, kind)
                    self.read[key] = kind
                    xbmcaddon.Addon(ADDON_ID).setSettingInt(setting, table.index(kind))
            heat = name == "heat"
            if heat != self.settings.heat:  # its map takes the place of the view's as _show() sees it
                self.settings.heat = self.read["heat"] = heat
                xbmcaddon.Addon(ADDON_ID).setSettingBool("heatmap", heat)
            self.analysis.want(False, False, None)
            self._want(True)
        elif name in modules.PICTURE:
            whole = name == "board"
            if whole and kind and kind != self.settings.board:
                self.settings.board = kind
                xbmcaddon.Addon(ADDON_ID).setSettingInt("board_view", BOARDS.index(kind))
                self._picture_settings()
            shown = self.analysis.want(True, self.shown, self.player if self.player.isPlayingVideo() else None, whole)
            if shown != self.shown:
                self._want(shown)
            there = self.analysis.shown and not self.analysis.own
            if there:
                self.infos.want(False)
                self._want_own(None)
            look = modules.PICTURE[name]
            if there and not whole and look != self.settings.picture_look["view"]:
                addon = xbmcaddon.Addon(ADDON_ID)
                addon.setSettingInt("picture_view", picture.VIEWS.index(look))
                self.settings.picture_look = picture.look_of(addon)
                self._picture_settings()
        else:
            return
        self.last = name
        log("%s%s %s from %s" % (name, kind and " (%s)" % kind, "shown" if self._module() == name else "off", by))

    def _adjust(self, what):
        """The settings are at the side of the video, `what` they are about: the view for that is beside them, whatever there was;
        "over" as they go: what there was is back, as the settings now have it."""
        if self.side is None:
            if what == "over":
                return
            self.before = self._shown_view()
        self.side, self.tried = (None if what == "over" else what), None
        self.smooth_until = time.monotonic() + SMOOTH
        self._read_settings()
        if self.side is None:
            name, self.before = self.before, None
            if (name or "").partition("-")[0] in modules.PICTURE and not (name or "").startswith("board"):
                self._only("picture")  # whichever of them the settings have now
            else:
                self._only("none")
                if name:
                    self._pick(name, "the settings")

    def _only(self, what):
        """That over the video, and nothing else: "scene", "heat", "binaural" or "window" for the sound's view, "picture", "infos" or "none"."""
        sound, on = what in ("scene", "heat", "binaural", "window"), what == "picture"
        if not on:
            self.analysis.want(False, False, None)
        if what != "infos":
            self.infos.want(False)
        self._want_own(None)
        if sound != self.shown:
            self._want(sound)
        if on and (not self.analysis.shown or self.analysis.whole) and self.tried != what:
            self.tried = what  # why it cannot be is told once
            self._want_picture(True)
        if what == "infos" and not self.infos.shown:
            self._want_infos(True)

    def _kinds(self):
        """{module: the kind of it to show, of those the shortcut's menu has}: the last chosen, for the sound that plays."""
        kinds = {"heat": self.settings.object_heat if self._moving() else self.settings.flat_heat, "board": self.settings.board}
        if self.own_offered:
            kinds[modules.OWN] = self.own or self._own_view()["id"]
        return kinds

    def _moving(self):
        """Whether the heat map is that of immersive sound, of moving objects. What is decoded tells, once some was: as _heat()
        has it. Before, and until another sound plays, what Kodi calls it: only Atmos has objects here."""
        if self.feeder and self.scene.complete(GUESS_AFTER):
            if self.objects or self.scene.has_objects():
                self.moving = self.proven = True
            elif not self.proven:  # after a seek, they come back one by one
                self.moving = False
        at = time.monotonic()  # another sound counts more than what was decoded of the last
        if not self.player.isPlayingVideo():
            self.sound, self.sound_at = None, 0.0
        elif at - self.sound_at >= LISTEN:
            named = xbmc.getInfoLabel("VideoPlayer.AudioCodec")
            sound = self.player.getPlayingFile(), named, xbmc.getInfoLabel("VideoPlayer.AudioLanguage"), self.settings.prefer_truehd
            if named:  # else Kodi is still opening it
                self.sound_at = at
            if named and sound != self.sound:
                self.sound, self.moving, self.proven = sound, self._has_heights(HEIGHTS[:1]), False
        return self.moving

    def _other_dome(self):
        """The room as the settings now want it, or the headphones' view: _show() makes it again at once."""
        if self.scene.whole != bool(self._dome()):
            self.scene.whole = bool(self._dome())
            if self.page:  # it has a scene of its own
                self.page.restart(sought=False)
        if self.overlay:
            self._leave_overlay()

    def _offer(self):
        """Tell the shortcut what to open, and what is shown now: a menu, or nothing if it has one thing only to show or hide."""
        offered = self._offered()
        now = self._module()
        told = (tuple(offered), now, self.last, self.settings.language, self.settings.accent, bool(self.settings.dome), self.settings.square,
                self._kinds(), tuple((view["id"], view["name"], self.view_pictures.of(view["id"], self.settings.square)) for view in self.own_offered))
        if told != self.offered:
            self.offered = told
            quickmenu.offer(offered if len(offered) > 1 else (), now, self.last and (now or self.last),
                            sayer(xbmcaddon.Addon(ADDON_ID)), colours.ACCENTS[self.settings.accent % len(colours.ACCENTS)][0], *told[5:])

    def _tell_play(self):
        """The web page's play bar: what plays, whatever its sound, and which view is over it. Only while a page is open."""
        page = self.page
        if not page or not (page.pages or page.light):
            return
        offered = self._offered()
        kinds = {name: [kind for each in modules.KINDS.get(name, ()) for kind, _ in each] for name in offered}
        kinds[modules.OWN] = [view["id"] for view in self.own_offered]
        page.shown({"view": self._shown_view(), "moving": self._moving(),
                    "views": [view for name in offered for view in ["%s-%s" % (name, kind) for kind in kinds[name]] or [name]]})
        try:
            if not self.player.isPlayingVideo():
                self.facts = self.facts_of = None
                page.play(None)
                return
            what, at = (self.player.getPlayingFile(), self.player.began), time.monotonic()
            if what != self.facts_of:
                self.facts_of, self.facts, self.facts_at, self.facts_new = what, None, 0.0, at
                self.player.paused = self.player.paused or xbmc.getCondVisibility("Player.Paused")  # it may have been there before the page
            known = self.facts and self.facts["picture"] and self.facts["sound"] and self.facts["fps"]
            if at - self.facts_at > FACTS_EVERY[bool(known and at - self.facts_new > FACTS_NEW)]:
                self.facts_at, self.facts = at, self._play_facts()
            page.play(self.facts, self.player.getTime(), self.player.paused)
        except RuntimeError:  # it stopped just now
            pass

    def _play_facts(self):
        """The video's title, as the 3D view's page has it, how long it is, its pictures a second, what its picture and its sound are."""
        label = xbmc.getInfoLabel
        picture_ = picturefacts.read(label)["name"].partition(" · ")[0] if label("VideoPlayer.VideoCodec") else ""  # else Kodi is still opening it
        codec = label("VideoPlayer.AudioCodec").lower()
        sound = infofacts.SOUND.get(codec) or ("PCM" if codec.startswith("pcm") else codec.upper())
        if self.feeder and self.tracks and self.tracks[self.choice].number == self.listened:  # Kodi has no word for some
            sound = next((name for name in FORMATS[1:] if name in self.feeder.label and not sound.startswith(name)), sound)
        return {"title": label("VideoPlayer.Title"), "length": round(max(0.0, self.player.getTotalTime()), 1),
                "fps": round(steps.exact(self._rate()), 5), "picture": picture_, "sound": sound}

    @staticmethod
    def _rate():
        """How many pictures a second the video has, 0 if Kodi does not say."""
        try:
            return float(xbmc.getInfoLabel("Player.Process(videofps)").replace(",", ".") or 0)
        except ValueError:
            return 0.0

    def _step(self):
        """What is under way of so many pictures further, or back: a little of it at each look."""
        way, player = self.steps, self.player
        if way.busy and player.seeks - self.seeks > way.sought:  # by somebody else: it stays there
            way.cancel()
        way.tick()
        if player.quiet and time.monotonic() >= player.quiet:  # somebody may have played it on just then
            player.quiet = 0.0
            player.paused = player.paused if xbmc.getCondVisibility("Player.Paused") else False
        if player.paused:
            player.paused = way.how  # as all clocks are told it
        elif not way.busy:
            way.forget()

    def _analyse(self):
        """The picture's analysis, whatever the sound's view does."""
        self.analysis.began = self.player.began
        if self.monitor.picture_toggled:
            self.monitor.picture_toggled = False
            self._want_picture(not self.analysis.shown or bool(self.own))
        if self.page:
            for wish in self.page.picture_wishes:
                if wish != (self.analysis.shown and not self.own):
                    self._want_picture(wish)
            self.page.picture_wishes = []
        self.analysis.tick(self.player if self.player.isPlayingVideo() else None, self.page)
        self._give_film()

    def _inform(self):
        """« Infos de lecture », whatever the others do."""
        if self.page:
            for wish in self.page.infos_wishes:
                if wish != (self.infos.shown and not self.own):
                    self._want_infos(wish)
            self.page.infos_wishes = []
        self.infos.tick(self.player if self.player.isPlayingVideo() else None, self.page)

    def _give_film(self):
        """Tell what plays to those who read the film too: the web page, if one shows the picture's analysis, and what looks for
        the light Dolby Vision's second layer adds."""
        page, layered = self.page if self.page and self.page.picture_pages else None, self.analysis.layered(self.page)
        try:
            if (page or layered) and self.player.isPlayingVideo():
                path, at = self.player.getPlayingFile(), time.monotonic()
                if path != self.film_path:
                    import filmdisc  # and all it takes: only once a page asks

                    self._leave_film()
                    self.film_path, self.film_disc = path, filmdisc.of(path, open_media, lambda folder: xbmcvfs.listdir(folder)[1])
                if at - self.film_asked > (LISTEN if self.film_codec else 0.1):  # a Blu-ray's may change
                    self.film_asked = at
                    self.film_codec = xbmc.getInfoLabel("VideoPlayer.VideoCodec") or self.film_codec
                if self.film_disc:
                    self.film_disc.follow(self.player)
                how = path, self.player.getTime(), self.player.paused, lambda: open_media(path), self._kept, self.film_codec, self.film_disc
                if page:
                    page.film(*how)
                elif self.page:
                    self.page.film(None)
                if layered:
                    self.analysis.follow(*how)
                else:
                    self.analysis.leave()
                return
        except RuntimeError:  # it stopped just now
            pass
        self.analysis.leave()
        self._leave_film()
        if self.page:
            self.page.film(None)

    def _leave_film(self):
        if self.film_disc:
            self.film_disc.close()
        self.film_path, self.film_disc, self.film_codec, self.film_asked = None, None, "", 0.0

    def _kept(self, path):
        """How many bytes of it Kodi keeps in its memory if it is streamed: 0 for any other, and where it keeps none, or in a file."""
        if not streamed(path) or not self.settings.streams:
            return 0
        kind, size = (self._ask("Settings.GetSettingValue", setting="filecache." + name).get("value") for name in ("buffermode", "memorysize"))
        return 0 if kind == 3 else (20 if size is None else size) << 20

    def _drop_survey(self):
        if self.survey:
            self.survey.close()
        self.survey = self.survey_at = self.moments = None

    def _until_next(self):
        """Seconds until the next look."""
        page = self.page
        if self.feeder or page and page.picture_pages or self.steps.busy:
            calm = (
                isinstance(self.overlay, StageOverlay) and self.overlay.there and self.settled and not isinstance(self.feeder, _Silent)
                and self.feeder and self.now is not None and self.feeder.fed_until > self.now + CALM_AHEAD and not self.player.paused
                and not (page and (page.pages or page.light)) and not (self.leaving or self.steps.busy or self.analysis.shown or self.side))
            return CALM_TICK if calm else TICK
        return picture.EACH if self.analysis.timed() else DISC_TICK if self.disc else IDLE_TICK

    def run(self):
        if not os.path.exists(ENGINE_DIR + "/omniphony-helper"):
            self._no_engine()
            return
        self._forget_no_engine()
        self._picture_settings()
        faults = 0
        try:
            while not self.monitor.waitForAbort(self._until_next()):
                try:
                    self._tick()
                except RuntimeError as err:
                    # The player calls throw this when playback ends under them.
                    log("playback ended: %s" % err)
                    self.stop()
                except Exception:  # noqa: BLE001 - else the key and the page would be gone until Kodi starts again
                    faults += 1
                    log("begun anew after: %s" % traceback.format_exc(), xbmc.LOGERROR)
                    self.stop()
                    if faults >= FAULTS or self.monitor.waitForAbort(AFTER_A_FAULT):
                        break
        finally:
            self.stop()
            stagepainter.drop()
            quickmenu.offer()
            self.keys.clear()
            self.analysis.close()
            self.infos.close()
            if self.behind:
                self.behind.close()
            self.ahead.close()
            if self.tap:
                self.tap.close()
            if self.page:
                self.page.close()

    def _picture_settings(self):
        st = self.settings
        addon = xbmcaddon.Addon(ADDON_ID)
        self.analysis.settings(st.picture_look, sayer(addon), st.language, st.board)
        self._infos_settings()

    def _infos_settings(self):
        """Its ground is that of all the others in one of one's own views, and so is the line around it."""
        st, addon = self.settings, xbmcaddon.Addon(ADDON_ID)
        self.infos.settings(sayer(addon), st.language, lambda language: sayer(addon, language), st.picture_look["opacity"] if self.own else st.infos_opacity,
                            st.picture_look["edges"])

    def _follow_stream(self):
        """Be there when Kodi starts to download a film: it soon is half a minute ahead."""
        path = None
        if self.settings.streams and self.player.isPlaying() and not self.player.isPlayingAudio():
            path = self.player.getPlayingFile()
            path = path if streamed(path) else None
        if self.tap and self.tap.path != path:
            self.stop()
            self.tap.close()
            self.tap = None
        if path and not self.tap:
            size = self._ask("Settings.GetSettingValue", setting="filecache.memorysize").get("value")
            self.tap = Tap(path, (size or 20) << 20, log, lambda: open_media(path))
        if self.tap and not self.feeder:
            self.tap.poll(self.player.getTime() if self.player.isPlayingVideo() else None)

    def _read_settings(self):
        """They changed, or what is seen of them did."""
        self.settings = Settings()
        if self.side is not None:
            self.settings.beside(self.side)
        self._drop_parked()  # made with the settings before
        read = _restarting(self.settings)
        changed = {name for name in read if read[name] != self.read.get(name)}
        if "twice" in changed:  # how the film's picture is read too
            onlines.allow(self.settings.twice)
            self._leave_film()
            if self.page:
                self.page.film(None)
        if changed - LOOKS:  # else the room goes on as it is, without a blink
            self.stop()
        elif changed:
            self.scene.mixed = self.settings.mixed  # « Mixage d'origine »: what is known of the objects stays
            if "layout" in changed:  # and other speakers have their part of it from now on
                self.scene.set_layout(self.settings.layout)
                if self.page:  # it has a scene of its own
                    self.page.restart(sought=False)
            self._other_dome()
        self.read = read
        self._picture_settings()
        self._renew_own()
        if self.side is not None:
            self._only(self.side)

    def _tick(self):
        if not self.ahead.done:
            self.ahead.look(self.player.isPlaying())
        if self.player.ended:
            self.player.ended = False
            if self.side is not None and not self.settings.remember:
                self.before = None  # the settings go too, and nothing comes back with the next video
            if self.own and not self.settings.remember:
                self._want_own(None)
            self.hidden_at = None  # the next video is another film
            if self.shown and not self.settings.remember:
                self.shown = False
                log("room hidden: the video stopped")
            self.analysis.ended(self.settings.remember)
            self.infos.ended(self.settings.remember)
            if self.own_picture:
                self.analysis.keep(self.own_picture)
        if self.monitor.toggled:  # the add-on run, by a key or from Kodi's menus
            self.monitor.toggled = False
            offered = self._offered()
            now = self._module()
            self._pick(now or (self.last if self.last in offered else offered[0]))
        if self.monitor.side:
            what, self.monitor.side = self.monitor.side, None
            self._adjust(what)
        if self.monitor.module:
            name, self.monitor.module = self.monitor.module, None
            self._pick(name)
        if self.monitor.leave:
            self.monitor.leave = False
            self.keys.pressed(time.monotonic())
            if self._module() in modules.LEFT:
                self._pick(self._module(), "the key that goes back")
        if self.monitor.changed:
            self.monitor.changed = False
            self._speak()
            self._read_settings()
            self._headphones()  # put back, should Kodi's « Reset » have changed it
        elif time.monotonic() - self.heard_at > HEARD:
            self._speak()  # Kodi's language may have been changed: the settings are read again then
        elif time.monotonic() - self.asked_at > ASKED:
            self._headphones()  # the same
        self._serve()
        if self.page:
            self.page.poll()  # how many pages are open, what to log, and what they ask for
            for wish in self.page.wishes:
                if wish != self.shown:
                    if wish:
                        self.analysis.want(False, True, None)
                    self._want(wish)
                    log("room %s from the web page" % ("shown on the TV" if wish else "taken off the TV"))
            self.page.wishes = []
            for wish in self.page.show_wishes:
                self._show_view(wish)
            self.page.show_wishes = []
            for wish in self.page.views_wishes:
                self._save_views(wish)
            self.page.views_wishes = []
            self.page.views({"views": self.views, "pictures": self.view_pictures.files})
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
        self._stand()
        self._step()
        self._analyse()
        self._inform()
        self._offer()
        self._prepare_next()
        self._tell_play()
        self.keys.look(self.player.isPlayingVideo(), time.monotonic(), self._module() in modules.LEFT)
        self._follow_stream()
        # Off the TV the room goes on for the pages that are open, if any, and for a while after it was
        # hidden by hand.
        watched = bool(self.page and self.page.pages)
        kept = self.hidden_at is not None and time.monotonic() - self.hidden_at < KEEP
        if self.parked and not (kept or self.sounding):
            self._drop_parked()  # as when the web page goes on with the film
        if not (self.sounding or watched or kept) or not self.player.isPlayingVideo():
            if self.path:
                self.stop()
            self.hidden_at = None
            self.disc = None
            return
        if not self.sounding:
            self._drop_leaving()
            if self.overlay:
                self._park_or_close(kept)

        path = self._media(self.player.getPlayingFile())
        if path != self.path:
            self.stop()  # and what was kept is of another film
            if path and (self.sounding or watched):
                self._open(path)
        if not (self.sounding or watched):
            self._rest()
            return
        self._follow_language()
        if not self.tracks:
            return

        told = self.player.getTime()
        self.now_at = time.monotonic()  # what is drawn next takes a while: the web page is told when it was
        now, sought = self.clock.update(told, self.now_at, self.player.paused)
        now = self.display.right(now, self.now_at, self.clock.held, sought) if self.player.paused != AWAY or self.now is None else self.now
        self.now = now
        if (sought or isinstance(self.feeder, _Silent)) and self._is_wound():
            if self.tap:
                self.tap.poll(now)
            self._show(now + self.settings.offset)
            return
        if self.feeder is None or sought or isinstance(self.feeder, _Silent):
            self._start_feeder(now)
        self.feeder.poll(now)
        if self._has_stopped(now):
            self._start_feeder(now)
        elif self.path.startswith("/") and time.monotonic() - self.fed_at > SPARE_AFTER:
            spare(self.tracks[self.choice].codec)  # for the next seek, or the next track
        self._look_for_objects(now)
        self._settle_channels()
        self._show(now + self.settings.offset)

    def _is_wound(self):
        """Whether the video goes on or back so quickly that each time told is that of another place: a decoder would be begun several
        times a second, for nothing."""
        at, silent = time.monotonic(), isinstance(self.feeder, _Silent)
        if silent and at - self.wound_at < WOUND_EVERY:
            return True
        self.wound_at = at
        if 0 <= (self._ask_player("speed") or 0) <= KEPT_UP:
            return False
        if not silent:
            last = self.feeder
            self._rest()
            self._take(_Silent(last))
        return True

    def _has_stopped(self, now):
        """Whether what gives the sound did in the middle of the film, and is to be begun again by now."""
        feeder, since = self.feeder, time.monotonic() - self.fed_at
        if self.tap:
            return feeder.error and since > AGAIN
        ended = feeder.over and now > feeder.fed_until - 1 and now < self._length() - ENDS
        if not self.settled or not (feeder.error or ended):
            return False
        if feeder.fed_until - self.started_at > FURTHER:
            self.failures = 0
        if self.failures >= FAILURES or since < AGAIN * 2 ** self.failures:
            return False
        self.failures += 1
        return True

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
        if online(path):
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
        self.sound, self.sound_at = None, 0.0  # for _moving() too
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
    def _keep():
        """Before anything is written to the settings: another version may begin with other values, for those who come to it alone."""
        addon = xbmcaddon.Addon(ADDON_ID)
        try:
            kept = firsts.keep(addon, *(xbmcvfs.translatePath(addon.getAddonInfo(name)) for name in ("path", "profile")))
            if kept:
                log("settings kept as they were: %s" % " ".join(kept))
        except Exception as err:  # noqa: BLE001 - as this version begins, rather than no service
            log("the settings of before cannot be read: %s" % err, xbmc.LOGERROR)

    def _speak(self):
        """« Language » is Kodi's own until another is chosen (words.follow()), and Kodi's window « Configure » speaks it too."""
        self.heard_at, addon, name = time.monotonic(), xbmcaddon.Addon(ADDON_ID), xbmc.getLanguage()
        try:
            if name != self.tongue:
                self.kodis = ours(self._ask("Settings.GetSettingValue", setting="locale.language").get("value"))
                self.tongue = name
            changed = follow(addon, self.kodis)
            if changed:
                log("language: %s, as Kodi" % changed)
            tell(addon, xbmcgui.Window(HOME))
        except Exception as err:  # noqa: BLE001 - the language as it is, rather than no service
            log("language not followed: %s" % err, xbmc.LOGERROR)

    def _headphones(self):
        """The view for headphones is there while Kodi plays for them, and only then: the setting is Kodi's own, never chosen here."""
        self.asked_at = time.monotonic()
        try:
            value = self._ask("Settings.GetSettingValue", setting=HEADPHONES).get("value")  # no such setting in some Kodis: the room
            on = value is True
            addon = xbmcaddon.Addon(ADDON_ID)
            if addon.getSettingBool("kodi_binaural") != (value is not None):  # the view's settings are there only where Kodi has it
                addon.setSettingBool("kodi_binaural", value is not None)
            if self.settings is not None and self.settings.binaural == on:
                return
            if addon.getSettingBool("binaural") != on:
                addon.setSettingBool("binaural", on)
                log("the view %s, as Kodi's sound" % ("for headphones" if on else "of the room"))
        except Exception as err:  # noqa: BLE001 - the view as it is, rather than no service
            log("Kodi's sound for headphones not followed: %s" % err, xbmc.LOGERROR)

    @staticmethod
    def _ask(method, **params):
        request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        return json.loads(xbmc.executeJSONRPC(json.dumps(request))).get("result", {})

    def _ask_player(self, name):
        """One of its properties, None while it is still opening its streams."""
        return self._ask("Player.GetProperties", playerid=1, properties=[name]).get(name)

    def _active_stream(self):
        return (self._ask_player("currentaudiostream") or {}).get("index")

    def _has_heights(self, marks=HEIGHTS):
        """Whether a track that may be shown is Atmos or DTS:X, known before any of it is decoded."""
        if self.settings.prefer_truehd:
            streams = self._ask_player("audiostreams") or []
        else:
            streams = [self._ask_player("currentaudiostream") or {}]
        return any(mark in each.get("codec", "") for each in streams for mark in marks)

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
        self.scene = Scene(self.channels, self.settings.layout, self.settings.mixed)
        self.scene.whole, self.scene.asked = bool(self._dome()), self.started_at
        self.count = Count()
        self._drop_leaving()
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
        if self.survey_at and (self.overlay or not self.sounding) and time.monotonic() > self.survey_at:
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
            self._drop_leaving()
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
        for overlay in filter(None, (self.overlay, self.leaving)):
            overlay.hear(self.feeder.events)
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
            self._leave_overlay()  # objects were found meanwhile
        if self.overlay and self.own_sound and self.analysis.crowds is not None and self.overlay.view.crowded != self._crowded():
            self._close_overlay()  # who draws the picture beside it has changed
        if self.overlay is None:
            if not ready or not xbmc.getCondVisibility(FILM_WINDOW):
                return
            if self.own_sound and self.analysis.crowds is None and time.monotonic() - self._asked_at() < DECIDED:
                return  # how large it may be is not known yet
            if self.sounding:  # else the room is only on the web page: nothing on the TV
                if self._mapped() and _has_objects(self.feeder) and not (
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
            if ready:
                self.overlay.high = self._sounds_high()
            self.overlay.draw(self.scene, now, self.clock.held)
        if self.leaving:
            if self.overlay and not getattr(self.overlay, "waits", False):
                self._drop_leaving()  # that one is there now
            else:
                self.leaving.draw(self.scene, now, self.clock.held)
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
            "always": self.settings.always, "high": self._sounds_high(),
            "marks": self.settings.object_lines,
            "alone": bool(getattr(self.overlay, "alone", False) if self.overlay else self.settings.only_objects
                          and self.scene.complete(GUESS_AFTER) and self.scene.more_than_channels()),
            "bass": self.scene.has_bass(),
            "seat": self.settings.seat, "mixed": self.settings.mixed, "sizes": self.settings.sizes,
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
            # The binaural view, in place of the room and of the heat map, or None: the page draws it too
            "binaural": {"view": self.settings.dome, "look": self.settings.dome_look, "listener": self.settings.listener,
                         "headphones": self.settings.headphones, "layers": self.settings.dome_layers} if self.settings.dome else None,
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
        """What a web page's play bar asks, checked again here: the video paused or played on, sought
        to a film time, as with the remote, or a few pictures further or back. Nothing while no video plays."""
        try:
            wish = player_wish(wish)
        except ValueError:
            return
        if not self.player.isPlayingVideo():
            return
        try:
            if "step" in wish:
                if not self.steps.busy:
                    self.steps.sought, self.seeks = 0, self.player.seeks
                    if not self.player.paused and xbmc.getCondVisibility("Player.Paused"):  # since before this add-on
                        self.player.paused = True
                    log("%d pictures %s from the web page" % (abs(wish["step"]), "further" if wish["step"] > 0 else "back"))
                self.steps.add(wish["step"], self._rate())
                return
            self.steps.cancel()  # whatever was under way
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
        if self.settings.dome:  # the binaural view has none: the page shows the film's own channels
            return None
        layout = self.settings.layout
        if getattr(self, "_layout_sent", (None,))[0] is not layout:
            self._layout_sent = (layout, layout.told())
        return self._layout_sent[1]

    def _asked_at(self):
        """When the room was asked for: by hand, or as the film came up."""
        return max(self.wanted_at, self.opened_at)

    def _mapped(self):
        """Whether a heat map is wanted in place of balls and cubes: one of one's own views says so itself."""
        return self.own_sound["shows"] == "heat" if self.own_sound else self.settings.heat

    def _heat(self):
        """The heat map to show in place of balls and cubes, None for those."""
        if not self._mapped():
            return None
        self.objects = self.objects or self.scene.has_objects()  # after a seek they come back one by one
        return self.settings.object_heat if self.objects else self.settings.flat_heat

    def _dome(self):
        """The binaural view shown in place of the room (dome.VIEWS), None for the room: only the graphics chip draws it."""
        return None if stageoverlay.failed else self.settings.dome

    def _view(self):
        """How the settings want the room on the TV, and where: in a box among others in one of one's own views."""
        st, own = self.settings, self.own_sound
        placed = {"after": None if stageoverlay.failed else self.leaving} if not own else {"box": own["box"], "beside": own["beside"], "ground": own["ground"], "black": own["black"], "edged": own["edged"], "crowded": self._crowded(),
                                     "words": boards.words_of(sayer(xbmcaddon.Addon(ADDON_ID)), own["named"])}
        if self._dome():
            return View(st.corner, st.size, st.opacity, st.listener, rounded=st.rounded, layout=st.layout, screen=0.0,
                        edge=st.edge, dome=st.dome, headphones=st.headphones, **placed)
        return View(st.corner, st.size, st.opacity, st.seat, st.seat_kind, rounded=st.rounded, layout=st.layout,
                    screen=st.screen, room=st.room_opacity, grid=st.grid, edge=st.edge, inside=st.inside,
                    logo_opacity=st.logo_opacity, channels_opacity=st.channels_opacity, **placed)

    def _heat_colours(self):
        """The heat map's palette, as heat.palette() takes it: a name, or ["custom", its colours]."""
        st = self.settings
        return ["custom", list(st.heat_custom)] if st.heat_colours == "custom" else st.heat_colours

    def _make_overlay(self):
        use_room(self.settings.room, self.settings.frame, self.settings.tall, self.settings.view)
        set_ball_colours(self.settings.balls)
        set_speaker_colours(self.settings.loudness)
        self.scene.whole = bool(self._dome())  # there the fixed channels of an Atmos film are objects as the others
        if self.own_sound and not self.own_sound["box"]:
            st = self.settings
            return BesideOverlay(st.media, self._view(), st.balls, st.loudness, log, look=self._heat(), offset=st.offset)
        if self._heat():
            st = self.settings
            if stageoverlay.failed:
                return HeatOverlay(st.media, self._view(), self._heat(), self._heat_colours(), log, st.heat_room)
            return HeatStageOverlay(st.media, self._view(), self._heat(), self._heat_colours(), st.balls, st.loudness, log,
                                    room=st.heat_room, offset=st.offset)
        if self._dome():
            st = self.settings
            return DomeOverlay(st.media, self._view(), st.dome_look, st.object_lines, st.balls, st.loudness, log, sizes=st.sizes,
                               offset=st.offset, layers=st.dome_layers)
        if not stageoverlay.failed:  # all that moves as one picture, by the graphics chip
            st = self.settings
            return StageOverlay(
                st.media, self._view(), self._cubes(), st.lines, st.object_lines, st.wave, st.stands, st.always,
                st.balls, st.loudness, log, alone=st.only_objects, high=self._sounds_high(), sizes=st.sizes, offset=st.offset)
        return Overlay(
            self.settings.media, self._view(), self._cubes(), self.settings.lines,
            alone=self.settings.only_objects, object_lines=self.settings.object_lines, wave=self.settings.wave,
            stands=self.settings.stands, always=self.settings.always, high=self._sounds_high(),
        )

    def _cubes(self):
        """What the speakers look like in this film."""
        if self.settings.cubes != "heights":
            return self.settings.cubes
        return "glass" if self._immersive() else "solid"

    def _immersive(self):
        """Whether this film's sound is immersive, not multichannel."""
        if self.heights is None:
            self.heights = self._has_heights()
        return bool(self.heights or _has_objects(self.feeder))

    def _sounds_high(self):
        """Whether this film has anything for the speakers up high: always shown (« Enceintes au repos »),
        they are not with multichannel sound."""
        return self._immersive() or self.scene.has_high()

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
