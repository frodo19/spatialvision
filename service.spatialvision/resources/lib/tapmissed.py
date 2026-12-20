"""Get what went by unseen of a streamed film, though nothing of it can be told without.

Kodi reads an MP4's index, or the start of a transport stream, only once, when it opens the film.
If the add-on comes later, Kodi is asked to read that much again: a few megabytes.
"""

import os
import tempfile
import threading

from mp4audio import Mp4File

START = 4 << 20  # bytes of a transport stream in which its clock shows up for sure


def _index(source):
    return Mp4File.index(source)


def _start(source):
    return source.read(START)


PARTS = {"index": _index, "start": _start}


def fetch(what, opening, done, log):
    """Read that part behind the film; `done` is told in which file it is then, for it to remove."""

    def read():
        try:
            with opening() as source:
                contents = PARTS[what](source)
        except Exception as err:  # noqa: BLE001 - such a film is simply not shown
            log("the film's %s cannot be read again: %s: not shown" % (what, type(err).__name__))
            return
        handle, name = tempfile.mkstemp(prefix="spatialvision-")
        with open(handle, "wb") as file:
            file.write(contents)
        log("the film's %s had gone by, %.1f MB were read again" % (what, len(contents) / 1e6))
        done(name)

    threading.Thread(target=read, daemon=True).start()


def take(name):
    """What such a file holds."""
    with open(name, "rb") as file:
        contents = file.read()
    os.unlink(name)
    return contents
