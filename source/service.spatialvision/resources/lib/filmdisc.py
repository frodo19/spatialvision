"""A Blu-ray that Kodi plays, for the pages that are given the film itself (film.py): which of its playlists is on, and what time
it is in it.

The sound's view (viewer.py) takes discs in folders of this machine only. Here an image of a disc (.iso) will do as well, and
either may be on the network, read through Kodi then.
"""

import os
import time
from urllib.parse import unquote

import udf
from bluray import INDEXES, Disc, Folder, Leads, open_streams
from clock import DiscClock
from film import OVER
from online import online

LOOK = 0.5  # seconds between two looks at which playlist is on
GONE = 2.0  # seconds without an answer after which none is any more
LISTS, LIST = "BDMV/PLAYLIST/", ".mpls"
IMAGE = ".iso"


def find(path):
    """(the disc's folder or its image, whether it is an image, its playlist when the name tells) from what Kodi says is
    playing; None for what is no Blu-ray, or one that cannot be read a second time."""
    name = None
    if path.startswith("bluray://"):
        root, _, inside = path[len("bluray://"):].partition("/")
        root = unquote(root)
        if root.startswith("udf://"):  # the image's own name is told in there, quoted once more
            root = unquote(root[len("udf://"):])
        root, last = root.rstrip("/"), inside.rpartition("/")[2]
        if last.lower().endswith(LIST):
            name = last[: -len(LIST)]
    elif path.lower().endswith(IMAGE):
        root = path
    else:
        root, found, inside = path.rpartition("/BDMV/")
        if not found or inside.lower() not in INDEXES:
            return None
    return (root, root.lower().endswith(IMAGE), name) if root.startswith(("/",) + OVER) and not online(path) else None


class _Far:
    """A disc's folder on the network, with the calls of bluray.Folder."""

    def __init__(self, open_it, names):
        self.open, self.names = open_it, names

    def size(self, name):
        with self.open(name) as file:
            return file.seek(0, 2)

    def close(self):
        pass


class DiscFilm:
    """The one that plays. follow() keeps it current."""

    def __init__(self, path, found, open_it, names):
        """`path`: as Kodi tells it, `found`: what find() made of that; `open_it`(path): opens a file as Kodi can, `names`(folder):
        the files in one."""
        self.path, (self.place, self.image, self._told) = path, found
        self._open, self._names = open_it, names
        self.playlist = self.clock = self._leads = None  # the one that is on, its time (clock.DiscClock)
        plain = self.place.startswith("/") and not self.image
        self._disc = None if self._told else Disc(self.place, open_streams) if plain else Disc(self.place, None, self._shelf)
        self._found, self._seen, self._looked = None, time.monotonic(), 0.0

    def open(self, name=""):
        """A file of the disc's folder, or its image: for film.Door."""
        return self._open(self.place + "/" + name if name else self.place)

    def _shelf(self):
        """The disc's files."""
        if self.image:
            return udf.Image(self.open())
        return Folder(self.place) if self.place.startswith("/") else _Far(self.open, lambda folder: self._names(self.place + "/" + folder + "/"))

    def follow(self, player):
        """To be called often: a menu shows by how Kodi's time goes."""
        at, told, name = time.monotonic(), player.getTime(), self._told
        if self._disc:
            if at - self._looked >= LOOK:
                self._looked = at
                found = self._disc.playing(told, player.getTotalTime())
                if found or at - self._seen > GONE:  # between two streams none is open
                    self._found = found
                if found:
                    self._seen = at
            menu = self._disc.in_menu(told, at, player.paused)
            name = None if menu or not self._found else os.path.basename(self._found)[: -len(LIST)]
        if name != self.playlist:
            self.close()
            self.playlist = name
            if name:
                self._leads = Leads(LISTS + name + LIST, told, self._shelf)
                self.clock = DiscClock(self._leads)

    def close(self):
        if self._leads:
            self._leads.close()
        self.playlist = self.clock = self._leads = None


def of(path, open_it, names):
    """The Blu-ray that is, None for any other film."""
    found = find(path)
    return found and DiscFilm(path, found, open_it, names)
