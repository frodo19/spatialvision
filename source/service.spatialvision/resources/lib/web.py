"""The 3D view as a web page, for a tablet, a phone or a PC of the home network: nothing to install there.

Kodi starts this in a process of its own, as it does painter.py. It serves the page and, while one is
open, tells it many times a second where all is in the room, a little ahead of the film. The page draws
the room itself, and shows each moment when its time comes, by a clock it keeps in step with this one.

  python3 web.py <options, as JSON>

Kodi tells it on its input, as pickles, the film's sounds, what time it is in the film, what the
title says, whether the room is shown on the TV and whether that is remembered from one video to the
next. It answers with lines of JSON: how many pages are open, what to put in Kodi's log, and whether a
page asks for the room on the TV or not, or to remember that or not.

Only the home network may ask: a page from anywhere else is turned away. Nothing comes from the
internet, the page's drawing included.

A page that shows a heat map works it out itself, as the TV does (heat.js): it says which ones when it
comes in, and is then told with each moment what they need of the sounds, worked out here as the TV's
heat maps have it: as the listener's speakers play the film (scene.Layout.for_heat(), the room told in
"heatroom"), or the original mix in today's 7.1.4. Nothing of the kind is worked out while no page
wants it.

A page also has the speaker layout window of the add-on's settings (layoutwindow.py), in Kodi's words:
Kodi tells what it needs (speakers_told), and what a page saves there is written in the add-on's
settings as that window writes them (save_layout), checked first against scene.py's tables. The viewer
then reads its settings again, as after Kodi's own dialog: the TV and every page follow.

The same for the rest of the add-on's settings a page may change (OPTIONS): the look of the room, the 3D
view's window on the TV, the sound. Kodi tells the pages what they are now (options_told) and its words
for them (options_fixed); a page sends one or several of them, checked one by one (options_wish), and
Kodi writes those that differ (save_options).

The page is one: it shows the 3D view, the picture's analysis, the playback info or any of their parts, as its views have them, and
a play bar under all. /picture and /infos are the same page, opened there the first time, then as it was left. It only asks for
what it shows.

One's own views (views.py) are kept in Kodi, for all pages: a page that saves some sends them all, Kodi keeps them and tells every
page ("views", with which small pictures of them there are: /views/<a view's id>.png).

The 3D view is told to a page that asks for /events. One that shows nothing of the sound asks for /events?light: it is told the
rest, the "play" event of the play bar (any video, whatever its sound), "shown" (what is over the video, and what may be), the
settings, but none of the "moments", and nothing of the sound is worked out in Kodi for it alone.

The picture's analysis (picture.py): the page asks again and again for the picture of the video, read here from the box as it comes
(capture.py), and measures and draws it all itself (picture.js). Kodi tells what the video says of itself. Nothing is read while no
page asks.

« Infos de lecture »: infos.js lays out what infofacts.py has written, in that page's language, as the panel over the
video has it, about once a second. Nothing of it is looked at while no page asks.

/versions tells what is new in this version of the add-on and in those before (resources/versions.json).
"""

import bisect
import collections
import contextlib
import ipaddress
import json
import math
import os
import pickle
import queue
import re
import select
import shutil
import struct
import subprocess
import sys
import threading
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

import atonce
import ending
import fastcores
from clock import Display, FilmClock, Seen, Told

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.normpath(os.path.join(HERE, "..", "web"))
MEDIA = os.path.normpath(os.path.join(HERE, "..", "media"))
VERSIONS = os.path.normpath(os.path.join(HERE, "..", "versions.json"))

STEP = 1 / 30.0  # seconds of film between two moments told to the pages: they draw what is in between
AHEAD = 0.45  # seconds of film told ahead of it, at most
SURE = 0.16  # seconds that have to be known after a moment to tell where all is, see path.HALF
LEAST = 0.15  # seconds told ahead at least, be it known for sure or not: it has to get there in time
KEPT = 1.0  # seconds of film kept for a page that comes in
# Kodi's time comes a little unevenly: taken as it is, the pages would go back and forth in the film.
EASE = 1.0  # seconds over which the time told is followed
SNAP = 0.3  # seconds of difference from where it is going that call for a jump: no unevenness is that much
LOOK = 0.08  # seconds between two looks at what to tell the pages
EVERY = 0.04  # seconds between two news from Kodi, at most as often
STILL = 0.5  # the same while the film is held, at least as often
QUIET = 2.5  # seconds without news after which nothing is on any more
ALIVE = 15.0  # seconds after which a page is told something, be it nothing
WAITING = 40  # messages a page may lag behind before it is let go
PIPE = 1 << 20  # bytes that may wait for it
AGAIN = 5.0  # seconds until the process is started once more, should it have stopped
TYPES = {
    ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8", ".glsl": "text/plain; charset=utf-8", ".mp4": "video/mp4", ".png": "image/png", ".jpg": "image/jpeg", ".svg": "image/svg+xml", ".webmanifest": "application/manifest+json",
}
# Tailscale and some other VPNs give such addresses: through one, the home network is there from afar.
SHARED = ipaddress.ip_network("100.64.0.0/10")
# The heat maps a page may show: for a film with objects, and for one without.
OBJECT_HEATS, FLAT_HEATS = ("fog", "dots"), ("sheet", "balls")
LONGEST = 0.1  # fog.LONGEST: the fog is told in steps no longer than that
ADDON_ID = "service.spatialvision"
LOOK_AGAIN = 1.0  # seconds between two looks at the speakers' settings, while a page is open
LOOKING = 3.0  # seconds without being asked for the picture after which no page looks at it any more
PICTURE, SHARP = (960, 540), (1440, 810)  # what is read of it (capture.py): the larger one takes more of the box's work
NEWS = 1.5  # seconds a page of the playback info waits for something new, at most
SLOW = 0.03  # seconds between two pictures of a video, at least, for the larger one to be read
# How a page is given it, by what it can have (Hub.look()): (how its points are told, how wide and high, how rough a JPEG
# is, one picture in how many). From 25 million bits a second down to half of one.
GIVEN = (("jpeg", SHARP, 2, 1), ("jpeg", PICTURE, 2, 1), ("jpeg", PICTURE, 3, 1), ("jpeg", (640, 360), 4, 1), ("jpeg", (480, 270), 5, 1),
         ("jpeg", (480, 270), 5, 2), ("jpeg", (384, 216), 6, 4))
HALF = PICTURE[0] // 2, PICTURE[1] // 2
# And without JPEGs, which not every box makes, nor every browser takes apart on the side: from 300 million on.
PLAIN = (("bgr", PICTURE, 0, 1), ("420", PICTURE, 0, 1), ("bgr", HALF, 0, 1), ("420", HALF, 0, 1), ("420", HALF, 0, 2), ("420", HALF, 0, 4), ("420", HALF, 0, 4))
AT_ONCE, FASTER = 3.0, 4.0  # seconds of the film a page has at once, and how much faster than it is shown the next ones come
UNREAD = 60.0  # seconds a page may leave the film unread, as while it is paused
RESTING = 0.25  # seconds until a page that has the film itself (film.py) is told how it goes, at least as often
SHOTS = 5  # pictures of the video kept for the pages: one held up for a moment still has them all
SHOT = 0.25  # seconds a page that has them all waits for another
GONE = 1.0  # seconds without being asked after which no more are read
UNSEEN = 0.1  # seconds between two of them while the pages are but hidden, for their numbers alone
CHOICE = ("floor", "behind", "subwoofers", "pairs", "style", "marks", "wave")  # what a page's speaker window saves


