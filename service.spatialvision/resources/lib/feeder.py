"""Decode the film's object track a little ahead of the picture.

One Feeder covers one uninterrupted stretch of playback of one track. A seek or
a change of track starts another: the engine is ready again in about a quarter
of a second, and nothing of the old position can leak into the new one.
"""

import collections
import threading
import time

from container import open_container
from engine import CODECS, Engine
from mkvaudio import truehd_units

# Seconds decoded ahead of the picture: the room is given each object's way for the next seconds,
# and the further the scene is known, the longer those ways may be. The engine is three times as
# quick as the film or more: once that far ahead, it only follows, as it would at any lead.
LEAD = 4.0
# But its levels come once a frame of its own time: decoded in haste, they are far apart in the
# film's. So only the first seconds go as quick as it can, as before, and the rest little by little.
QUICK = 2.0  # seconds ahead at once
GROW = 0.5  # seconds further each second, from then on
QUIET = 0.2  # seconds without being told the picture's time after which it is taken to go on
BLIND = 3.0  # seconds it is taken to go on, at most
TRUEHD_SYNC = b"\xf8\x72\x6f\xba"


def _wanted(address):
    """The few of the engine's messages that _on_message makes use of."""
    return address.startswith(
        ("/omniphony/object/", "/omniphony/spatial/frame", "/omniphony/meter/object/")
    ) and not address.endswith("/gains")


