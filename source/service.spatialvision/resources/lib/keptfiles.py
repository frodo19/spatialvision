"""The files the pictures are written in, each used again once Kodi has left it. A new one has the box find and clear its memory
first, page by page, and take it back in the end: that takes longer than to write the picture.

Kodi leaves one by giving it another name (LEFT): whoever would still open it finds nothing, as if it were gone.
"""

import collections
import ctypes
import mmap
import os
import struct
import time

HEAD, LEFT = 128, ".left"
CALM = 0.1  # seconds one that is left is let alone: Kodi may just be reading it
MOST = 8  # that wait to be used again; there are more after Kodi stood still, one goes with each picture made


def head(wide, high):
    """What a DDS file begins with: Kodi gives such a picture to the graphics chip as it is."""
    return (b"DDS " + struct.pack("<7I44x", 124, 0x81007, high, wide, 4 * wide * high, 0, 0)
            + struct.pack("<II4s5I", 32, 4, b"ARGB", 32, 0, 0, 0, 0) + struct.pack("<5I", 0x1000, 0, 0, 0, 0))


class File:
    """A new one there, of a picture of that size: its points are to be written in `points`."""

    def __init__(self, path, wide, high):
        self.path, self.size, self.since = path, (wide, high), 0.0
        count = 4 * wide * high
        file = os.open(path, os.O_RDWR | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.ftruncate(file, HEAD + count)
            place = mmap.mmap(file, HEAD + count)
        finally:
            os.close(file)
        place[:HEAD] = head(wide, high)
        self.points = (ctypes.c_char * count).from_buffer(place, HEAD)


class Files:
    """Those of a directory."""

    def __init__(self, directory):
        self._dir, self._given, self._spare = directory, {}, collections.deque()

    def at(self, path, wide, high):
        """One for a picture of that size, there from now on."""
        now = time.monotonic()
        self._gather(now)
        found = next((each for each in self._spare if each.size == (wide, high) and now - each.since > CALM), None)
        if found:
            self._spare.remove(found)
            os.rename(found.path, path)
            found.path = path
        else:
            found = File(path, wide, high)
        self._given[os.path.basename(path)] = found
        if len(self._spare) > MOST:
            self._end(self._spare.popleft())
        return found

    def _gather(self, now):
        """Those that Kodi has left meanwhile."""
        for name in os.listdir(self._dir):
            found = name.endswith(LEFT) and self._given.pop(name[:-len(LEFT)], None)
            if found:
                found.path, found.since = os.path.join(self._dir, name), now
                self._spare.append(found)

    def clear(self):
        """No picture is wanted for a while: what waits takes the box's memory for nothing."""
        self._gather(0.0)
        while self._spare:
            self._end(self._spare.popleft())

    @staticmethod
    def _end(file):
        try:
            os.unlink(file.path)
        except OSError:
            pass


def leave(path):
    """Kodi has no use for that one any more."""
    try:
        os.rename(path, path + LEFT)
    except OSError:
        pass