class Web:
    """The process, as seen from Kodi."""

    def __init__(self, port, log):
        import fcntl  # not on every system: the process itself is tried on a PC, too

        self.port, self._log = port, log
        self.pages, self.gone, self.failed = 0, False, False
        self._started = time.monotonic()
        self._era, self._fresh, self._events = 0, True, []
        self._sent, self._info, self._held, self._idle = 0.0, None, None, True
        self._tv = None  # whether the room is on the TV, as last told
        self._remember = None  # whether that is kept from one video to the next, as last told
        self.wishes = []  # what the pages asked for meanwhile: the room on the TV, or not
        self.remember_wish = None  # and the last they asked of the setting that keeps it, if any
        self.player_wishes = []  # what their play bar asked meanwhile: {"pause": bool}, {"seek": seconds} or {"step": pictures}
        self.light = 0  # how many more are open that show nothing of the sound: not in `pages`
        self.show_wishes = []  # which view they asked for over the video, None for none
        self.views_wishes, self._views = [], None  # one's own views as they saved them, all of them each time; as they were told last
        self._play = self._play_clock = self._shown = None  # what they were told last of what plays, its time (clock.Told), what is shown
        self._speakers, self._speakers_at = None, 0.0  # what the speaker windows were told last, and when
        self._fixed = None  # what of that never changes while Kodi runs: the tables, Kodi's words
        self._options = None  # the settings a page may change (OPTIONS), as the pages were told last
        self.picture_pages = 0  # whether a page shows the picture's analysis
        self.picture_wishes = []  # what they asked for meanwhile: the analysis over the video, or not
        self._picture = None  # what they were told last of the video
        self.infos_pages = ()  # the languages of the pages that show the playback info
        self.infos_wishes = []  # what they asked for meanwhile: the same over the video, or not
        self._infos = None  # what they were told last
        self.picture_light = False  # whether one wants what Dolby Vision's second layer adds (secondlayer.py)
        self._film_path = self._film_clock = self._door = None  # and of its file, see film()
        self._lights = 0  # the last of those that they were told
        self._left = b""
        env = {name: value for name, value in os.environ.items() if not name.startswith("PYTHON")}
        self._proc = subprocess.Popen(
            ["nice", "-n", "5", shutil.which("python3") or "/usr/bin/python3", os.path.abspath(__file__),
             json.dumps({"port": port})],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0, env=env,
        )
        for pipe in (self._proc.stdin, self._proc.stdout):
            os.set_blocking(pipe.fileno(), False)
        try:
            fcntl.fcntl(self._proc.stdin, 1031, PIPE)  # F_SETPIPE_SZ
        except OSError:
            pass

    def due_again(self):
        """Whether to start it once more: it stopped, though not because its port was taken."""
        return self.gone and not self.failed and time.monotonic() - self._started > AGAIN

    def restart(self, sought=True):
        """All it was told has changed; after a seek, what it told the pages so far is of no use either."""
        self._fresh = True
        if sought:
            self._era += 1

    def hear(self, events):
        if self.pages:
            self._events.extend(events)

    def tell(self, scene, now, at, held, info):
        """What is new: `now` is the film's time at `at`, on the monotonic clock this process shares."""
        self.poll()
        if not self.pages:
            self._fresh, self._events = True, []
            return
        sent = time.monotonic()
        if sent - self._sent > QUIET / 2:
            # Nothing told for a while (Kodi held up by a screenshot, a busy moment, the room not ready): the
            # process may have let it all go (Hub.tick, QUIET). What is new alone would then be of no use.
            self._fresh = True
        still = held and (now,)  # where it is held: told at once when that changes, one picture further
        news = {}
        if info != self._info or self._fresh:
            news["info"] = self._info = info
        if not news and still == self._held and sent - self._sent < (STILL if held else EVERY):
            return
        news.update(era=self._era, seen=now, at=at, held=held)
        if self._fresh:
            news["scene"] = scene  # all it has heard is in there
        elif self._events:
            news["events"] = self._events
        self._send(news)
        self._fresh, self._events, self._held, self._sent, self._idle = False, [], still, sent, False

    def tv(self, shown):
        """Whether the room is on the TV: told when it changes."""
        if shown != self._tv:
            self._tv = shown
            self._send({"tv": shown})

    def remember(self, on):
        """Whether the room stays shown or hidden from one video to the next: told when it changes."""
        if on != self._remember:
            self._remember = on
            self._send({"remember": on})

    def picture(self, told):
        """What the pages of the picture's analysis need to know of the video: told when it changes."""
        if told != self._picture:
            self._picture = told
            self._send({"picture": told})

    def infos(self, told):
        """What the pages of the playback info show (infos.Infos.tick()): told when it changes."""
        if told != self._infos:
            self._infos = told
            self._send({"infos": told})

    def shown(self, told):
        """Which view is over the video, and which there are to choose from: told when it changes."""
        if told != self._shown:
            self._shown = told
            self._send({"shown": told})

    def views(self, told):
        """One's own views, {"views": as views.py has them, "pictures": {a view's id: its small picture's file}}: told when they
        change."""
        if told != self._views:
            self._views = told
            self._send({"views": told})

    def play(self, facts, told=0.0, paused=False):
        """What plays, whatever its sound, for the pages' play bar: `facts`, None if no video does, and Kodi's time `told`. Told
        when one of them changes, and the time when it is not what they go by."""
        if facts is None:
            self._play_clock = None
            if self._play != {"on": False}:
                self._play = {"on": False}
                self._send({"play": self._play})
            return
        at = time.monotonic()
        if self._play_clock is None:
            self._play_clock = Told(Seen(FilmClock(), Display()))
        news = self._play_clock.news(told, at, paused)
        if news or facts != self._play:
            self._play = facts
            film, since, held = self._play_clock.last
            self._send({"play": dict(facts, on=True, held=bool(held), at=round(film, 4), when=round(since, 4))})

    def film(self, path, told=0.0, paused=False, open_it=None, buffer=None, codec="", disc=None):
        """What plays, for the pages of the picture's analysis that can have it whole (film.py): where it is, `path` or
        None, and its time, told when it is not what they go by. `open_it`: how Kodi opens it; `buffer`(path): how many bytes
        of it Kodi keeps in its memory if it is streamed, else 0; `codec`: as Kodi calls its video's, "" until it knows; `disc`:
        the Blu-ray that is, if it is one (filmdisc.DiscFilm)."""
        import film

        kind = film.kind_of(codec) if path else None
        what = path and (path, kind, disc and disc.playlist)
        if what != self._film_path:
            self._film_path, self._film_clock = what, Told(Seen(disc and disc.clock or FilmClock(), Display(), still=True))
            if self._door:
                self._door.close()
                self._door = None
            where, self._door = film.place_of(path, kind, open_it, buffer(path) if kind and buffer else 0, disc)
            self._send({"film": where})
            if path is None:
                self._send({"film_clock": None})
        if path is None:
            return
        news = self._film_clock.news(told, time.monotonic(), paused)
        if news:
            self._send({"film_clock": news})

    def lights(self, number, scenes):
        """What Dolby Vision's second layer adds, scene after scene (secondlayer.Lights), if there is something new of it."""
        if number != self._lights:
            self._lights = number
            self._send({"lights": [number, scenes]})

    def idle(self):
        """Nothing is shown any more."""
        self._fresh, self._events, self._held = True, [], None
        if self.pages and not self._idle:
            self._send({"idle": True})
        self._idle = True

    def _send(self, news):
        data = pickle.dumps(news, 4)
        data = struct.pack("<I", len(data)) + data
        try:
            if os.write(self._proc.stdin.fileno(), data) != len(data):
                raise BlockingIOError
        except OSError as err:
            self.gone = True
            self._log("the web page's process stopped: %s" % err)

    def poll(self):
        """Take what it said meanwhile."""
        while not self.gone:
            try:
                data = os.read(self._proc.stdout.fileno(), 1 << 16)
            except BlockingIOError:
                break
            if not data:
                self.gone = True
                break
            *lines, self._left = (self._left + data).split(b"\n")
            for line in lines:
                told = json.loads(line)
                if "log" in told:
                    self._log(told["log"])
                if told.get("failed"):
                    self.failed = True
                if "tv" in told:
                    self.wishes.append(bool(told["tv"]))
                if "remember" in told:
                    self.remember_wish = bool(told["remember"])
                if "player" in told:
                    self.player_wishes.append(told["player"])  # checked again by Kodi's side (player_wish)
                if "show" in told:
                    self.show_wishes.append(told["show"])  # the same (show_wish)
                if "views" in told:
                    self.views_wishes.append(told["views"])  # the same (views.wish)
                if "picture" in told:
                    self.picture_wishes.append(bool(told["picture"]))
                if "picture_pages" in told:
                    if told["picture_pages"] and not self.picture_pages:
                        self._speakers_at = 0.0
                    self.picture_pages = told["picture_pages"]
                if "infos" in told:
                    self.infos_wishes.append(bool(told["infos"]))
                if "infos_pages" in told:
                    if not self.infos_pages:
                        self._speakers_at = 0.0
                    self.infos_pages, self._infos = tuple(told["infos_pages"]), None
                if "picture_light" in told:
                    self.picture_light = bool(told["picture_light"])
                if "layout" in told:
                    self._save_layout(told["layout"])
                if "options" in told:
                    self._save_options(told["options"])
                if "pages" in told:
                    if told["pages"] and not self.pages:
                        self._fresh = True
                        self._speakers_at = 0.0  # what the settings are now, at once
                    self.pages = told["pages"]
                if "light" in told:
                    if told["light"] and not self.light:
                        self._speakers_at = 0.0
                    self.light = told["light"]
                if told.get("first"):  # nobody was told meanwhile what plays, nor what is shown
                    self._play = self._shown = None
        self._look_at_speakers()

    def _look_at_speakers(self):
        """While a page is open, now and then: the speakers' settings, told to the pages when they changed
        (Kodi's own window may have changed them too)."""
        at = time.monotonic()
        if self.gone or not (self.pages or self.light or self.picture_pages or self.infos_pages) or at - self._speakers_at < LOOK_AGAIN:
            return
        self._speakers_at = at
        try:
            import xbmcaddon

            addon = xbmcaddon.Addon(ADDON_ID)
            if self._fixed is None:
                self._fixed = fixed_words(addon)
            told, options = speakers_told(addon, self._fixed), options_told(addon)
        except Exception as err:  # noqa: BLE001 - the rest goes on; told in Kodi's log once
            if self._speakers is not False:
                self._log("web page: the speaker layout cannot be shown: %s: %s" % (type(err).__name__, err))
            self._speakers = False
            return
        if told != self._speakers:
            self._speakers = told
            self._send({"speakers": told})
        if options != self._options:
            self._options = options
            self._send({"options": options})

    def _save_layout(self, wish):
        """What a page's speaker window saved: written in the add-on's settings, as Kodi's window does."""
        try:
            import xbmcaddon

            text = save_layout(xbmcaddon.Addon(ADDON_ID), wish)
        except Exception as err:  # noqa: BLE001 - nothing written then
            self._log("web page: the speaker layout was not saved: %s: %s" % (type(err).__name__, err))
            return
        self._log("speaker layout %s, from the web page" % text)
        self._speakers_at = 0.0  # told to all pages at once

    def _save_options(self, wish):
        """The settings a page changed: written in the add-on's, as Kodi's own windows do."""
        try:
            import xbmcaddon

            written = save_options(xbmcaddon.Addon(ADDON_ID), wish)
        except Exception as err:  # noqa: BLE001 - the others, if any, are as they were
            self._log("web page: the settings were not saved: %s: %s" % (type(err).__name__, err))
            return
        if written:
            self._log("settings changed from the web page: %s" % ", ".join(written))
        self._speakers_at = 0.0  # told to all pages at once

    def close(self):
        if self._door:
            self._door.close()
        try:
            self._proc.stdin.close()  # its sign to leave
        except OSError:
            pass
        ending.dismiss(self._proc)
        self._proc.stdout.close()


