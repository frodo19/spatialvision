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
"""

import bisect
import collections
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

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.normpath(os.path.join(HERE, "..", "web"))
MEDIA = os.path.normpath(os.path.join(HERE, "..", "media"))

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
    ".css": "text/css; charset=utf-8", ".png": "image/png", ".webmanifest": "application/manifest+json",
}
# Tailscale and some other VPNs give such addresses: through one, the home network is there from afar.
SHARED = ipaddress.ip_network("100.64.0.0/10")
# The heat maps a page may show: for a film with objects, and for one without.
OBJECT_HEATS, FLAT_HEATS = ("fog", "dots"), ("sheet", "balls")
LONGEST = 0.1  # fog.LONGEST: the fog is told in steps no longer than that
ADDON_ID = "service.spatialvision"
LOOK_AGAIN = 1.0  # seconds between two looks at the speakers' settings, while a page is open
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
        self.player_wishes = []  # what their play bar asked meanwhile: {"pause": bool} or {"seek": seconds}
        self._speakers,self._speakers_at = None, 0.0  # what the speaker windows were told last, and when
        self._fixed = None  # what of that never changes while Kodi runs: the tables, Kodi's words
        self._options = None  # the settings a page may change (OPTIONS), as the pages were told last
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
        news = {}
        if info != self._info or self._fresh:
            news["info"] = self._info = info
        if not news and held == self._held and sent - self._sent < (STILL if held else EVERY):
            return
        news.update(era=self._era, seen=now, at=at, held=held)
        if self._fresh:
            news["scene"] = scene  # all it has heard is in there
        elif self._events:
            news["events"] = self._events
        self._send(news)
        self._fresh, self._events, self._held, self._sent, self._idle = False, [], held, sent, False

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
                if "layout" in told:
                    self._save_layout(told["layout"])
                if "options" in told:
                    self._save_options(told["options"])
                if "pages" in told:
                    if told["pages"] and not self.pages:
                        self._fresh = True
                        self._speakers_at = 0.0  # what the settings are now, at once
                    self.pages = told["pages"]
        self._look_at_speakers()

    def _look_at_speakers(self):
        """While a page is open, now and then: the speakers' settings, told to the pages when they changed
        (Kodi's own window may have changed them too)."""
        at = time.monotonic()
        if self.gone or not self.pages or at - self._speakers_at < LOOK_AGAIN:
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
        try:
            self._proc.stdin.close()  # its sign to leave
        except OSError:
            pass
        try:
            self._proc.wait(1)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.wait()
        self._proc.stdout.close()


class Hub:
    """The process itself: what Kodi told, and the pages it tells."""

    def __init__(self, say, version=""):
        self._say, self.version = say, version
        self.lock = threading.Lock()
        self.pages = []  # a queue for each, of what is to be sent to it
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

    # ---- from Kodi
    def hear(self, news):
        if "tv" in news:  # not news of the film
            self.tv = news["tv"]
            self.send("tv", {"on": self.tv})
            return
        if "remember" in news:  # nor this
            self.remember = news["remember"]
            self.send("remember", {"on": self.remember})
            return
        if "speakers" in news:  # nor the speakers' settings
            self.speakers = news["speakers"]
            self.send("speakers", self.speakers)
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
            self.send("info", self.info)
        fresh = news["era"] != self.era or self.idle
        if fresh:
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
        if scene.weighed < times[-1]:
            scene.weigh(times[-1])
        moving = self.info.get("marks") == "moving"
        ways = {}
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
                one = [index, round(place[0], 3), round(place[1], 3), round(place[2], 3), round(light, 3)]
                if stirs:
                    one.append(round(stirs[k], 2))
                seen.append(one)
                # Put elsewhere at once before the next moment: the page does not draw it on its way
                # there, as the TV does not.
                jump = next((at for at in put if when < at <= when + STEP + 1e-6), None)
                if jump is not None:
                    jumps.append([index, round(jump, 4)])
            levels = scene.looks(when, 1)
            moment = {"t": round(when, 4), "o": seen, "s": [round(v, 1) for v in levels[0]] if levels else None}
            if jumps:
                moment["j"] = jumps
            told.append(moment)
        return told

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
        as the TV's heat maps have it (scene.Layout.for_heat()), or today's 7.1.4 for the original mix."""
        import scene as s

        made = self._copies.get(room)
        if made is None or made[1] is not scene:
            copy = s.Scene.__new__(s.Scene)
            copy.layout = scene.layout.for_heat() if room else s.Layout(s.STANDARD)
            copy._times, copy._volumes = [], []
            made = self._copies[room] = (copy, scene)
            self._grids[room] = None
            if room:
                told = heat_room_told(copy.layout)
                if told != self.heat_room:  # told before the moments made with it
                    self.heat_room = told
                    self.send("heatroom", told)
        copy = made[0]
        copy.__dict__.update((name, value) for name, value in scene.__dict__.items()
                             if name not in ("layout", "_times", "_volumes"))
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
                    heard_from = layout.heard_from(*place) if room else [(s.in_studio(*place), 1.0)]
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
        """To all pages."""
        data = ("event: %s\ndata: %s\n\n" % (kind, json.dumps(what, separators=(",", ":")))).encode()
        with self.lock:
            for page in list(self.pages):
                try:
                    page.put_nowait(data)
                except queue.Full:
                    self._leave(page)  # far behind: it will come in again

    def welcome(self, want=None):
        """A page comes in: what it needs to start with. `want`: the heat maps it shows, for a film with
        objects and for one without, and whether in the listener's room (else the original mix); None for
        the classic view."""
        page = queue.Queue(WAITING)
        if want is not None and len(want) == 2:
            want = (*want, False)
        # A page made by another version of the add-on loads the new one.
        hello = {"version": self.version, "era": self.era, "idle": self.idle, "info": self.info, "tv": self.tv,
                 "remember": self.remember, "clock": None, "m": [], "objects": self.objects,
                 "speakers": self.speakers, "options": self.options, "heatroom": self.heat_room}
        if not self.idle and self.clock:
            hello["clock"] = self._clock()
            hello["m"] = [moment for _, moment in self.moments]
        page.put_nowait(("event: hello\ndata: %s\n\n" % json.dumps(hello, separators=(",", ":"))).encode())
        with self.lock:
            self.pages.append(page)
            self.wants[page] = want
            self._say(pages=len(self.pages))
        return page

    def _leave(self, page):
        if page in self.pages:
            self.pages.remove(page)
            self.wants.pop(page, None)
            self._say(pages=len(self.pages))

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
        """A page's play bar pauses the video, plays it on or seeks it (checked by player_wish): Kodi does
        it, and the pages see it in the film's time, as with the remote."""
        with self.lock:
            self._say(player=wish)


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


def player_wish(asked):
    """What a page's play bar asks: {"pause": true or false}, or {"seek": the film time to go to, in
    seconds}; ValueError for anything else."""
    if type(asked) is not dict or len(asked) != 1:
        raise ValueError("not a play bar's")
    if type(asked.get("pause")) is bool:
        return {"pause": asked["pause"]}
    seek = asked.get("seek")
    if type(seek) in (int, float) and 0 <= seek <= LONGEST:  # not a bool, nor NaN
        return {"seek": float(seek)}
    raise ValueError("not a play bar's")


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


def _whole_colours():
    """{setting of colours: what reads it and writes it out again, whole even when empty or not some}."""
    import colours as c

    return {
        "ball_colours": lambda text: c.ball_written(*c.ball_setting(text)),
        "speaker_colours": lambda text: c.speaker_written(*c.speaker_setting(text)),
        "heat_custom": lambda text: c.written(c.numbers(text, 2, 4, c.HEAT_FIRST)),
    }


def _options():
    """{setting: (its type, what checks a value)}: those of settings.xml that a page may change, each within
    what its setting allows. Not the remote's key, nor what starts this page and where."""
    whole = _whole_colours()
    return {
        # « Apparence de la scène »
        "room": ("Int", _whole(0, 2)), "room_frame": ("Int", _whole(0, 3)), "speaker_stands": ("Int", _whole(0, 2)),
        "seat": ("Int", _whole(0, 3)), "seat_opacity": ("Int", _whole(1, 100)),
        "screen": ("Bool", _switch), "screen_opacity": ("Int", _whole(1, 100)),
        "object_marks": ("Int", _whole(0, 2)), "only_objects": ("Bool", _switch),
        "ball_colours": ("String", _colours(whole["ball_colours"])),
        "speaker_colours": ("String", _colours(whole["speaker_colours"])),
        # « Apparence de la fenêtre »
        "corner": ("Int", _whole(0, 3)), "size": ("Int", _whole(60, 200, 10)), "opacity": ("Int", _whole(0, 100, 5)),
        "room_opacity": ("Int", _whole(0, 100, 5)), "rounded": ("Bool", _switch), "logo": ("Bool", _switch),
        "channels": ("Bool", _switch), "count": ("Bool", _switch),  # the pages' own: the TV never shows how many objects there are
        # The heat map of the TV, which the pages follow, and one's own colours for it
        "heatmap": ("Bool", _switch), "heat_objects": ("Int", _whole(0, 1)), "heat_flat": ("Int", _whole(0, 1)),
        "heat_colours": ("Int", _whole(0, 3)), "heat_original": ("Bool", _switch),
        "heat_custom": ("String", _colours(whole["heat_custom"])),
        # « Couleur d'accentuation »: of what is chosen, in Kodi's windows and on the pages
        "accent": ("Int", _whole(0, 3)),
        # The sound
        "offset_ms": ("Int", _whole(-500, 500, 5)), "prefer_truehd": ("Bool", _switch), "streamed": ("Bool", _switch),
    }


# Kodi's words the pages need for them (strings.po), as its own windows have them.
OPTION_WORDS = (
    32002, 32003, 32004, 32005, 32006, 32007, 32008, 32009, 32010, 32011, 32018, 32019, 32020, 32021, 32023, 32027,
    32030, 32032, 32044, 32045, 32046, 32047, 32048, 32049, 32051, 32082, 32085, 32088, 32108, 32110, 32111, 32212,
    32213,
    32243, 32244, 32245, 32246, 32247, 32248, 32249, 32250, 32301, 32302, 32303, 32311, 32312, 32313, 32321, 32322,
    32323, 32324, 32327, 32328, 32329, 32330, 32331, 32332, 32333, 32334, 32335, 32361, 32362, 32363, 32367, 32368,
    32309, 32372, 32373, 32376, 32383, 32384, 32385, 32388, 32389, 32390, 32393, 32394, 32398, 32399,
    32401, 32402, 32403, 32404, 32405, 32406, 32410, 32412, 32413, 32414, 32415, 32416, 32419, 32454, 32455,
    32420, 32421, 32426, 32428, 32429, 32430, 32431, 32440, 32441, 32442, 32443, 32445, 32446, 32447,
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
        "heat": stops(heat.COLOURS["green"]), "palettes": list(c.PALETTES),
    }


def options_told(addon):
    """{setting: its value now}, those of OPTIONS. Colours never chosen are empty in the settings: told as
    the windows would write them, which the pages read."""
    told, whole = {}, _whole_colours()
    for name, (kind, _) in _options().items():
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


def heat_tables(media=MEDIA, room="classic", frame="tight", tall=False):
    """What the pages' heat maps need of the TV's tables (tools/make_heat.py), as JSON: where each dot
    is, and what a sound at each place along the walls does to each ball on the floor; those of the room
    drawn (scene.ROOMS) in its frame (scene.FRAMES), "tall" or not (scene.room_tall()), if it has its own."""
    import scene

    table = lambda name: os.path.join(media, scene.room_file(media, name, room, frame, bool(tall)))  # noqa: E731
    with open(table("heat_dots.bin"), "rb") as file:
        dots = json.loads(file.readline())
    with open(table("heat_balls.bin"), "rb") as file:
        about = json.loads(file.readline())
        table = zlib.decompress(file.read())
    count = len(about["balls"])
    at = sum(wide * high for _, _, wide, high in about["balls"]) * 25  # heat.Balls.STEPS pictures of each
    heats = struct.unpack("<%dH" % (about["places"] * count), table[at : at + 2 * about["places"] * count])
    return json.dumps({"dots": dots["dots"], "depth": dots["depth"], "height": dots["height"],
                       "balls": [heats[k : k + count] for k in range(0, len(heats), count)]},
                      separators=(",", ":")).encode()


def _handler(hub):
    files = {"/": "index.html"}
    files.update({"/" + name: name for name in os.listdir(PAGE)})
    logos = {"/logo/" + name: name for name in os.listdir(MEDIA) if name.startswith("logo_") and name.endswith(".png")}
    tables = {}  # of each room drawn, made when a page first asks

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "SpatialVision"

        def log_message(self, *_):
            pass  # nothing of the kind in Kodi's log

        def do_GET(self):
            if not _allowed(self.client_address[0]):
                self._plain(403, "This page is only available on your home network.")
                return
            path, _, query = self.path.partition("?")
            if path == "/events":
                self._events(_want(query))
            elif path == "/clock":
                self._send(200, json.dumps({"now": time.monotonic()}).encode(), "application/json", "no-store")
            elif path in files:
                self._file(os.path.join(PAGE, files[path]))
            elif path in logos:
                self._file(os.path.join(MEDIA, logos[path]), "max-age=86400")  # asked for with the version
            elif path == "/heat":  # asked for with the add-on's version, the room, its frame and whether it is tall
                import scene

                asked = parse_qs(query)
                room = (asked.get("room") or ["classic"])[0]
                room = room if room in ("classic", "listening", "high") else "classic"
                frame = (asked.get("frame") or ["tight"])[0]
                frame = frame if frame in scene.FRAMES else "tight"
                tall = frame in scene.WIDE_FRAMES and (asked.get("tall") or [""])[0] == "1"
                if (room, frame, tall) not in tables:
                    tables[room, frame, tall] = heat_tables(room=room, frame=frame, tall=tall)
                self._send(200, tables[room, frame, tall], "application/json", "max-age=86400")
            else:
                self._plain(404, "Not found.")

        def do_POST(self):
            """/tv, {"on": true or false}: the room on the TV, or not.
            /remember, the same: whether that is kept from one video to the next.
            /speakers, what the speaker layout window saves (layout_wish): written in the settings.
            /options, {setting: value}, one or several of OPTIONS (options_wish): the same.
            /player, the play bar's {"pause": true or false} or {"seek": seconds} (player_wish): done by Kodi."""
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
                "/speakers": (hub.choose, layout_wish, 1024), "/options": (hub.change, options_wish, 1024),
                "/player": (hub.play, player_wish, 100),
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
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            if stamp:
                self.send_header("ETag", stamp)
            self.end_headers()
            self.wfile.write(body)

        def _events(self, want):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            page = hub.welcome(want)
            try:
                while True:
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
    options = json.loads(options)
    hub = Hub(_say, version())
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
