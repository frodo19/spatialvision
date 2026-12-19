"""Tell where an Atmos track has its fixed channels, once for the whole film.

But for the LFE, Atmos sends its channels as objects like any other, and an
object may well rest at a speaker's place for a while. What sets a channel apart
is that its place is taken from one end of the film to the other. Often by the
same object; but in many films they change places between two scenes, and then
only the places are always the same. There may be scenes without them, too; but
all seven around the listener are hardly ever taken at once by anything else. So
a few moments all over the film are decoded, apart from what is being shown:

  python3 channels.py <film> <track number> <film's length>

That ends when its input closes; it answers with one JSON line. The answer is
remembered, as it takes some ten seconds.
"""

import json
import math
import os
import shutil
import subprocess
import sys
import threading
import time

from scene import EXACT, NEAR, SILENT_DB, SPOTS

SHARE = 0.75  # of the moments, those at which a channel's place is taken
LAG = 0.25  # by which one side of the room may lack that, if the other makes up for it
HEARD = 0.25  # of the moments, those at which an object has to be heard to be judged itself
LEAST = 5  # channels; with fewer, they are sounds like the others
AROUND = [spot for spot in SPOTS if not spot[2]]  # the places at the height of the ears
WHOLE = 0.4  # of the moments, those at which all of these are taken if they are channels
MOMENTS = 12  # looked at
MORE = 3  # times as many, when they do not agree
LENGTH = 2.0  # seconds each
PATIENCE = 8.0  # seconds one may take
KEPT = 500  # films remembered
RULE = 2  # what was found by an earlier one is looked for again


def _within(places, spot, reach):
    return bool(places) and all(math.dist(each, spot) <= reach for each in places)


def _judge(moments, spot):
    """(share of the moments at which the place is taken, the object that has it for good).

    An object may have it and yet be moved a little at times: it is the one, if
    nobody else is ever there without it.
    """
    taken = [{index for index, (places, _) in moment.items() if _within(places, spot, EXACT)}
             for moment in moments]
    near = [{index for index, (places, _) in moment.items() if _within(places, spot, NEAR)}
            for moment in moments]
    share, owner = sum(map(bool, taken)) / len(moments), None
    for index in sorted(set().union(*near)):
        heard = [index in there for there, moment in zip(near, moments)
                 if index in moment and moment[index][1] > SILENT_DB]
        if len(heard) < HEARD * len(moments) or sum(heard) <= share * len(heard):
            continue
        if all(index in there for there, some in zip(near, taken) if some):
            share, owner = sum(heard) / len(heard), index
    return share, owner


def decide(moments):
    """{place: object, or None for whichever is there}, from {index: (places, loudest dB)} at each."""
    judged = {spot: _judge(moments, spot) for spot in SPOTS}
    channels = {}
    for spot, (share, owner) in judged.items():
        other = judged[-spot[0], spot[1], spot[2]][0]  # speakers come in pairs
        if share + other >= 2 * SHARE and min(share, other) >= SHARE - LAG:
            channels[spot] = owner
    whole = sum(all(any(_within(places, spot, EXACT) for places, _ in moment.values()) for spot in AROUND)
                for moment in moments)
    if whole >= WHOLE * len(moments):
        channels = {**dict.fromkeys(AROUND), **channels}
    return channels if len(channels) >= LEAST else {}


def around(channels):
    """Those at the height of the ears."""
    return {spot: owner for spot, owner in channels.items() if not spot[2]}


def sure(moments):
    """Whether either half of the moments says the same as all of them."""
    places = decide(moments).keys()
    return all(decide(moments[half::2]).keys() == places for half in (0, 1))


def guess(places):
    """The same from where each sound is at one moment, {index: place}, until more is known."""
    return dict.fromkeys(decide([{index: ([place], SILENT_DB) for index, place in places.items()}]))