class Hub:
    """The process itself: what Kodi told, and the pages it tells."""

    def __init__(self, say, version=""):
        self._say, self.version = say, version
        self.lock = threading.RLock()
        self.pages = []  # a queue for each, of what is to be sent to it
        self.slight = []  # the same for those that show nothing of the sound
        self.playing = self.shown = None  # what plays and which view is over the video, as Kodi last told
        self.views, self.view_files = None, {}  # one's own views, as the pages are told; {a view's id: its small picture's file}
        self._silent = False  # whether Kodi's log has been told that there is no history of the versions to read
        self.scene = None
        self.era = None
        self.clock = None  # (film time, this computer's monotonic time then, whether held)
        self.info = {}
        self.idle = True
        self.tv = None  # whether the room is on the TV, None until Kodi tells
        self.remember = None  # and whether that is kept from one video to the next, the same
        self.speakers = None  # what the speaker layout window needs, as Kodi last told (speakers_told)
        self.options = None  # the settings a page may change, as Kodi last told (options_told)
        self.news_at = 0.0
        self.moments = collections.deque()  # (film time, what was told of it)
        self._next = None  # the film time of the next moment to tell
        self._held = None  # the one told while the film is held
        self._told = 0.0  # when the pages were last told something
        self.wants = {}  # by page: the heat maps it shows, (with objects, without, in the listener's room), if any
        self.objects = False  # whether the film has objects, once it had some
        # The scenes as the heat maps know them, by whether in the listener's room (else today's 7.1.4 of the
        # original mix): (it, the scene it follows). And the film time of the last of its volumes told.
        self._copies, self._grids = {}, {}
        self._ways = {}  # and the comets' ways (heat.Ways), by the same
        self.heat_room = None  # the listener's room as the heat maps know it, as the pages are told (heat_room_told)
        self._heat_at = None  # the film time of the last moment told for the heat maps
        self.picture = {"state": "wait"}  # what Kodi last told of the video, for the picture's analysis
        self._asked = None  # when a page last asked for the picture, None while none does
        self.infos, self._infos = {"state": "wait"}, 1  # what Kodi last told of the playback, and how many times it did
        self._readers = {}  # when a page of that last asked, by language
        self.lights, self._lit = None, None  # what Dolby Vision's second layer adds, [a number, scenes]; when a page last asked for it
        self._looked = 0.0  # and for one that the box has to read
        self._film, self._film_clock = None, None  # where the file of what plays is (film.open_told), and its time as `clock`
        self._films, self._filmed = 0, None  # how many it was told of: a Blu-ray has many under one name; and the last one
        self._streamed, self._streams = None, threading.Lock()  # what follows it if it is streamed (tapfilm.Streamed)
        self._shots, self._shot = collections.deque(maxlen=SHOTS), 0  # the last pictures read, (number, it, when, every, step)
        self._news, self._reading, self._why = threading.Condition(), False, ""  # another came; one reads them; why there is none
        self._lessers, self._lessening = {}, threading.Lock()  # what makes them smaller (filters.Lesser), None where there is none
        self._lookers = {}  # by page that looks at them: (when it last asked, for how much less, whether it reads JPEGs, whether it is hidden)
        self._long = None  # the video of which they take longer to read than the others do: one of half pictures, 50 a second
        self._fine = True  # whether this box makes JPEGs of the video's own numbers (capture.Camera)
        self.device = self.beat = None  # a file of pictures in place of the box's, and its count of them, for the tests

    # ---- from Kodi
    def hear(self, news):
        if "tv" in news:  # not news of the film
            self.tv = news["tv"]
            self.send("tv", {"on": self.tv})
            return
        if "play" in news:  # that is for the play bar alone
            self.playing = news["play"]
            self.send("play", self.playing)
            return
        if "shown" in news:
            self.shown = news["shown"]
            self.send("shown", self.shown)
            return
        if "views" in news:
            self.view_files = news["views"]["pictures"]  # under another name each time one changes: the pages need no more to know it
            self.views = {"views": news["views"]["views"], "pictures": {one: os.path.basename(path)[:-4] for one, path in self.view_files.items()}}
            self.send("views", self.views)
            return
        if "remember" in news:  # nor this
            self.remember = news["remember"]
            self.send("remember", {"on": self.remember})
            return
        if "speakers" in news:  # nor the speakers' settings
            self.speakers = news["speakers"]
            self.send("speakers", self.speakers)
            return
        if "picture" in news:  # nor what the picture's analysis needs
            if news["picture"].get("film") != self.picture.get("film"):
                with self._news:
                    self._shots.clear()
            self.picture = news["picture"]
            return
        if "infos" in news:
            self.infos, self._infos = news["infos"], self._infos + 1
            return
        if "film" in news:  # the file itself, for the same pages
            with self._streams:
                if self._streamed and news["film"] != self._film:
                    self._streamed.close()
                    self._streamed = None
                self._film = news["film"]
                if self._film and self._film != self._filmed:  # not for a page that was away for a while
                    self._filmed = self._film
                    self._films += 1
            return
        if "lights" in news:
            self.lights = news["lights"]
            return
        if "film_clock" in news:
            self._film_clock = news["film_clock"]
            return
        if "options" in news:  # nor the other settings
            self.options = news["options"]
            self.send("options", self.options)
            return
        self.news_at = time.monotonic()
        if news.get("idle"):
            self._rest()
            return
        if "scene" in news:
            self.scene = news["scene"]
        elif "events" in news and self.scene is not None:
            self.scene.feed(collections.deque(news["events"]))
        if "info" in news:
            if news["info"].get("title") != self.info.get("title"):
                self.objects = False  # another film
            self.info = news["info"]
            room = self.info.get("room")
            if room:  # where the balls are depends on it (scene.Layout.drawn()); this process draws none itself
                import scene as s
                s.use_room(room["name"], room["frame"], room["tall"])
            self.send("info", self.info)
        if self.scene is not None:  # « Placement »: the balls where the film has them, or where the speakers are
            # The binaural view shows them where the film has them, and the fixed channels of an Atmos film as objects too
            self.scene.whole = bool(self.info.get("binaural"))
            self.scene.mixed = self.scene.whole or bool(self.info.get("mixed"))
        fresh = news["era"] != self.era or self.idle
        if fresh:
            with self.lock:  # a page may be coming in
                self.era, self.idle = news["era"], False
                self.moments.clear()
                self._next = self._held = self._heat_at = None
                self.send("era", {"era": self.era})
        told, at, held = news["seen"], news["at"], news["held"]
        seen = told
        if self.clock and not fresh and not held and not self.clock[2] and at >= self.clock[1]:
            going = self.clock[0] + at - self.clock[1]  # where the film is by the clock so far
            if abs(told - going) < SNAP:
                seen = going + (told - going) * (1.0 - math.exp((self.clock[1] - at) / EASE))
        self.clock = (seen, at, held)
        if self.scene is not None:
            self.scene.advance(min(seen, told))  # else it knows of nothing yet, after a seek

    def _rest(self):
        if not self.idle:
            self.idle, self.scene, self.clock = True, None, None
            self.objects, self._copies, self._ways, self._heat_at = False, {}, {}, None
            self.moments.clear()
            self.send("idle", {})

    def now(self):
        """The film's time at this moment."""
        seen, at, held = self.clock
        return seen if held else seen + time.monotonic() - at

    # ---- to the pages
    def tick(self):
        """Tell the pages what comes next."""
        if self._asked is not None and time.monotonic() - self._asked > LOOKING:
            with self.lock:
                self._asked = None
                self._say(picture_pages=0)
        if self._readers and time.monotonic() - min(self._readers.values()) > LOOKING:
            with self.lock:
                self._readers = {language: at for language, at in self._readers.items() if time.monotonic() - at <= LOOKING}
                self._say(infos_pages=sorted(self._readers))
        if self._lit is not None and time.monotonic() - self._lit > LOOKING:
            self._lit = None
            self._say(picture_light=0)
        if self.idle:
            return
        if time.monotonic() - self.news_at > QUIET:
            self._rest()
            return
        scene = self.scene
        if not self.pages or scene is None or not scene.complete():
            return
        now = self.now()
        seen, _, held = self.clock
        if held:
            if self._held == seen:
                return
            times, self._held, self._next = [seen], seen, None
        else:
            self._held = None
            if self._next is not None and self._next > now + LEAST and time.monotonic() - self._told < LOOK:
                return  # a few at once cost less than one at a time
            self._told = time.monotonic()
            start = self._next
            if start is None or not now - 2 * STEP <= start <= now + AHEAD:
                start = (int(now / STEP) + 1) * STEP
            until = max(now + LEAST, min(now + AHEAD, scene.known - SURE))
            times = []
            while start <= until:
                times.append(start)
                start += STEP
            if not times:
                return
            self._next = start
        told = self._moments(scene, times)
        self.objects = self.objects or scene.has_objects()  # after a seek they come back one by one
        self._heat(scene, told)
        with self.lock:
            while self.moments and self.moments[0][0] < now - KEPT:
                self.moments.popleft()
            if held:
                self.moments.clear()
            self.moments.extend((moment["t"], moment) for moment in told)
            self.send("moments", {"era": self.era, "clock": self._clock(), "m": told, "objects": self.objects})

    def _clock(self):
        seen, at, held = self.clock
        return {"seen": round(seen, 4), "at": round(at, 4), "held": held}

    def _moments(self, scene, times):
        """Where all is at those film times, and how loud each speaker is."""
        import scene as s

        first, count = times[0], len(times)
        scene.advance(first)
        weighed = self.heat_scene(scene) if self.info.get("binaural") else scene  # there are no speakers: the film's own channels
        if weighed.weighed < times[-1]:
            weighed.weigh(times[-1])
        moving = self.info.get("marks") == "moving"
        ways = {}
        ears = [None] * count
        if self.info.get("binaural"):
            import dome
            ears = dome.told(scene, times)
        for index in scene.visible(first):
            if index < s.MAX_OBJECTS:
                ways[index] = (
                    [scene.place(index, when) for when in times],
                    scene.lights(index, first, STEP, count),
                    scene.stirs(index, first, STEP, count) if moving else None,
                    scene.jumps(index, first, times[-1] + 2 * STEP),
                )
        told = []
        for k, when in enumerate(times):
            seen, jumps = [], []
            for index, (places, lights, stirs, put) in sorted(ways.items()):
                place, light = places[k], lights[k][0]
                if place is None or light <= 0.0:
                    continue
                one = [index, round(place[0], 4), round(place[1], 4), round(place[2], 4), round(light, 3)]
                if stirs:
                    one.append(round(stirs[k], 2))
                seen.append(one)
                # Put elsewhere at once before the next moment: the page does not draw it on its way
                # there, as the TV does not.
                jump = next((at for at in put if when < at <= when + STEP + 1e-6), None)
                if jump is not None:
                    jumps.append([index, round(jump, 4)])
            large = scene.large(when) if self.info.get("sizes") else None
            levels = weighed.looks(when, 1)
            moment = {"t": round(when, 4), "o": seen, "s": [round(v, 1) for v in levels[0]] if levels else None}
            if jumps:
                moment["j"] = jumps
            if ears[k]:
                moment["h"] = ears[k]
            if large:
                moment["g"] = self._large(scene, large, when, {index: (lights[k][0], stirs[k] if stirs else 1.0) for index, (_, lights, stirs, _) in ways.items()})
            told.append(moment)
        return told

    def _large(self, scene, large, when, lights):
        """The sound that grows (swell.Large), as the TV draws it: whether around the head, its ball's place, tone, light and how much
        it is on its way, its globe's middle, reach and strength; and how much of each object is in it."""
        import scene as s
        import swell

        around = bool(self.info.get("binaural"))
        if around:
            middle, high, *globe = swell.on_dome(scene, large, when)
            tone = swell.tone(high)
        else:
            cube, ball, _ = s.CUBES.get(self.info.get("cubes"), s.CUBES["glass"])
            middle, *globe = swell.in_room(scene, large, when, cube, ball)
            tone = swell.tone(middle[2] / scene.peak)
        mine = [(light * (1.0 - (1.0 - large.parts[index]) ** 2), stir) for index, (light, stir) in lights.items() if index in large.parts]
        numbers = (*middle, tone, max((light for light, _ in mine), default=0.0), max((stir for _, stir in mine), default=0.0), *globe[0], *globe[1:])
        return [int(around), [round(number, 4) for number in numbers], [[index, round(part, 3)] for index, part in sorted(large.parts.items())]]

    # ---- for the pages that show a heat map
    def _heat(self, scene, told):
        """Add to these moments what the heat maps of the pages need, worked out as the TV does it."""
        looks = {(want[0] if self.objects else want[1], want[2]) for want in list(self.wants.values()) if want}
        if not looks:
            self._heat_at = None
            return
        copies = [(room, self.heat_scene(scene, room)) for room in sorted({room for _, room in looks})]
        for moment in told:
            scene.advance(moment["t"])  # as the TV's heat maps have it at each of their pictures
            for room, copy in copies:
                self.heat_moment(copy, moment, {look for look, mode in looks if mode == room}, room)
            self._heat_at = moment["t"]

    def heat_scene(self, scene, room=False):
        """The scene as the heat maps know it: the same sounds, volumes of its own. In the listener's room
        as the TV's heat maps have it (scene.Layout.for_heat()), or that of the original mix (scene.Mix)."""
        import scene as s

        made = self._copies.get(room)
        if made is None or made[1] is not scene or made[2] != s._TOP:  # that: another room drawn
            copy = s.Scene.__new__(s.Scene)
            copy.layout, copy.mixed = scene.layout.for_heat() if room else s.Mix(), False
            copy._times, copy._volumes = [], []
            made = self._copies[room] = (copy, scene, s._TOP)
            self._grids[room] = None
            if room:
                told = heat_room_told(copy.layout)
                if told != self.heat_room:  # told before the moments made with it
                    self.heat_room = told
                    self.send("heatroom", told)
        copy = made[0]
        copy.__dict__.update((name, value) for name, value in scene.__dict__.items()
                             if name not in ("layout", "mixed", "_times", "_volumes"))
        return copy

    def heat_moment(self, scene, moment, looks, room=False):
        """What one moment brings, at its film time `moment["t"]`: the pages step through them in order.

        "f", for the fog: [dB, who plays it] of each sound heard, for the step from the last moment to this
        one. Who: -1 for the subwoofers, [speaker, part of the power] if one speaker plays it alone
        (fog.one_speaker), else where it is heard from, [[x, y, z as shown, part of the power]] (where the
        film has it; in the listener's room, Layout.heard_from). "d", for the comets (heat.Comets, the
        setting's name being from before them): {"h": [[index, x, y, z as shown, dB]] of the heads, "w":
        [[index, [[k, x, y, z, dB]]]] of the looks new since the last moment (heat.Ways.follow), "n": 1 when
        their ways start anew}. "v", for the floor: [film time, the dB of each of today's speakers] of those
        weighed since the last moment, and "nw" when not all up to it are.

        In the listener's room (`room`, `scene` having it), "rf", "rd", "rv" and "rnw" the same, "rd" being
        where the film has them, as "d" (as the TV's comets are), and "rv" having the dB of the room's own
        speakers."""
        import fog
        import scene as s

        name = (lambda key: "r" + key) if room else (lambda key: key)
        layout = scene.layout
        when, last = moment["t"], self._heat_at
        if "fog" in looks:
            at = last + (when - last) if last is not None and 0.0 < when - last <= LONGEST else when
            aims, heard = set(layout.aims), []
            for index in scene.objects:
                level, place = scene.level(index, at), scene._source(index, at)
                if level <= s.SILENT_DB or not place:
                    continue
                who = -1 if place is s.SUBWOOFER else fog.one_speaker(layout, aims, place)
                if who is None:
                    heard_from = layout.heard_from(*place) if room else [(layout.drawn(*place), 1.0)]
                    who = [[*spot, part] for spot, part in heard_from]
                heard.append([level, who])
            moment[name("f")] = heard
        if "dots" in looks:
            import heat

            ways = self._ways.get(room)
            if ways is None or last is None:
                ways = self._ways[room] = heat.Ways()
            heads, new = ways.follow(scene, when)
            told = {"h": [[index, *head] for index, head in sorted(heads.items())],
                    "w": [[index, [list(look) for look in looks]] for index, looks in sorted(new.items())]}
            if ways.fresh:
                told["n"] = 1
            moment[name("d")] = told
        if "sheet" in looks or "balls" in looks:
            scene.weigh(when)
            times, grid = scene._times, self._grids.get(room)
            first = 0 if grid is None else bisect.bisect_right(times, grid)
            end = bisect.bisect_right(times, when)
            if end > first:
                moment[name("v")] = [[times[k], scene._volumes[k]] for k in range(first, end)]
                self._grids[room] = times[end - 1]
            if scene.weighed < when:
                moment[name("nw")] = 1

    def send(self, kind, what):
        """To all pages: the moments only to those that show them."""
        data = ("event: %s\ndata: %s\n\n" % (kind, json.dumps(what, separators=(",", ":")))).encode()
        with self.lock:
            for page in self.pages + (self.slight if kind != "moments" else []):
                try:
                    page.put_nowait(data)
                except queue.Full:
                    self._leave(page)  # far behind: its connection ends (_events), and it comes in again

    def welcome(self, want=None, light=False):
        """A page comes in: what it needs to start with. `want`: the heat maps it shows, for a film with
        objects and for one without, and whether in the listener's room (else the original mix); None for
        the classic view. `light`: it shows nothing of the sound."""
        page = queue.Queue(WAITING)
        if want is not None and len(want) == 2:
            want = (*want, False)
        with self.lock:  # all of it: what is told meanwhile would be missed
            return self._welcome(page, want, light)

    def _welcome(self, page, want, light):
        first = not self.pages and not self.slight
        if first:
            self.playing = self.shown = None  # nobody was told meanwhile: Kodi tells it now
        # A page made by another version of the add-on loads the new one.
        hello = {"version": self.version, "era": self.era, "idle": self.idle, "info": self.info, "tv": self.tv,
                 "remember": self.remember, "clock": None, "m": [], "objects": self.objects,
                 "speakers": self.speakers, "options": self.options, "heatroom": self.heat_room,
                 "play": self.playing, "shown": self.shown, "views": self.views}
        if not self.idle and self.clock and not light:
            hello["clock"] = self._clock()
            hello["m"] = [moment for _, moment in self.moments]
        page.put_nowait(("event: hello\ndata: %s\n\n" % json.dumps(hello, separators=(",", ":"))).encode())
        (self.slight if light else self.pages).append(page)
        if not light:
            self.wants[page] = want
        if want and not light and not self.idle and self.clock and self.clock[2]:  # held: that moment is told again, with all its heat map needs
            self._held = self._heat_at = None
            self._grids.clear()
        self._count(first)
        return page

    def _count(self, first=False):
        self._say(pages=len(self.pages), light=len(self.slight), **({"first": True} if first else {}))

    def _leave(self, page):
        for pages in (self.pages, self.slight):
            if page in pages:
                pages.remove(page)
                self.wants.pop(page, None)
                self._count()

    def leave(self, page):
        with self.lock:
            self._leave(page)

    def wish(self, on):
        """A page asks for the room on the TV, or not: Kodi decides, and tells all pages."""
        with self.lock:
            self._say(tv=bool(on))

    def keep(self, on):
        """A page asks to remember the last choice from one video to the next, or not: Kodi writes it in
        the add-on's settings, and tells all pages."""
        with self.lock:
            self._say(remember=bool(on))

    def choose(self, wish):
        """A page's speaker window saves its choice (checked by layout_wish): Kodi writes it in the
        add-on's settings, and tells all pages."""
        with self.lock:
            self._say(layout=wish)

    def change(self, wish):
        """A page changes settings (checked by options_wish): Kodi writes them, and tells all pages."""
        with self.lock:
            self._say(options=wish)

    def play(self, wish):
        """A page's play bar pauses the video, plays it on, seeks it or has it go on by so many pictures, or back (checked by
        player_wish): Kodi does it, and the pages see it in the film's time, as with the remote."""
        with self.lock:
            self._say(player=wish)

    def show(self, view):
        """A page asks for that view over the video, or for none (checked by show_wish): Kodi decides, and tells all pages."""
        with self.lock:
            self._say(show=view)

    def keep_views(self, found):
        """A page saves one's own views, all there are (checked by views.wish): Kodi keeps them, and tells all pages."""
        with self.lock:
            self._say(views=found)

    def versions(self):
        """The add-on's version, and what is new in it and in those before, the last one first, as the add-on's own file has it."""
        try:
            with open(VERSIONS, encoding="utf-8") as file:
                found = json.load(file)["versions"]
            if type(found) is not list or not all(type(each) is dict and type(each.get("version")) is str for each in found):
                raise ValueError("not a list of versions")
        except (OSError, ValueError, KeyError, TypeError) as err:
            found = []
            with self.lock:
                if not self._silent:  # said once
                    self._silent = True
                    self._say(log="web page: the versions' history cannot be read: %s" % type(err).__name__)
        return {"now": self.version, "versions": found}

    # ---- the playback info
    def inform(self, on):
        """A page asks for it over the video, or not: Kodi decides."""
        with self.lock:
            self._say(infos=bool(on))

    def inform_page(self, after, language):
        """What such a page shows, in its language, once it is not what it has (`after`, its number)."""
        with self.lock:
            new = language not in self._readers
            if not self._readers:
                self.infos, self._infos = {"state": "wait"}, self._infos + 1  # what is known is old
            self._readers[language] = time.monotonic()
            if new:
                self._say(infos_pages=sorted(self._readers))
        end = time.monotonic() + NEWS
        while self._infos == after and time.monotonic() < end:
            time.sleep(0.03)
        number, told = self._infos, dict(self.infos)
        page = (told.pop("told", None) or {}).get(language)
        if told["state"] == "ready":
            told.update({"page": page} if page else {"state": "wait"})  # it has just come: Kodi writes it in its language
        options = self.options or {}
        told.update(number=number, version=self.version, accent=options.get("accent", 0))
        return told

    # ---- the picture's analysis
    def analyse(self, on):
        """A page asks for the analysis over the video, or not: Kodi decides."""
        with self.lock:
            self._say(picture=bool(on))

    def look(self, after, less=0, who="", jpeg=False, film=False, light=None, unseen=False):
        """What a page of the picture's analysis is told, two parts of bytes: how long the first is, as JSON, then the
        next picture after the one it has (`after`, its number), once there is one. `less`: a page that cannot have as
        many asks for less, see GIVEN; `jpeg`: it can read those. Several pages (`who` asks) are given less too:
        the box could not send them all of it and read each picture in time. `film`: it has the film itself, and is only
        told how it goes. `light`: it has only the first layer of a film in Dolby Vision that has two, and wants what the second
        adds: the number of what it was told of that last. `unseen`: the page is hidden, and wants some for its numbers."""
        with self.lock:
            if self._asked is None:
                self.picture = dict(self.picture, state="wait") if self.picture.get("state") == "none" else self.picture
                self._say(picture_pages=1)
            self._asked = time.monotonic()
            if light is not None:
                if self._lit is None:
                    self._say(picture_light=1)
                self._lit = self._asked
            if film:
                self._lookers.pop(who, None)
            else:
                self._looked = self._asked
                self._lookers[who] = self._asked, less, jpeg, unseen
            self._lookers = {one: told for one, told in self._lookers.items() if told[0] > self._asked - 2}
            less = max(less, (0, 0, 1, 2)[min(3, sum(not told[3] for told in self._lookers.values()))])
        began = time.monotonic()
        if film:
            before, end = (self.picture, self._film_clock), began + RESTING
            while before[0] is self.picture and before[1] is self._film_clock and time.monotonic() < end:
                time.sleep(0.02)
        told, data, apart = dict(self.picture), b"", (GIVEN if jpeg else PLAIN)[less][3]
        facts = told.get("facts")
        if told["state"] == "ready" and not film:
            shot, why = self._next_shot(after, apart)
            if shot:
                number, data, at, every, step, size, own, made = shot
                told.update(number=number, less=less)
                if at and self._film_clock:  # the film's time then
                    seen, since, held = self._film_clock
                    told["seen"] = round(seen if held else seen + at - since, 4)
                if at and every:  # in milliseconds: when it was shown, how far apart those of the video are, one in how many is read
                    told.update(at=round(at * 1000, 2), every=round(every * 1000, 4), step=step * apart)
                data, told["size"], told["form"] = self._own(data, size, less, made, jpeg) if own else self._lesser(data, less, made, jpeg)
            else:
                told.update(number=after)
                if why:
                    told["none"] = why
        told["wait"] = round((time.monotonic() - began) * 1000, 1)  # not the network's doing
        if self._film and told["state"] == "ready":
            told["whole"], told["which"] = self._film.get("kind", "hevc"), self._films  # the page may have the film itself
        if self._film_clock:
            seen, at, held = self._film_clock
            told["clock"], told["still"] = round(seen if held else seen + time.monotonic() - at, 4), bool(held)
        if light is not None and self.lights and self.lights[0] != light:
            told["lights"] = self.lights
        if facts:
            told["fix"] = self._fix(facts["curve"], bool(data) and own)
        options = self.options or {}
        told["options"] = {name: value for name, value in options.items() if name.startswith("picture") or name == "accent"}
        told["version"] = self.version
        head = json.dumps(told, separators=(",", ":")).encode()
        return struct.pack("<I", len(head)) + head, data

    def _next_shot(self, after, apart):
        """(the picture `apart` after that one, or the last if it is too old, None if there is none for a while; why). A page
        may ask for the next but one before it has the next."""
        end = time.monotonic() + SHOT
        with self._news:
            if not self._reading:
                self._reading = True
                threading.Thread(target=self._read_on, name="spatialvision-shots", daemon=True).start()
            while True:
                shots = self._shots
                if shots and not shots[0][0] - apart <= after <= shots[-1][0] + 2 * apart:
                    return shots[-1], ""
                for shot in shots:
                    if shot[0] >= after + apart:
                        return shot, ""
                if self._why or not self._news.wait(end - time.monotonic()) and time.monotonic() >= end:
                    return None, self._why

    def _read_on(self):
        """The video's pictures, each as it is shown, as long as a page asks for them."""
        import capture

        fastcores.keep_to()
        size, own, there, missed, since, many = PICTURE, False, None, 0, None, 0  # the last two: how long some of them took to come
        camera = capture.Camera(*PICTURE, self.device)
        beat = self.beat or capture.Beat(capture.COUNT if camera.real else "")
        follow = capture.Follow(camera, beat)
        while True:
            with self._news:
                if time.monotonic() - self._looked > GONE or self.picture["state"] != "ready":
                    self._reading, self._why = False, ""
                    self._shots.clear()
                    break
            film = self.picture.get("film")
            wanted = *self._wanted(follow.every), self.picture.get("kept")
            if wanted != (size, own, there):
                size, own, there = wanted
                camera = capture.Camera(*size, self.device, own, there=there)
                camera.asked = atonce.last
                follow.through(camera)
            if own:  # as picturepainter.Reader: until the last copy of a picture is asked for
                atonce.first()
            got = follow.next((self.picture.get("facts") or {}).get("curve"), SHOT)
            with self._news:
                self._why = camera.error
                if got and film == self.picture.get("film"):
                    self._shot += 1
                    self._shots.append((self._shot, *got, follow.every, follow.step, size, own, {}))
                self._news.notify_all()
            if not got or not own or not follow.every or follow.step == 1:
                since, many = None, 0
            elif since is None:
                since = got[1]
            else:
                many += 1
                if many == 24:
                    if got[1] - since > 1.2 * many * follow.step * follow.every:
                        self._long = film
                    since, many = got[1], 0
            missed = 0 if got or camera.error or not own else missed + 1
            if own and (not camera.able or missed > 8):
                self._fine = False
            if camera.error:
                time.sleep(SHOT)
            elif all(told[3] for told in list(self._lookers.values())):
                since, many = None, 0
                camera.leave()
                time.sleep(UNSEEN)
        camera.leave()
        if beat is not self.beat:
            beat.close()

    def _wanted(self, every):
        """How wide and high the pictures are to be read, and whether in the video's own numbers. So they are, and as large as
        GIVEN has them, as long as a single page asks, and what is over the video does not read them too: less work for the
        box. Else all have the same to make theirs of. `every`: seconds between two of the video's."""
        asking = [told for told in self._lookers.values() if not told[3]] or list(self._lookers.values())
        if not self._fine or self._long == self.picture.get("film", 0) or self.picture.get("shown") or len(asking) != 1 or not asking[0][2]:
            return PICTURE, False
        size = GIVEN[asking[0][1]][1]
        return (size if self.picture.get("fine") and not (every and every < SLOW) else min(size, PICTURE)), True

    def _own(self, data, size, less, made, jpeg):
        """As _lesser(), of one in the video's own numbers, `size` wide and high."""
        import filters

        one = size, GIVEN[less][2]
        with self._lessening:
            if one not in made and jpeg:
                try:
                    self._lessers[one] = self._lessers.get(one) or filters.Own(*size, one[1])
                    made[one] = self._lessers[one](data)
                except filters.Missing:
                    self._fine = False  # the next ones are read otherwise
        return made.get(one, b""), size, "jpeg"

    def _lesser(self, data, less, made, jpeg):
        """(it as GIVEN has `less`, how wide and high, how its points are told). `made`: those there are already of this
        picture, for the next page that asks. The library works beside the reading, Python would hold it up."""
        with self._lessening:
            for table in (GIVEN, PLAIN) if jpeg else (PLAIN,):
                form, size, rough = table[less][:3]
                one = form, min(size, PICTURE), rough
                if one not in made:
                    made[one] = self._as(one, data, made)
                if made[one]:
                    return made[one], one[1], form
        return made[self._half(data, made)], HALF, "bgr"  # then half as wide and high, by Python

    def _as(self, one, data, made):
        """The picture made so, None where that cannot be done."""
        import filters

        form, size, rough = one
        if form == "bgr":
            return data if size == PICTURE else made[self._half(data, made)]
        if one not in self._lessers:
            try:
                self._lessers[one] = filters.Jpeg(*PICTURE, size, rough) if form == "jpeg" else filters.Lesser(*size)
            except filters.Missing:
                self._lessers[one] = None
        lesser = self._lessers[one]
        return lesser and lesser(data if form == "jpeg" or size == PICTURE else made[self._half(data, made)])

    @staticmethod
    def _half(data, made):
        """The name in `made` of every other point of every other line, put there."""
        import filters

        half = "bgr", HALF, 0
        if not made.get(half):
            made[half] = filters.halved(data, *PICTURE)
        return half

    def film(self, start, both=False):
        """The film itself from about there on, for a page whose browser plays it: bytes, a few at a time. How long the
        first of them is, what the page has to know of it, as JSON (all of it if it cannot be given), then an MP4. `both`: with
        Dolby Vision's second layer: then come parts, what each is and how long it is before it (film.Given.parts())."""
        import film

        where, number = self._film, self.picture.get("film")
        if not where:
            told = {"none": "not here", "again": True}  # it may be told a moment later, to a page just come back
        else:
            try:
                source = contextlib.nullcontext() if "pid" in where else film.open_told(where)
            except OSError as err:
                source, told = None, {"none": type(err).__name__}
            if source:
                with source:
                    begun = False
                    try:
                        video = self._stream_of(where).at(start) if "pid" in where else film.Film(source)
                        both = both and video.stream.KIND == "hevc"
                        told, pieces = video.told(), video.parts(start) if both else video.pieces(start)
                        if both:
                            told["parts"] = True
                        told = json.dumps(told, separators=(",", ":")).encode()
                        beginning = video.beginning()
                        told = struct.pack("<I", len(told)) + told + (struct.pack("<BI", film.MAIN, len(beginning)) if both else b"") + beginning
                        begun = True
                        yield told
                        began = time.monotonic()
                        for piece in pieces:
                            if where is not self._film and where != self._film or number != self.picture.get("film"):
                                return
                            yield struct.pack("<BI", piece[0], len(piece[1])) + piece[1] if both else piece
                            # Its first seconds as fast as can be, then some times faster than it is shown: the disk is Kodi's.
                            # What is streamed comes from the memory: the sooner a page has it, the less is kept there for it.
                            if video.paced:
                                time.sleep(min(1.0, max(0.0, (video.until - start - AT_ONCE) / FASTER - time.monotonic() + began)))
                        return
                    except Exception as err:  # noqa: BLE001 - an odd file: the page goes on without
                        if begun:  # it asks again from there on, and is told then
                            return
                        told = {"none": "%s: %s" % (type(err).__name__, err), "again": getattr(err, "again", False)}
        told = json.dumps(told).encode()
        yield struct.pack("<I", len(told)) + told

    def _stream_of(self, where):
        """What follows a film that Kodi streams, the same for all pages."""
        import tapfilm

        def clock():
            told = self._film_clock
            return told and (told[0] if told[2] else told[0] + time.monotonic() - told[1])

        with self._streams:
            if not self._streamed and where == self._film:
                self._streamed = tapfilm.Streamed(where, clock, lambda text: self._say(log=text))
            if not self._streamed:
                raise tapfilm.Later("another film")
            return self._streamed

    @staticmethod
    def _fix(curve, own=False):
        """What sets right the colours of what the box gives (analysis.fix), 9 numbers or None; 10 for the video's `own`."""
        import analysis
        import capture

        return analysis.fix("601" if own else capture.MATRIX, curve, own)


