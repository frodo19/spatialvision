"""A Blu-ray kept as a folder: which of its playlists is on, and that playlist's sound.

Kodi plays one through its `index.bdmv`, and goes on giving that name whatever
the disc's menu starts. What is on can still be told: Kodi has the stream file
open, and gives the whole playlist's length. Its time counts from the start of
the playlist, which may be many stretches of streams put end to end.

That time is ahead of the picture, see Leads. And while a menu is there, it is
no use at all: it is that of the place Kodi reads, some seconds further.
"""

import bisect
import os
import struct
import threading
import time
from urllib.parse import unquote

from tsaudio import TsError, TsFile

TICKS = 45000.0  # a second, in a playlist
INDEXES = ("index.bdmv", "movieobject.bdmv")
BLOCK = 32  # packets that Kodi reads at once
BEHIND, FURTHER = 9.0, 13.0  # seconds around the picture for which leads are kept
QUICK, SLOW = 0.4, 0.6  # seconds between two times told: in a film, and in a menu


class Folder:
    """A disc's files by their names within it, as "BDMV/STREAM/00001.m2ts"; udf.Image has the same calls."""

    def __init__(self, root):
        self._root = root

    def open(self, name):
        return open(os.path.join(self._root, *name.split("/")), "rb", buffering=1 << 18)

    def names(self, folder):
        return os.listdir(os.path.join(self._root, *folder.split("/")))

    def size(self, name):
        return os.path.getsize(os.path.join(self._root, *name.split("/")))

    def close(self):
        pass


class Playlist:
    def __init__(self, path, shelf=None):
        """`shelf`: where the disc's files are, `path` then being its name within the disc."""
        self.path = path
        with shelf.open(path) if shelf else open(path, "rb") as source:
            data = source.read()
        if data[:4] != b"MPLS":
            raise ValueError("not a Blu-ray playlist")
        at, = struct.unpack_from(">I", data, 8)
        count, = struct.unpack_from(">H", data, at + 6)
        self.items = []  # (stream's name, time in it at which it starts, same for its end, film time)
        self.seconds = 0.0
        self.languages = {}  # of the streams, by number
        self.videos = []  # (the stream's number, its kind, pictures a second as a number too)
        pos = at + 10
        for _ in range(count):
            size, = struct.unpack_from(">H", data, pos)
            name = data[pos + 2 : pos + 7].decode("ascii")
            first, last = (ticks / TICKS for ticks in struct.unpack_from(">II", data, pos + 14))
            self.items.append((name, first, last, self.seconds))
            self.seconds += last - first
            if len(self.items) == 1:
                self._streams(data, pos + 34, data[pos + 12] & 0x10)
            pos += 2 + size

    def _streams(self, data, pos, angles):
        if angles:
            pos += 2 + (data[pos] - 1) * 10
        videos, sounds = data[pos + 4], data[pos + 5]
        pos += 16
        for number in range(videos + sounds):
            entry = data[pos + 1 : pos + 1 + data[pos]]
            pos += 1 + data[pos]
            about = data[pos + 1 : pos + 1 + data[pos]]
            pos += 1 + data[pos]
            if number >= videos and entry[:1] == b"\1":
                self.languages[entry[1] << 8 | entry[2]] = about[2:5].decode("latin-1")
            elif entry[:1] == b"\1" and len(about) > 1:
                self.videos.append((entry[1] << 8 | entry[2], about[0], about[1] & 15))


class PlaylistFile:
    """Reads a playlist's sound with the calls of a MkvFile."""

    def __init__(self, path):
        self._playlist = Playlist(path)
        self._folder = os.path.join(os.path.dirname(os.path.dirname(path)), "STREAM")
        with self._open(self._playlist.items[0][0]) as source:
            # Kodi leaves out the Dolby Digital within a TrueHD stream here.
            self.tracks = [track for track in TsFile(source).tracks if not track.core]
        for track in self.tracks:
            track.language = self._playlist.languages.get(track.pid, track.language)

    def _open(self, name):
        return open(os.path.join(self._folder, name + ".m2ts"), "rb", buffering=1 << 17)

    def audio_tracks(self):
        return self.tracks

    def packets(self, track, start=0.0):
        """Yield (seconds, frame) for one track, from `start` on."""
        for name, first, last, since in self._playlist.items:
            if since + last - first <= start:
                continue
            with self._open(name) as source:
                for when, unit in TsFile(source).units(track, first + max(0.0, start - since)):
                    if when >= last:
                        break
                    yield since + when - first, unit