def _moment(open_film, track_number, start, stopped):
    from feeder import QUICK, Feeder

    feeder = Feeder(open_film, track_number, start, lambda text: None, lead=QUICK, blind=0.0)
    feeder.poll(start + LENGTH)
    found, known, until = {}, start, time.monotonic() + PATIENCE
    try:
        while known < start + LENGTH and time.monotonic() < until and not feeder.error:
            if stopped.wait(0.02):
                return None
            while feeder.events:
                known, kind, index, values = feeder.events.popleft()
                places, loudest, fixed = found.get(index, ([], -200.0, False))
                if kind == "xyz":
                    places.append(tuple(values[:3]))
                elif kind == "level":
                    loudest = max(loudest, values[0])
                elif kind == "meta":
                    fixed = bool(values[0])
                found[index] = places, loudest, fixed
    finally:
        feeder.close()
    return {index: each[:2] for index, each in found.items() if not each[2]}


def survey(path, track_number, seconds, stopped):
    """The channels of a track, None when it was stopped or cannot be told."""
    # Opened but once: a box's driver for NTFS disks may hang for good when a busy disk
    # takes too long to open a file. A playlist is small, and has to be found by its name.
    film = None if path.lower().endswith(".mpls") else os.open(path, os.O_RDONLY)

    def open_film():
        return open(path if film is None else os.dup(film), "rb", buffering=1 << 17)

    count, moments = min(MOMENTS, int(seconds / (2 * LENGTH))), []
    # All over the film, then between these.
    for turn in (1, 0, 2) if count == MOMENTS else (1,):
        for number in range(turn, MORE * count, MORE):
            # But for the titles at both ends.
            start = seconds * (0.04 + 0.88 * (number + 0.5) / (MORE * count))
            moment = _moment(open_film, track_number, start, stopped)
            if moment is None:
                return None
            if moment:
                moments.append(moment)
        if turn == 1 and len(moments) > 2 and sure(moments):
            break
    return decide(moments) if len(moments) > 2 else None


def _from_list(pairs):
    return {tuple(place): index for place, index in pairs}


class Survey:
    """The above in a process of its own."""

    def __init__(self, path, track_number, seconds):
        env = {name: value for name, value in os.environ.items() if not name.startswith("PYTHON")}
        self.begun = time.monotonic()
        self._proc = subprocess.Popen(
            ["nice", "-n", "15", shutil.which("python3") or "/usr/bin/python3",
             os.path.abspath(__file__), path, str(track_number), repr(seconds)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
        )

    def over(self):
        return self._proc.poll() is not None

    def channels(self):
        """What it found, once it is over."""
        try:
            return _from_list(json.loads(self._proc.stdout.read()))
        except (ValueError, TypeError):
            return None

    def close(self):
        self._proc.stdin.close()
        try:
            self._proc.wait(3)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.wait()
        self._proc.stdout.close()


class Memory:
    """What was found for the films seen before, in a file."""

    def __init__(self, folder):
        self._file = os.path.join(folder, "channels.json")
        try:
            with open(self._file, encoding="utf-8") as source:
                kept = json.load(source)
            self._films = dict(kept["films"]) if kept["rule"] == RULE else {}
        except (OSError, ValueError, TypeError, KeyError):
            self._films = {}

    @staticmethod
    def _key(path, track_number):
        return "%s|%d|%d" % (path, os.path.getsize(path), track_number)

    def get(self, path, track_number):
        try:
            found = self._films.get(self._key(path, track_number))
            return None if found is None else _from_list(found)
        except (OSError, ValueError, TypeError):
            return None

    def put(self, path, track_number, channels):
        try:
            self._films[self._key(path, track_number)] = list(channels.items())
            self._films = dict(list(self._films.items())[-KEPT:])
            os.makedirs(os.path.dirname(self._file), exist_ok=True)
            with open(self._file + ".new", "w", encoding="utf-8") as out:
                json.dump({"rule": RULE, "films": self._films}, out)
            os.replace(self._file + ".new", self._file)
        except OSError:
            pass  # it is looked at again next time


def main(path, track_number, seconds):
    stopped = threading.Event()

    def watch():
        while os.read(0, 4096):
            pass
        stopped.set()

    threading.Thread(target=watch, daemon=True).start()
    found = survey(path, int(track_number), float(seconds), stopped)
    if found is not None:
        print(json.dumps(list(found.items())))


if __name__ == "__main__":
    main(*sys.argv[1:])