# ---- The speaker layout window of the pages (layoutwindow.py's, in the page) ----------------------------


def _po(path):
    """{number: words} of a strings.po (its msgstr, or its msgid if that is empty): the English ones are
    for a text Kodi has not yet, as it reads its add-ons' texts only when it starts."""
    found = {}
    try:
        with open(path, encoding="utf-8") as file:
            text = file.read()
    except OSError:
        return found
    quoted = r'"((?:[^"\\]|\\.)*)"'
    for number, english, words in re.findall(r'msgctxt "#(\d+)"\s*msgid %s\s*msgstr %s' % (quoted, quoted), text):
        found[int(number)] = (words or english).replace('\\"', '"')
    return found


def speakers_fixed(say):
    """What the window needs that does not change while Kodi runs: scene.py's tables, and Kodi's words
    (say: number to words, as addon.getLocalizedString), each as Kodi's own window says it."""
    import layoutwindow as lw
    import scene
    from scene import BEHIND, FIRST_PAIRS, FLOORS, PAIRS, PLACES, SEAT_KINDS, SUBWOOFERS, Layout

    words = lw._Words(say)
    # The floor's choices are keys, in the order a choice goes round them: 4 has two (scene.FOUR_CORNERS).
    floors = list(getattr(scene, "FLOOR_ORDER", sorted(FLOORS)))

    def key(pair):
        return "%s-%s" % pair

    tables = {
        "floors": floors, "counts": {str(floor): len(FLOORS[floor]) for floor in floors},
        "subwoofers": sorted(SUBWOOFERS), "heights": sorted(FIRST_PAIRS),
        "first": {str(n): [list(pair) for pair in pairs] for n, pairs in FIRST_PAIRS.items()},
        "values": [list(value) for value in lw.PAIR_VALUES], "styles": list(lw.STYLES),
        # The speakers on the floor and the subwoofers of each "floor-subwoofers" (Layout.chosen places them).
        "rooms": {"%d-%d" % (floor, subs): Layout.chosen(floor, subs, ()).things
                  for floor in FLOORS for subs in SUBWOOFERS},
        "behind": BEHIND,  # those of them at the sides, and what each is a little behind (« Surrounds »)
        "pairs": {key(pair): list(names) for pair, names in PAIRS.items()},
        "places": {name: list(place) for name, place in PLACES.items()},
        "kinds": dict(zip(PLACES, Layout(list(PLACES)).kinds)),
    }
    told = {
        "title": say(32200), "setup": say(32201), "summary": [say(32202), say(32203), say(32204), say(32205), say(32436)],
        "rows": {row: words.title(row) for row in ("floor", "behind", "subwoofers", "heights", "style", "marks", "wave")},
        "behind": [say(lw.BEHIND_WORD[False]), say(lw.BEHIND_WORD[True])],
        "behind_under": [say(lw.BEHIND_UNDER[False]), say(lw.BEHIND_UNDER[True])],
        "pair": say(32209), "appearance": say(32210),
        "floor_under": {str(n): say(lw.FLOOR_UNDER[n]) if n in lw.FLOOR_UNDER else "" for n in floors},
        "subs_under": {str(n): say(lw.SUBS_UNDER[n]) for n in SUBWOOFERS if n in lw.SUBS_UNDER},
        "heights_under": [say(32224), say(32225), say(32226)],
        "values": {key(value): words.pair(*value) for value in lw.PAIR_VALUES},
        "pair_under": {key(value): say(lw.PAIR_UNDER[value]) for value in lw.PAIR_VALUES if value in lw.PAIR_UNDER},
        "style": {style: say(lw.STYLE_WORD[style]) for style in lw.STYLES},
        "style_under": {style: say(lw.STYLE_UNDER[style]) for style in lw.STYLES},
        "marks": [say(lw.MARKS_WORD[False]), say(lw.MARKS_WORD[True])], "marks_under": say(32242),
        "wave": [say(lw.WAVE_WORD[False]), say(lw.WAVE_WORD[True])],  # « Onde des caissons »
        "wave_under": [say(lw.WAVE_UNDER[False]), say(lw.WAVE_UNDER[True])],
        "legend": [say(32251), say(32252), say(32253), say(32254)], "cancel": say(32255), "save": say(32256),
        "meters": say(32083),  # the page's equaliser title, before its 7.1.4: "Enceintes", "Speakers"
        # The heat maps' "Mixage d'origine" and its line: the page has the same switch.
        "heat_original": [say(32041), say(32141)],
    }
    return {"tables": tables, "words": told}