def entry_points(path, shelf=None):
    """[(time, packet)] at which a stream can be entered, from its .clpi file."""
    with shelf.open(path) if shelf else open(path, "rb") as source:
        data = source.read()
    at, = struct.unpack_from(">I", data, 16)
    top = at + 6
    if not data[top + 1]:
        return []
    numbers = int.from_bytes(data[top + 4 : top + 10], "big")
    coarse, fine = numbers >> 18 & 0xFFFF, numbers & 0x3FFFF
    table = top + struct.unpack_from(">I", data, top + 10)[0]
    finer = table + struct.unpack_from(">I", data, table)[0]
    rows = [struct.unpack_from(">II", data, table + 4 + 8 * row) for row in range(coarse)]
    ends = [first >> 14 for first, _ in rows[1:]] + [fine]
    found = []
    for (first, packet), end in zip(rows, ends):
        for number in range(first >> 14, end):
            value, = struct.unpack_from(">I", data, finer + 4 * number)
            place = packet & ~0x1FFFF | value & 0x1FFFF
            if place < packet:
                place += 0x20000
            ticks = ((first & 0x3FFE) << 18) + ((value >> 17 & 0x7FF) << 8)
            found.append((ticks / TICKS, place))
    return found


class Leads:
    """How far ahead of the picture Kodi's time for a Blu-ray is, along the playlist.

    At each entry point, one a second or so, Kodi takes the time of the picture
    there for that of whatever it gets first from that place on. Mostly it is
    sound, which a disc holds well after the pictures it goes with: the time is
    ahead by as much, 0.7 s on some discs.
    """

    def __init__(self, path, now, shelf=None):
        """`shelf`(): opens the disc's files, `path` then being the playlist's name within it; done aside, as it may take a while."""
        self.now = now  # the picture's time, kept current by the owner
        self._shelf = shelf
        if not shelf:
            self._playlist, path = Playlist(path), "BDMV/PLAYLIST/" + os.path.basename(path)
            self._files = Folder(os.path.dirname(os.path.dirname(os.path.dirname(self._playlist.path))))
        self._path = path
        self._known = {}  # (stream's name, packet) -> its leads, see TsFile.first_over
        self._around = [], []  # film times around now, and their leads
        self._stop = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def close(self):
        self._stop.set()

    def at(self, when):
        """The leads of what is read at that film time, one for each way Kodi may go.

        None while they are not known.
        """
        times, leads = self._around
        number = bisect.bisect_right(times, when + 0.001) - 1
        return leads[number] if number >= 0 and when < times[-1] + 2.0 else None

    def _run(self):
        if self._shelf:
            try:
                self._files = self._shelf()
                self._playlist = Playlist(self._path, self._files)
            except Exception:  # noqa: BLE001 - an odd disc: it goes without
                return
        try:
            self._go_along()
        finally:
            self._files.close()

    def _go_along(self):
        points = {}
        looked_at = None
        while not self._stop.wait(0.1):
            now, times, leads = self.now, [], []
            if looked_at is not None and abs(now - looked_at) < 1.0:
                continue
            looked_at = now
            for name, first, last, since in self._playlist.items:
                if since + last - first < now - BEHIND or since > now + FURTHER:
                    continue
                try:
                    if name not in points:
                        points[name] = entry_points("BDMV/CLIPINF/" + name + ".clpi", self._files)
                    low = bisect.bisect_left(points[name], (max(first - 0.01, now - BEHIND + first - since),))
                    high = bisect.bisect_left(points[name], (min(last, now + FURTHER + first - since),))
                    here = [(since + when - first, when, place) for when, place in points[name][low:high]]
                    self._look(name, [each for each in here if (name, each[2]) not in self._known])
                except (OSError, ValueError, IndexError, struct.error, TsError):
                    continue  # it goes without
                for film, _, place in here:
                    if self._known.get((name, place)):
                        times.append(film)
                        leads.append(self._known[name, place])
                if abs(self.now - now) > 2.0:
                    looked_at = None  # a seek: look there
                    break
            self._around = times, leads

    def _look(self, name, wanted):
        if not wanted:
            return
        with self._files.open("BDMV/STREAM/" + name + ".m2ts") as source:
            film = TsFile(source)
            # The picture first, then what Kodi has read ahead.
            for _, when, place in sorted(wanted, key=lambda each: (each[0] < self.now, each[0])):
                if self._stop.is_set():
                    return
                over = film.first_over(-(-place // BLOCK) * BLOCK)
                leads = tuple(when - each for each in over if each is not None)
                fine = len(leads) == 2 and -0.5 < min(leads) and max(leads) < 5.0
                self._known[name, place] = leads if fine else None
                time.sleep(0.002)  # the drawing comes first


def find_disc(path):
    """(the disc's folder, its playlist when the name tells) from what Kodi says is playing.

    (None, None) for what is no Blu-ray, or not one in a folder of this machine.
    """
    if path.startswith("bluray://"):
        root, _, inside = path[len("bluray://"):].partition("/")
        root = unquote(root).rstrip("/")
        if not root.startswith("/"):  # an image of a disc, or one over the network
            return None, None
        return root, os.path.join(root, inside) if inside.lower().endswith(".mpls") else None
    root, found, inside = path.rpartition("/BDMV/")
    if found and root.startswith("/") and inside.lower() in INDEXES:
        return root, None
    return None, None


def open_streams(root):
    """The names of the disc's streams that this process, hence Kodi, has open."""
    folder, names = os.path.join(root, "BDMV", "STREAM") + "/", set()
    for each in os.listdir("/proc/self/fd"):
        try:
            path = os.readlink("/proc/self/fd/" + each)
        except OSError:
            continue  # closed meanwhile
        if path.startswith(folder):
            names.add(os.path.basename(path).split(".")[0])
    return names


class Disc:
    def __init__(self, root, streams=open_streams, shelf=None):
        """`streams`: which of its streams Kodi has open, None where that cannot be told; `shelf`(): opens the disc's files,
        where they are not in a folder of this machine."""
        self.root = root
        self._open_streams, self._shelf = streams, shelf
        self._playlists = None
        self._last = None
        self._told, self._told_at = None, 0.0
        self._quick = self._slow = 0  # times told in a row one soon after the other, or not
        self._film = False
        threading.Thread(target=self._read, daemon=True).start()  # there may be hundreds

    def _read(self):
        folder, found, sizes = os.path.join(self.root, "BDMV", "PLAYLIST"), [], {}
        try:
            files = self._shelf() if self._shelf else None
            names = files.names("BDMV/PLAYLIST") if files else os.listdir(folder)
        except Exception:  # noqa: BLE001 - not a disc that can be read: none of them is on, then
            return
        for name in sorted(names):
            if name.lower().endswith(".mpls"):
                try:
                    found.append(Playlist("BDMV/PLAYLIST/" + name, files) if files else Playlist(os.path.join(folder, name)))
                except (OSError, ValueError, IndexError, struct.error):
                    pass  # the others may do
        if files:
            # Which streams Kodi has open cannot be told: of those that last as long, the one with the most in it comes first.
            for each in found:
                for name in {name for name, *_ in each.items} - set(sizes):
                    try:
                        sizes[name] = files.size("BDMV/STREAM/" + name + ".m2ts")
                    except OSError:
                        sizes[name] = 0
            found.sort(key=lambda each: -sum(sizes[name] for name in {name for name, *_ in each.items}))
            files.close()
        self._playlists = found

    def in_menu(self, told, at, paused):
        """Whether a menu is there, from the time told, to be called often.

        The time then goes in steps of a second, instead of five a second.
        """
        if paused:
            self._told_at = at
        elif told != self._told:
            if at - self._told_at < QUICK:
                self._quick, self._slow = self._quick + 1, 0
            elif at - self._told_at > SLOW:  # once may be a seek
                self._quick, self._slow = 0, self._slow + 1
            self._told, self._told_at = told, at
            self._film = self._quick > 2 or self._film and self._slow < 2
        return not self._film

    def playing(self, now, seconds):
        """The path of the playlist that is on, None when that cannot be told."""
        if not self._playlists:
            return None
        fitting = [each for each in self._playlists if abs(each.seconds - seconds) < 0.05]
        if not self._open_streams:
            self._last = (fitting or [None])[0]
            return self._last and self._last.path
        names = self._open_streams(self.root)
        fitting = [each for each in fitting if any(name in names for name, *_ in each.items)]
        if self._last not in fitting:
            # Kodi reads some seconds ahead of the picture.
            here = [each for each in fitting if any(
                name in names and since - 15.0 < now < since + last - first + 1.0
                for name, first, last, since in each.items)]
            self._last = (here or fitting or [None])[0]
        return self._last and self._last.path