class Feeder:
    """`codec`, if known, has the engine open while the film is opened; `engine` is one already open."""

    def __init__(self, open_file, track_number, start, log, lead=LEAD, codec=None, engine=None, blind=BLIND):
        self.events = collections.deque()  # (film time, kind, object index, values)
        self.clock = start  # the picture's time, kept current by the owner
        self.label = ""  # what the engine says the stream is
        self.fed_until = start
        self.error = None
        self.has_objects = False
        self.lead = lead  # seconds fed ahead of the clock
        self.blind = blind  # seconds the film is taken to go on while nothing is told
        self._open_file = open_file
        self._track_number = track_number
        self._start = start
        self._log = log
        self._source = None
        self._stop = threading.Event()
        self._codec = codec
        self._engine = None
        if engine is not None and engine.alive():
            engine.on_message, engine.on_status, engine.wanted = self._on_message, self._on_status, _wanted
            self._engine = engine
        elif engine is not None:
            engine.kill()
        self._origin = None  # film time of the first unit fed
        self._began = None  # and when, on the monotonic clock
        self._first_sample = None
        self._now = start
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def poll(self, clock):
        """Told the picture's time, like a RemoteFeeder."""
        self.clock = clock

    def close(self):
        self._stop.set()
        if self._engine:
            self._engine.kill()
        self._thread.join(3)

    @property
    def clock(self):
        return self._clock

    @clock.setter
    def clock(self, value):
        # Told again and again, even while the film is paused.
        self._clock, self._told_at = value, time.monotonic()

    def ahead(self):
        """Seconds to be fed ahead of the clock by now."""
        if self._began is None:
            return min(self.lead, QUICK)
        return min(self.lead, QUICK + GROW * (time.monotonic() - self._began))

    def feed_to(self):
        """The film time up to which to feed by now. While Kodi says nothing, busy making the room's
        controls for a second or two, the film is taken to go on: else the scene would be known no
        further than the picture once it is done."""
        quiet = time.monotonic() - self._told_at - QUIET
        return self._clock + min(max(0.0, quiet), self.blind) + self.ahead()

    def _engine_for(self, codec):
        """The engine open for that codec, started now if need be."""
        if self._engine is not None and self._engine.codec != codec:
            self._engine.kill()
            self._engine = None
        if self._engine is None and not self._stop.is_set():
            self._engine = Engine(codec, self._on_message, self._on_status, wanted=_wanted)
        return self._engine

    def _run(self):
        try:
            if self._codec in CODECS:
                self._engine_for(self._codec)  # it opens while the film is read
            film, track = self._open()
            engine = self._engine_for(track.codec)
            if self._stop.is_set():
                return
            self._feed(film, track, engine)
        except (BrokenPipeError, ValueError) as err:
            # What a kill() from close() looks like from here; otherwise the
            # engine gave up on the stream.
            if not self._stop.is_set():
                self.error = "engine stopped: %s" % err
        except Exception as err:  # noqa: BLE001 - reported, never fatal to playback
            self.error = "%s: %s" % (type(err).__name__, err)
        finally:
            if self.error:
                self._log(self.error)
            if self._engine and (self._stop.is_set() or self.error):
                self._engine.kill()
                self._engine.release()
            if self._source:
                self._source.close()

    def _open(self):
        """The film and its track, or what can be asked for the same."""
        self._source = self._open_file()
        film = open_container(self._source)
        return film, next(t for t in film.tracks if t.number == self._track_number)

    def news(self):
        """What changed since the last time, for who is in another process."""
        return {
            "label": self.label, "error": self.error,
            "fed_until": self.fed_until, "has_objects": self.has_objects,
            "events": [self.events.popleft() for _ in range(len(self.events))],
        }

    def _feed(self, film, track, engine):
        truehd = track.codec == "A_TRUEHD"
        pending = 0
        for when, frame in film.packets(track, self._start):
            if frame is None:  # none to be had yet
                if pending:
                    engine.flush_pipe()
                    pending = 0
                if self._stop.wait(0.02):
                    return
                continue
            if when < self._start:
                continue
            while when > self.feed_to():
                if pending:
                    engine.flush_pipe()
                    pending = 0
                if self._stop.wait(0.02):
                    return
            if self._stop.is_set():
                return
            if self._origin is None:
                # TrueHD decodes from a major sync only, several a second.
                if truehd and frame[4:8] != TRUEHD_SYNC:
                    continue
                self._origin, self._began = when, time.monotonic()
            for unit in truehd_units(frame) if truehd else (frame,):
                engine.feed(unit)
            self.fed_until = when
            pending += 1
        engine.drain()

    # The two callbacks below run on the engine's reader threads.

    def _on_status(self, code, text):
        self._log("engine [%d] %s" % (code, text))
        if text.startswith("stream ") and "source_label=" in text:
            label = text.split("source_label=", 1)[1].split(" ", 1)[0]
            self.label = label.replace("_", " ")

    def _on_message(self, address, values):
        parts = address.split("/")
        if len(parts) < 4 or parts[1] != "omniphony":
            return
        if parts[2] == "spatial" and parts[3] == "frame":
            # Everything that follows describes the audio from this sample on.
            if self._first_sample is None:
                self._first_sample = values[0]
            self._now = self._origin + (values[0] - self._first_sample) / 48000.0
        elif self._first_sample is None:
            return
        elif parts[2] == "object" and len(parts) == 5:
            if parts[4] in ("xyz", "aed", "meta", "remove"):
                if parts[4] == "meta" and not values[0]:
                    self.has_objects = True
                self.events.append((self._now, parts[4], int(parts[3]), values))
        elif parts[2] == "meter" and parts[3] == "object" and len(parts) == 5:
            self.events.append((self._now, "level", int(parts[4]), values))


def candidates(tracks, active_index, prefer_truehd=True):
    """Tracks worth trying, best first.

    The track being listened to comes first, unless it cannot carry objects or
    is a lesser one beside a TrueHD track: film dubs often come as plain DTS
    next to the original's Atmos, whose effects move the same way. Of two alike,
    the one in the language listened to comes first.
    """
    active = tracks[active_index] if 0 <= active_index < len(tracks) else None
    usable = [t for t in tracks if t.codec in CODECS]
    # Plain Dolby Digital never has objects: no use trying it for them.
    usable = [t for t in usable if t is active or t.codec != "A_AC3"] or usable

    def rank(track):
        if track is active and (track.codec == "A_TRUEHD" or not prefer_truehd):
            return 0
        if track.codec == "A_TRUEHD" and prefer_truehd:
            return 1
        if track is active:
            return 2
        return 3 if prefer_truehd else 9

    ordered = sorted(usable, key=lambda t: (rank(t), active and t.language != active.language))
    return ordered if prefer_truehd else [t for t in ordered if t is active]