def fixed_words(addon):
    """speakers_fixed and options_fixed in English, and the words of each language (words.LANGUAGES):
    a page speaks its own language, chosen on it (app.js localize()), whatever Kodi speaks."""
    from words import LANGUAGES, sayer

    each = {}
    for language in LANGUAGES:
        say = sayer(addon, language)
        each[language] = dict(speakers_fixed(say), options=options_fixed(say))
    return dict(each["en"], languages={
        language: {"words": told["words"], "option_words": told["options"]["words"],
                   "colour_names": [name for _, name in told["options"]["colours"]]}
        for language, told in each.items()})


def speakers_told(addon, fixed):
    """What the pages' speaker window needs: the settings as Kodi's window reads them, and `fixed`. And
    whether the TV's heat maps show the original mix (heat_original), which a page follows by default; and
    the speakers themselves (layout), which a page shows while no film plays: a film tells its own."""
    import layoutwindow as lw
    import scene

    choice = lw.Choice.read(addon)
    now = {"floor": choice.floor, "behind": choice.behind, "subwoofers": choice.subwoofers, "pairs": [list(pair) for pair in choice.pairs],
           "style": choice.style, "marks": choice.marks, "wave": choice.wave, "seat": choice.seat,
           # how the room is drawn (« Hauteur », « Position »)
           "room": scene.room_told(lw.drawn_room(addon), lw.drawn_frame(addon), scene.room_tall(choice.pairs))}
    try:
        original = bool(addon.getSettingBool("heat_original"))
    except Exception:  # noqa: BLE001 - not in these settings: as by default
        original = False
    return dict(fixed, now=now, heat_original=original, layout=choice.layout().told())


