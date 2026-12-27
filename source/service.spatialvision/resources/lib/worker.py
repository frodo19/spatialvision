"""Run a Feeder in a process of its own, and talk to one from Kodi.

Python runs one thread at a time, and Kodi lets an add-on at its controls for
2 ms a frame only. With the decoding threads inside Kodi, they held Python at
that very moment for half of the frames, which then showed nothing new.

  python3 worker.py <film> <track number> <start> [<codec>]
  python3 worker.py --spare <codec>

It is told the film's time on its input, one number a line, until that closes;
it answers with JSON lines holding what changed since the one before. A spare
one starts Python and opens the engine beforehand, which takes half a second,
then waits for a first line: [film, track number, start] in JSON.
"""

import collections
import json
import os
import select
import shutil
import subprocess
import sys
import time

PERIOD = 0.05  # seconds after which there is a line of events, be it told nothing meanwhile: as often as it is, else
LOOK_EVERY = 1.0  # seconds between two looks at the spare process, and at the memory left for it
GIVE_UP = 120.0  # seconds without one, after one stopped by itself

_spares = {}  # codec -> a spare process, waiting
_given_up = {}  # codec -> when one stopped by itself
_looked_at = -LOOK_EVERY


class News:
    """What is known here of a Feeder in another process."""

    def __init__(self, start, log):
        self.events = collections.deque()
        self.label, self.error, self.over = "", None, False
        self.fed_until, self.has_objects = start, False
        self._log = log

    def take(self, news):
        for text in news.get("log", ()):
            self._log(text)
        self.events.extend(news.get("events", ()))
        self.fed_until = news["fed_until"]
        self.label, self.error, self.over = news["label"], news["error"], news["over"]
        self.has_objects = news["has_objects"]


def _process(*args):
    # Kodi's own Python settings are not for another Python.
    env = {name: value for name, value in os.environ.items() if not name.startswith("PYTHON")}
    return subprocess.Popen(
        ["nice", "-n", "5", shutil.which("python3") or "/usr/bin/python3", os.path.abspath(__file__), *args],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0, env=env,
    )


def _end(proc):
    try:
        proc.stdin.close()  # its sign to stop the engine and leave
    except OSError:
        pass
    try:
        proc.wait(2)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
    proc.stdout.close()


def spare(codec):
    """Have one process ready for that codec, the next one to be asked for, if the box has the memory."""
    global _looked_at
    for other in [each for each in _spares if each != codec]:
        _end(_spares.pop(other))
    now = time.monotonic()
    if now - _looked_at < LOOK_EVERY:
        return
    _looked_at = now
    proc = _spares.get(codec)
    if proc is not None and proc.poll() is not None:  # it stopped by itself: the engine may not open here
        _end(_spares.pop(codec))
        _given_up[codec], proc = now, None
    from engine import CODECS, room_to_spare

    if proc is not None and not room_to_spare():
        _end(_spares.pop(codec))  # memory is short: it goes as it came
    elif proc is None and codec in CODECS and now - _given_up.get(codec, -GIVE_UP) >= GIVE_UP and room_to_spare():
        try:
            _spares[codec] = _process("--spare", codec)
        except OSError:
            _given_up[codec] = now


def drop_spares():
    """Nothing more is to be decoded for a while."""
    for codec in list(_spares):
        _end(_spares.pop(codec))


class RemoteFeeder(News):
    """Looks like a Feeder; poll() has to be called for news of it."""

    def __init__(self, path, track_number, start, log, codec=None):
        super().__init__(start, log)
        self._left = b""
        proc = _spares.pop(codec, None)
        if proc is not None and proc.poll() is None:
            try:
                proc.stdin.write(json.dumps([path, track_number, start]).encode() + b"\n")
            except OSError:
                _end(proc)
                proc = None
        elif proc is not None:
            _end(proc)
            proc = None
        self._proc = proc or _process(path, str(track_number), repr(start), codec or "")
        os.set_blocking(self._proc.stdout.fileno(), False)

    def poll(self, clock):
        try:
            self._proc.stdin.write(b"%.3f\n" % clock)
        except OSError:
            self.error = self.error or "the decoding process stopped"
        while True:
            data = self._proc.stdout.read(1 << 16)
            if not data:  # None: nothing yet, b"": it ended
                return
            *lines, self._left = (self._left + data).split(b"\n")
            for line in lines:
                self.take(json.loads(line))

    def close(self):
        _end(self._proc)


def _first_line():
    """For a spare: what it is to decode, and what came after it. None if it is not needed after all."""
    left = b""
    while b"\n" not in left:
        data = os.read(0, 4096)
        if not data:
            return None
        left += data
    line, left = left.split(b"\n", 1)
    return json.loads(line), left


def main(*args):
    from feeder import Feeder

    engine, left = None, b""
    if args[0] == "--spare":
        from engine import Engine

        codec = args[1]
        engine = Engine(codec, lambda address, values: None)
        told = _first_line()
        if told is None:
            engine.kill()
            return
        (path, track_number, start), left = told
    else:
        path, track_number, start = args[:3]
        codec = args[3] if len(args) > 3 else ""
    logs = []
    feeder = Feeder(
        lambda: open(path, "rb", buffering=1 << 17), int(track_number), float(start), logs.append,
        codec=codec or None, engine=engine,
    )
    try:
        while True:
            if b"\n" not in left and select.select([0], [], [], PERIOD)[0]:
                told = os.read(0, 4096)
                if not told:
                    return
                left += told
            if b"\n" in left:  # the last time told, the rest of a number cut in two kept for later
                *whole, left = left.split(b"\n")
                feeder.clock = float(whole[-1])
            news = dict(feeder.news(), log=[logs.pop(0) for _ in range(len(logs))])
            os.write(1, json.dumps(news, separators=(",", ":")).encode() + b"\n")
    except BrokenPipeError:
        pass  # Kodi is gone
    finally:
        feeder.close()


if __name__ == "__main__":
    main(*sys.argv[1:])