def _on(asked):
    """{"on": true or false}: the bool, ValueError otherwise."""
    if type(asked) is not dict or type(asked.get("on")) is not bool:
        raise ValueError("not a switch")
    return asked["on"]


LONGEST = 100 * 3600.0  # seconds: no video is longer
FURTHEST = 240  # pictures at once, further or back


def player_wish(asked):
    """What a page's play bar asks: {"pause": true or false}, {"seek": the film time to go to, in
    seconds}, or {"step": how many pictures further, or back if less than 0}; ValueError for anything else."""
    if type(asked) is not dict or len(asked) != 1:
        raise ValueError("not a play bar's")
    if type(asked.get("pause")) is bool:
        return {"pause": asked["pause"]}
    seek = asked.get("seek")
    if type(seek) in (int, float) and 0 <= seek <= LONGEST:  # not a bool, nor NaN
        return {"seek": float(seek)}
    step = asked.get("step")
    if type(step) is int and step and abs(step) <= FURTHEST:
        return {"step": step}
    raise ValueError("not a play bar's")


def show_wish(asked):
    """{"view": which one is to be over the video, null for none}, that alone: one of modules.MODULES, "heat-fog" for one of its
    kinds, "own-" and its id for one's own; ValueError otherwise."""
    import modules
    import views

    if type(asked) is not dict or set(asked) != {"view"}:
        raise ValueError("not a view")
    view = asked["view"]
    if view is None:
        return None
    if type(view) is str:
        name, apart, kind = view.partition("-")
        if name in modules.MODULES and (modules.beside(name, kind) if apart else True):
            return view
        if name == modules.OWN and views.ID.fullmatch(kind):  # Kodi knows whether there is such a one
            return view
    raise ValueError("no such view")


def layout_wish(wish):
    """What a page saves, checked value by value against scene.py's tables: ValueError if anything is not
    one of them, or more is there. {"floor": 7, "behind": false, "subwoofers": 1,
    "pairs": [["front", "top"], ...], "style": "auto", "marks": true, "wave": true}. The seat is chosen in "Apparence de la scène", on Kodi."""
    import layoutwindow as lw
    from scene import FIRST_PAIRS, FLOORS, PAIRS, SUBWOOFERS

    if type(wish) is not dict or set(wish) != set(CHOICE):
        raise ValueError("not a speaker layout")
    floor, subs, pairs = wish["floor"], wish["subwoofers"], wish["pairs"]
    if type(floor) is not int or floor not in FLOORS or type(subs) is not int or subs not in SUBWOOFERS:
        raise ValueError("no such number of speakers")
    if type(pairs) is not list or len(pairs) not in FIRST_PAIRS:
        raise ValueError("no such number of pairs up high")
    spots = set()
    for pair in pairs:
        if (type(pair) is not list or len(pair) != 2 or not all(type(each) is str for each in pair)
                or tuple(pair) not in PAIRS or pair[0] in spots):
            raise ValueError("no such pair up high")
        spots.add(pair[0])
    style, marks, wave, behind = wish["style"], wish["marks"], wish["wave"], wish["behind"]
    if type(style) is not str or style not in lw.STYLES or not all(type(each) is bool for each in (marks, wave, behind)):
        raise ValueError("no such look")
    return {"floor": floor, "behind": behind, "subwoofers": subs, "pairs": [list(pair) for pair in pairs],
            "style": style, "marks": marks, "wave": wave}


def save_layout(addon, wish):
    """Write a page's choice in the add-on's settings as layoutwindow.run() does: only those of floor,
    surrounds_behind, subwoofers, heights, cubes, speaker_lines and sub_wave that changed. The room's text, "7.1.4"."""
    import layoutwindow as lw

    wish = layout_wish(wish)  # again, on Kodi's side: never anything else
    before = lw.Choice.read(addon)
    after = lw.Choice(wish["floor"], wish["subwoofers"], [tuple(pair) for pair in wish["pairs"]], wish["style"],
                      wish["marks"], before.seat, before.screen, wish["wave"], behind=wish["behind"])
    lw.save(addon, before, after)
    return after.layout().text


# ---- The other settings a page shows and changes --------------------------------------------------------


def _whole(least, most, step=1):
    def check(value):
        if type(value) is not int or not least <= value <= most or (value - least) % step:
            raise ValueError("no such number")
        return value
    return check


def _switch(value):
    if type(value) is not bool:
        raise ValueError("not a switch")
    return value


def _colours(again):
    """Colours as the settings keep them, "custom;9,1": `again` reads them and writes them out again."""
    def check(value):
        if type(value) is not str or len(value) > 40 or again(value) != value:
            raise ValueError("no such colours")
        return value
    return check


def _tools(value):
    """Those of the picture's analysis over the video, as its settings keep them."""
    from scopes import kept, places_of, tools_of

    if type(value) is not str or len(value) > 90:
        raise ValueError("no such tools")
    given = {each.partition(":")[0] for each in value.split() if ":" in each}
    places = {name: at for name, at in places_of(value, "window" in given).items() if name in given}
    if kept(tools_of(value), places) != value:
        raise ValueError("no such tools")
    return value


def _menu(value):
    """The views the remote's shortcut offers, as its window writes them: one at least."""
    import modules

    if type(value) is not str or len(value) > 90 or " ".join(modules.of(value)) != value:
        raise ValueError("no such views")
    return value


def _whole_colours():
    """{setting of colours: what reads it and writes it out again, whole even when empty or not some}."""
    import colours as c

    return {
        "ball_colours": lambda text: c.ball_written(*c.ball_setting(text)),
        "speaker_colours": lambda text: c.speaker_written(*c.speaker_setting(text)),
        "heat_custom": lambda text: c.written(c.numbers(text, 2, 4, c.HEAT_FIRST)),
        **{key: lambda text, first=first, least=least: c.speaker_written(*c.speaker_setting(text, first, least)) for key, first, least in c.LAYERS.values()},
    }


def _options():
    """{setting: (its type, what checks a value)}: those of settings.xml that a page may change, each within
    what its setting allows. Not the remote's key, nor what starts this page and where."""
    whole = _whole_colours()
    return {
        "objects_original": ("Bool", _switch),  # « Mixage d'origine » of the objects
        # « Apparence de la scène »
        "room": ("Int", _whole(0, 2)), "room_view": ("Int", _whole(0, 3)), "room_frame": ("Int", _whole(0, 2)), "speaker_stands": ("Int", _whole(0, 2)),
        "seat": ("Int", _whole(0, 3)), "seat_opacity": ("Int", _whole(1, 100)),
        "screen": ("Bool", _switch), "screen_opacity": ("Int", _whole(1, 100)),
        "object_marks": ("Int", _whole(0, 2)), "only_objects": ("Bool", _switch), "speakers_always": ("Bool", _switch), "object_sizes": ("Bool", _switch),
        "ball_colours": ("String", _colours(whole["ball_colours"])),
        "speaker_colours": ("String", _colours(whole["speaker_colours"])),
        # « Apparence de la fenêtre »
        "corner": ("Int", _whole(0, 3)), "size": ("Int", _whole(60, 200, 10)), "opacity": ("Int", _whole(0, 100, 5)),
        "room_opacity": ("Int", _whole(0, 100, 5)), "grid_opacity": ("Int", _whole(0, 100, 5)),
        "logo_opacity": ("Int", _whole(0, 100, 5)), "channels_opacity": ("Int", _whole(0, 100, 5)),
        "room_edge": ("Bool", _switch), "logo_inside": ("Bool", _switch), "rounded": ("Bool", _switch), "logo": ("Bool", _switch),
        "channels": ("Bool", _switch), "count": ("Bool", _switch),  # the pages' own: the TV never shows how many objects there are
        "infos_opacity": ("Int", _whole(0, 100, 5)),  # « Infos de lecture » over the video
        # The heat map of the TV, which the pages follow, and one's own colours for it
        "heatmap": ("Bool", _switch), "heat_objects": ("Int", _whole(0, 1)), "heat_flat": ("Int", _whole(0, 1)),
        "heat_colours": ("Int", _whole(0, 3)), "heat_original": ("Bool", _switch),
        "heat_custom": ("String", _colours(whole["heat_custom"])),
        # « Binaural »: the view for those who listen with headphones (dome.py)
        "binaural_look": ("Int", _whole(0, 2)), "binaural_view": ("Int", _whole(0, 4)),
        "binaural_listener": ("Int", _whole(0, 100, 5)),
        "binaural_headphones": ("Bool", _switch), "binaural_base_colours": ("String", _colours(whole["binaural_base_colours"])),
        "binaural_height_colours": ("String", _colours(whole["binaural_height_colours"])), "binaural_bass_colours": ("String", _colours(whole["binaural_bass_colours"])),
        "binaural_headphone_colours": ("String", _colours(whole["binaural_headphone_colours"])),
        # « Couleur d'accentuation »: of what is chosen, in Kodi's windows and on the pages
        "accent": ("Int", _whole(0, 3)),
        # « Menu du raccourci »: the views the remote's key offers, and the corners of its pictures
        "remote_menu": ("String", _menu), "menu_square": ("Bool", _switch),
        # The sound
        "offset_ms": ("Int", _whole(-500, 500, 5)), "prefer_truehd": ("Bool", _switch), "streamed": ("Bool", _switch), "read_twice": ("Bool", _switch),
        # The picture's analysis over the video (picture.py), which has its own page and settings
        "picture_view": ("Int", _whole(0, 2)), "picture_display": ("Int", _whole(0, 2)),
        "picture_corner": ("Int", _whole(0, 4)), "picture_size": ("Int", _whole(30, 100, 10)),
        "picture_black": ("Bool", _switch), "picture_opacity": ("Int", _whole(0, 100, 10)),
        "picture_edges": ("Bool", _switch), "picture_names": ("Bool", _switch), "picture_peak": ("Bool", _switch), "picture_tools": ("String", _tools), "picture_tools_wide": ("String", _tools),
        "picture_tools_alone": ("String", _tools), "picture_curve": ("Int", _whole(0, 3)), "picture_cie": ("Int", _whole(0, 3)), "picture_wave": ("Int", _whole(0, 3)), "picture_wide": ("Int", _whole(0, 1)),
    }


TOLD = {"binaural": "Bool", "kodi_binaural": "Bool"}  # those a page is told and cannot change: that one follows Kodi's own option (viewer.Viewer._headphones())

# Kodi's words the pages need for them (strings.po), as its own windows have them.
OPTION_WORDS = (
    32002, 32003, 32004, 32005, 32006, 32007, 32008, 32009, 32010, 32011, 32018, 32019, 32020, 32021, 32023, 32027, 32041,
    32030, 32032, 32044, 32045, 32046, 32047, 32048, 32049, 32051, 32082, 32085, 32088, 32108, 32110, 32111, 32212,
    32213,
    32243, 32244, 32245, 32246, 32247, 32248, 32249, 32250, 32301, 32302, 32303, 32311, 32312, 32313, 32321, 32322,
    32323, 32324, 32327, 32328, 32329, 32330, 32331, 32332, 32333, 32334, 32335, 32361, 32362, 32363, 32367, 32368,
    32309, 32372, 32373, 32376, 32383, 32384, 32385, 32388, 32389, 32390, 32393, 32394, 32398, 32399,
    32401, 32402, 32403, 32404, 32405, 32406, 32410, 32412, 32413, 32414, 32415, 32416, 32419,
    32420, 32421, 32426, 32428, 32429, 32430, 32431, 32440, 32441, 32442, 32443, 32445, 32446, 32447,
    32534, 32535, 32536, 32537, 32538, 32539, 32540, 32541, 32542, 32544, 32547, 32548, 32549, 32550, 32551, 32553, 32555, 32557,
    32558, 32562, 32563, 32598, 32600, 32601, 32602, 32603, 32667, 32804, 32805, 32963, 32964, 32965, 32966,
    # « Menu du raccourci » and its views, as menuwindow.py and quickmenu.py have them: the sections, the views, what each shows,
    # their names in the menu, those of their kinds, the corners
    32612, 32613, 32616, 32617, 32664, 32614, 32615, 32455, 32456, 32607, 32610, 32667, 32618, 32619, 32509, 32510, 32608, 32620, 32666,
    32622, 32623, 32037, 32665, 32034, 32035, 32040, 32042, 32625, 32626, 32621,
    32567, 32909, 32570, 32572, 32573, 32574, 32575, 32576, 32577, 32578, 32580, 32581, 32582, 32583, 32781, 32782, 32783, 32584, 32585,
    32784, 32785, 32786, 32794, 32795, 32796, 32798, 32800, 32801, 32802, 32885, 32886,
)


def options_fixed(say):
    """What the pages need for those settings that does not change while Kodi runs: its words, the colours
    one may choose with their names, the rooms drawn, and what colours.py makes one's own colours with."""
    import colours as c
    import heat
    import scene

    stops = lambda made: [[level, opacity, list(rgb)] for level, opacity, rgb in made]  # noqa: E731
    return {
        "words": {str(number): say(number) for number in OPTION_WORDS},
        "colours": [[list(rgb), say(c.NAMES + k)] for k, rgb in enumerate(c.CHOICES)],
        # each room (« Hauteur ») in each frame (« Position », scene.FRAMES): rooms[room][room_frame]
        "rooms": [[scene.room_told(name, frame, False) for frame in scene.FRAMES] for name in scene.ROOMS],  # app.js tallRoom()
        "frames": list(scene.FRAMES), "seats": list(scene.SEAT_KINDS),
        "balls": [list(rgb) for rgb in c.BALLS], "loudness": stops(scene.LOUDNESS_MADE),
        "heat": stops(heat.COLOURS["green"]), "palettes": list(c.PALETTES), "heights": [[level, list(rgb)] for level, rgb in c.HEIGHTS],
    }


def options_told(addon):
    """{setting: its value now}, those of OPTIONS and TOLD. Colours never chosen are empty in the settings: told as
    the windows would write them, which the pages read."""
    told, whole = {}, _whole_colours()
    for name, kind in {**{name: kind for name, (kind, _) in _options().items()}, **TOLD}.items():
        try:
            told[name] = getattr(addon, "getSetting" + kind)(name)
            if name in whole:
                told[name] = whole[name](told[name])
        except Exception:  # noqa: BLE001 - not in these settings: the page leaves it out
            pass
    return told


def options_wish(wish):
    """What a page changes, {setting: value}, checked one by one: ValueError if anything is not one of
    those settings, or not a value it may have."""
    known = _options()
    if type(wish) is not dict or not wish or not set(wish) <= set(known):
        raise ValueError("no such settings")
    return {name: known[name][1](value) for name, value in wish.items()}


def save_options(addon, wish):
    """Write in the add-on's settings those a page changed that differ. Their names."""
    wish, known, written = options_wish(wish), _options(), []  # again, on Kodi's side: never anything else
    for name, value in wish.items():
        if getattr(addon, "getSetting" + known[name][0])(name) != value:
            getattr(addon, "setSetting" + known[name][0])(name, value)
            written.append(name)
    return written


def _allowed(address):
    """Whether one asking from there is at home, or comes through a VPN that makes it so."""
    try:
        where = ipaddress.ip_address(address.split("%")[0])
    except ValueError:
        return False
    if getattr(where, "ipv4_mapped", None):
        where = where.ipv4_mapped
    return where.is_private or where.is_loopback or where.is_link_local or (
        where.version == 4 and where in SHARED)


def _want(query):
    """The heat maps a page asks for in its address, "heat=fog,sheet,room": (with objects, without, whether
    in the listener's room), or None. "mix" in place of "room", or nothing there: the original mix."""
    asked = (parse_qs(query).get("heat") or [""])[0].split(",")
    if len(asked) == 2:
        asked.append("mix")
    if len(asked) == 3 and asked[0] in OBJECT_HEATS and asked[1] in FLAT_HEATS and asked[2] in ("room", "mix"):
        return asked[0], asked[1], asked[2] == "room"
    return None


def heat_room_told(room):
    """What a page needs of the listener's room (scene.Layout.for_heat()) to work its heat maps out as the
    TV does (heat.js): where each speaker stands as shown; which are heard on the floor (heat._heard_room);
    the neighbours whose phantom image is heard from in between, [speaker, speaker, the one between them or
    -1], on the floor and all of them (fog.Speakers); and who plays the bass, [[speaker, part]]."""
    def pairs(found):
        return [[a, b, -1 if between is None else between] for a, b, between in found]

    return {
        "names": list(room.things), "places": [list(place) for place in room.places],
        "floor": [kind in ("floor", "sub") for kind in room.kinds],
        "pairs": pairs(room.neighbours(high=False, wide=True)), "all_pairs": pairs(room.neighbours(wide=True)),
        "lows": [list(each) for each in room.lows],
    }


def _handler(hub):
    import views
    from words import LANGUAGES

    files = dict.fromkeys(("/", "/picture", "/infos"), "index.html")  # it opens on that view the first time
    files.update({"/" + name: name for name in os.listdir(PAGE)})
    logos = {"/logo/" + name: name for name in os.listdir(MEDIA) if name.startswith("logo_") and name.endswith(".png")}
    # The pictures of the shortcut's menu: a view of the page has the same
    logos.update({"/media/" + name: name for name in os.listdir(MEDIA) if name.startswith("menu_") and name.endswith((".png", "_square.jpg"))})

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "SpatialVision"
        timeout = 60  # seconds: a phone that left without a word would keep its connections for good

        def log_message(self, *_):
            pass  # nothing of the kind in Kodi's log

        def do_GET(self):
            if not _allowed(self.client_address[0]):
                self._plain(403, "This page is only available on your home network.")
                return
            path, _, query = self.path.partition("?")
            if path == "/events":
                self._events(_want(query), "light" in parse_qs(query, keep_blank_values=True))
            elif path == "/versions":
                self._send(200, json.dumps(hub.versions(), separators=(",", ":")).encode(), "application/json", "no-store")
            elif path == "/clock":
                self._send(200, json.dumps({"now": time.monotonic()}).encode(), "application/json", "no-store")
            elif path == "/infos/next":  # the playback info: "after" the number of what it has, in the language "lang"
                want = parse_qs(query)
                asked, language = want.get("after", ["0"])[0], want.get("lang", ["en"])[0]
                self._send(200, json.dumps(hub.inform_page(int(asked) if asked.isdigit() else 0, language if language in LANGUAGES else "en"), separators=(",", ":")).encode(), "application/json", "no-store")
            elif path == "/picture/next":  # the picture's analysis: "after" the number of the one it has
                want = parse_qs(query)
                asked = (want.get("after") or ["0"])[0]
                less, light = want.get("less", ["0"])[0], want.get("light", [""])[0]
                self._send(200, hub.look(int(asked) if asked.isdigit() else 0, int(less) if less in tuple("0123456") else 0, want.get("who", [self.client_address[0]])[0][:16],
                                         "jpeg" in want, "film" in want, int(light) if light.isdigit() else None, "away" in want), "application/octet-stream", "no-store")
            elif path == "/picture/film":  # the film itself, from "at" seconds on
                try:
                    start = max(0.0, float(parse_qs(query)["at"][0]))
                except (KeyError, ValueError):
                    self._plain(400, "No.")
                    return
                self._film(start if start < 1e6 else 0.0, "both" in query)
            elif path in files:
                self._file(os.path.join(PAGE, files[path]))
            elif path in logos:
                self._file(os.path.join(MEDIA, logos[path]), "max-age=86400")  # asked for with the version
            elif path.startswith("/views/") and path.endswith(".png") and path[7:-4] in hub.view_files:
                try:
                    self._file(hub.view_files[path[7:-4]], "max-age=86400")  # asked for with its name
                except OSError:  # another one is being made
                    self._plain(404, "Not found.")
            else:
                self._plain(404, "Not found.")

        def do_POST(self):
            """/tv, {"on": true or false}: the room on the TV, or not.
            /remember, the same: whether that is kept from one video to the next.
            /speakers, what the speaker layout window saves (layout_wish): written in the settings.
            /options, {setting: value}, one or several of OPTIONS (options_wish): the same.
            /picture, {"on": true or false}: the picture's analysis over the video, or not.
            /infos, the same: the playback info over the video, or not.
            /show, {"view": "heat-fog" or another, or null}: that view over the video, or none (show_wish).
            /views, {"views": [all of one's own, in their order]} (views.wish): kept, for all pages and for the shortcut's menu.
            /player, the play bar's {"pause": true or false}, {"seek": seconds} or {"step": pictures} (player_wish): done by Kodi."""
            if not _allowed(self.client_address[0]):
                self._plain(403, "This page is only available on your home network.")
                return
            # Only the page itself: another site open in the same browser could not send JSON here
            # without asking first, and is never answered.
            origin = self.headers.get("Origin")
            same = origin is None or origin.split("://", 1)[-1] == self.headers.get("Host")
            kind = (self.headers.get("Content-Type") or "").split(";")[0].strip()
            try:
                size = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                size = -1
            wish, check, most = {
                "/tv": (hub.wish, _on, 100), "/remember": (hub.keep, _on, 100),
                "/views": (hub.keep_views, views.wish, 65536),
                "/speakers": (hub.choose, layout_wish, 1024), "/options": (hub.change, options_wish, 1024),
                "/player": (hub.play, player_wish, 100), "/show": (hub.show, show_wish, 100), "/picture": (hub.analyse, _on, 100), "/infos": (hub.inform, _on, 100),
            }.get(self.path.split("?")[0], (None, None, 0))
            if not wish or not same or kind != "application/json" or not 0 < size <= most:
                self.close_connection = True  # what it sent is left unread: not taken for the next request
                self._plain(400, "No.")
                return
            try:
                value = check(json.loads(self.rfile.read(size)))
            except ValueError:  # not JSON either
                self._plain(400, "No.")
                return
            wish(value)
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()

        def _plain(self, code, text):
            self._send(code, text.encode(), "text/plain; charset=utf-8", "no-store")

        def _file(self, name, cache="no-cache"):
            stamp = '"%x-%x"' % (int(os.path.getmtime(name)), os.path.getsize(name))
            if self.headers.get("If-None-Match") == stamp:
                self.send_response(304)
                self.send_header("ETag", stamp)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            with open(name, "rb") as file:
                body = file.read()
            self._send(200, body, TYPES.get(os.path.splitext(name)[1], "application/octet-stream"), cache, stamp)

        def _send(self, code, body, kind, cache, stamp=None):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            parts = body if isinstance(body, tuple) else (body,)
            self.send_header("Content-Length", str(sum(map(len, parts))))
            self.send_header("Cache-Control", cache)
            if stamp:
                self.send_header("ETag", stamp)
            self.end_headers()
            for part in parts:
                if part:
                    self.wfile.write(part)

        def _film(self, start, both):
            """As fast as the page takes it: it reads no more than it needs for some seconds."""
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            self.connection.settimeout(UNREAD)
            parts = hub.film(start, both)
            try:
                for part in parts:
                    self.wfile.write(part)
            except OSError:
                pass  # the page has left, or went on elsewhere in the film
            finally:
                parts.close()

        def _events(self, want, light):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            page = hub.welcome(want, light)
            try:
                while page in hub.pages or page in hub.slight:  # else it fell far behind: it comes in again by itself
                    try:
                        data = page.get(timeout=ALIVE)
                    except queue.Empty:
                        data = b": still here\n\n"
                    self.wfile.write(data)
                    self.wfile.flush()
            except OSError:
                pass  # the page is closed
            finally:
                hub.leave(page)

    return Handler


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64  # a page asks for its files all at once, and several pages may open together


def serve(hub, port):
    """The web server, in threads of its own; None if the port is taken."""
    try:
        server = _Server(("0.0.0.0", port), _handler(hub))
    except OSError:
        return None
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.5}, daemon=True).start()
    return server


def version():
    """The add-on's, as its addon.xml tells it."""
    try:
        with open(os.path.join(HERE, "..", "..", "addon.xml"), encoding="utf-8") as file:
            return re.search(r'<addon[^>]*\sversion="([^"]+)"', file.read()).group(1)
    except (OSError, AttributeError):
        return ""


def _say(**what):
    os.write(1, json.dumps(what, separators=(",", ":")).encode() + b"\n")


def main(options):
    sys.path.insert(0, HERE)
    ending.gently()
    options = json.loads(options)
    hub = Hub(_say, version())
    hub.device = options.get("device")
    server = serve(hub, options["port"])
    if server is None:
        _say(log="web page: port %d is used by another program, see the add-on's settings" % options["port"],
             failed=True)
        return
    _say(log="web page on port %d" % options["port"])
    left = b""
    try:
        while True:
            if select.select([0], [], [], LOOK)[0]:
                told = os.read(0, PIPE)
                if not told:
                    return  # Kodi is gone, or wants it gone
                left += told
                while len(left) >= 4:
                    size = 4 + struct.unpack("<I", left[:4])[0]
                    if len(left) < size:
                        break
                    hub.hear(pickle.loads(left[4:size]))
                    left = left[size:]
            hub.tick()
    except BrokenPipeError:
        pass
    except Exception as err:  # noqa: BLE001 - told in Kodi's log
        _say(log="web page: %s: %s" % (type(err).__name__, err))
    finally:
        server.shutdown()


if __name__ == "__main__":
    main(*sys.argv[1:])
