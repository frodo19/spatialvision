"""The video that Kodi plays, given to a page of the picture's analysis as it is: the page's browser decodes it and
works everything out from pictures of the film's own size (hevc.py, picture.js).

It is read a second time, beside Kodi: by the web page's process itself for a file of this machine's disks, through
Kodi for one over the network, which only Kodi can read (Door, Through). What comes from the internet has one
reader only: there, the page has the copy of the picture that the box's decoder keeps (capture.py).
"""

import io
import json
import os
import socket
import struct
import threading

import avc
import hevc
import tsvideo
import udf
from bluray import Folder, Playlist
from mkvaudio import MkvFile
from mp4audio import FIRST_BOXES, Mp4File
from online import online

ENDS = (".mkv", ".mp4", ".m4v", ".mov", ".ts", ".m2ts", ".mts")
OVER = ("smb://", "nfs://", "ftp://", "ftps://", "sftp://", "dav://", "davs://")
BASE = 10  # seconds added to the film's times: a browser takes none below 0, and some pictures are decoded that early
FEW, MANY, MOST = 4, 12, 3 << 20  # pictures in the first pieces, in the others, and bytes in one at most
QUICK = 6  # pieces with a few only: the first picture is there sooner
EARLIER = (0.0, 4.0, 12.0)  # seconds before a moment from which a picture that needs no other is looked for
FURTHEST = 1500  # pictures looked at for one that needs no other, or for the headers
BLOCK = 1 << 20  # bytes asked of Kodi at once
MAIN, SECOND, TOLD, BEGUN = range(4)  # what a part of a film is, see Given.parts()
STREAMS = {"hevc": hevc.Stream, "avc": avc.Stream}  # the kinds of video, by the name each has here
KINDS = {"V_MPEGH/ISO/HEVC": "hevc", "V_MPEG4/ISO/AVC": "avc"}  # and by Matroska's
NAMES = {"hevc": ("hevc", "h265", "hvc", "hev", "dvh"), "avc": ("h264", "avc", "dva")}  # and what Kodi's names for them begin with


def given(path):
    """Whether that is a file that can be read a second time. A Blu-ray is filmdisc.py's."""
    return path.lower().endswith(ENDS) and (path.startswith("/") or path.startswith(OVER)) and not online(path)


def kind_of(codec):
    """The name that a video's codec has here, from the one Kodi tells; None for those that are not given whole."""
    return next((kind for kind, names in NAMES.items() if codec.lower().startswith(names)), None)


def place_of(path, kind, open_it, size=0, disc=None):
    """(what a process beside Kodi is told to open what plays (open_told(), tapfilm.Streamed), the Door it goes through, if any),
    None twice where it cannot be had. `kind`: kind_of()'s; `open_it`: how Kodi opens it; `size`: bytes of it that Kodi keeps in
    its memory, if it is streamed; `disc`: the Blu-ray that is, if it is one (filmdisc.DiscFilm)."""
    if not kind or not (disc.playlist if disc else size or given(path)):
        return None, None
    place, door = disc.place if disc else path, None
    if place.startswith("/"):
        where = {"path": place}
    else:
        door = Door(disc.open if disc else open_it)
        where = {"door": door.name}
        if size:  # the film is taken from there, only its start is read again (tapfilm.py)
            where.update(pid=os.getpid(), size=size)
    where["kind"] = kind
    if disc:
        where.update(playlist=disc.playlist, image=disc.image)
    return where, door


class Given:
    """A film as a page is given it, whatever it is read from: that one tells its pictures (_pictures) and begins (_begin)."""

    size, duration = 0, 0.0  # bytes, and seconds, where they are known
    until = 0.0  # seconds: how far what was given of it goes
    looked_at = 61  # pictures that tell how far apart they are, where nothing else does
    paced = True  # whether it is read from where Kodi reads too: not faster than need be

    def _pictures(self, start):
        """(when it is shown, in seconds, its bytes: units that each have their length before them, on `stream.size` bytes) of
        each picture, from the last one before there that needs no other if that can be told, in the order they are decoded.
        None for a time that is not told. (when, None) between two that do not go on from each other: the next one shown has
        to need no other."""
        raise NotImplementedError

    def _begin(self, kind, private=b"", every=0.0):
        """`kind`: "hevc" or "avc"; `private`: what is kept of its headers, an "hvcC" or an "avcC", none where they come with
        the pictures only; `every`: seconds between two pictures, 0 where nothing tells."""
        self.stream = STREAMS[kind](private)
        if self.stream.header is None and not any(self.stream.learn(data) for _, (_, data) in zip(range(FURTHEST), self._pictures(0.0))):
            raise hevc.Unknown("no headers")
        self.scale, self.each = hevc.rate(every or self._apart())

    def _apart(self):
        """Seconds between two pictures, where the file does not tell."""
        first = [each for _, each in zip(range(self.looked_at), self.stream.joined(self._pictures(0.0))) if each[1]]
        times = sorted(when for when, _ in first if when is not None)
        if len(times) < len(first):  # some do not tell theirs: their turns do
            told = [(when, self.stream.turn(data)) for when, data in first if when is not None]
            steps = [self.stream.TURNS * (after[0] - before[0]) / (after[1][0] - before[1][0]) for before, after in zip(told, told[1:])
                     if before[1] and after[1] and not after[1][2] and before[1][0] != after[1][0]]
        else:
            steps = [after - before for before, after in zip(times, times[1:])]
        steps = sorted(step for step in steps if step > 0)
        return steps[len(steps) // 2] if steps else 1001 / 24000

    def _in_turn(self, start):
        """_pictures(), each whole and with its time."""
        step, last, latest = self.each / self.scale, None, 0.0  # the one before, and when the last of all is shown
        for when, data in self.stream.joined(self._pictures(start)):
            if data and when is None:
                own, other = self.stream.turn(data), last and self.stream.turn(last[1])
                if own and other and not own[2]:
                    count = (own[0] - other[0] + own[1] // 2) % own[1] - own[1] // 2
                    when = last[0] + count * step / self.stream.TURNS
                else:
                    when = latest + step
            if data:
                last, latest = (when, data), max(latest, when)
            yield when, data

    def told(self):
        header = self.stream.header
        told = {"codec": self.stream.codec, "base": BASE, "size": (header.wide, header.high), "every": 1000 * self.each / self.scale}
        if self.duration and self.size:  # millions of bits a second, with its sound: nearly all of it is the video
            told["mbit"] = round(self.size * 8e-6 / self.duration, 1)
        return told

    def beginning(self):
        return hevc.beginning(self.stream, self.scale)

    def pieces(self, start):
        """The film in pieces of an MP4, from the last picture before `start` that needs no other."""
        return self._put(*self._begin_at(start))

    def parts(self, start):
        """The same with what Dolby Vision has beside the picture, from the same reading: (MAIN, one of those pieces); (TOLD, the
        instructions of some pictures: [when each is shown, as a browser tells it, how long they are, they]); of the second
        layer, which is a video of its own, (BEGUN, how a browser is asked for it) and (SECOND, a piece of it), its beginning first."""
        self._layers()
        return self._both(*self._begin_at(start))

    def _layers(self):
        """The second layer is wanted too: for what has it in a place of its own."""

    def _begin_at(self, start):
        for earlier in EARLIER:
            pictures = self._from_first(max(0.0, start - earlier))
            first = next(pictures, None)
            if first and (first[0] <= start + 0.02 or start < 1 or earlier == EARLIER[-1]):
                return first, pictures
        raise hevc.Unknown("no picture to begin with")

    def _from_first(self, start):
        """(when, whether it needs no other, its bytes) of each from one that needs no other on."""
        begun, anew, lone = False, True, None  # `lone`: when the one begun with is shown, until the next that needs no other
        for number, (when, data) in enumerate(self._in_turn(start)):
            if data is None:
                anew = True
                continue
            first, left, data = self.stream.picture(data, anew and begun)
            if anew and not first:
                if not begun and number > FURTHEST:
                    return
                continue
            if first:
                begun, anew, lone = True, False, when if anew else None
            elif lone is not None and (when < lone if left is None else left):  # it goes with one before the first
                continue
            if data:
                yield when, first, data

    def _put(self, first, pictures):
        row = _Row(self.stream, self.scale, self.each)
        for picture in _all(first, pictures):
            for piece in row.add(*picture):
                self.until = row.until
                yield piece
        yield from row.rest()

    def _both(self, first, pictures):
        main, side, told = _Row(self.stream, self.scale, self.each), None, []
        for when, alone, data in _all(first, pictures):
            layer, words = getattr(data, "beside", None) or (None, b"")
            if words:
                told.append(struct.pack("<dI", round((BASE + when) * self.scale) / self.scale, len(words)) + words)
            if layer and layer[2]:
                own, left, second = layer
                if own and side is None:  # from here on
                    stream = hevc.Stream()
                    if stream.learn(second):
                        side = _Row(stream, self.scale, self.each)
                        yield BEGUN, json.dumps({"codec": stream.codec, "colours": stream.colours}).encode()
                        yield SECOND, hevc.beginning(stream, self.scale)
                if side and (not left or side.sure):  # those that go with one before the first have nothing to go on from
                    side.sure = side.sure or not own and not left
                    for piece in side.add(when, own, second):
                        yield SECOND, piece
            for piece in main.add(when, alone, data):
                self.until = main.until
                yield TOLD, b"".join(told)
                yield MAIN, piece
                told = []
        yield TOLD, b"".join(told)
        for row, what in ((side, SECOND), (main, MAIN)):
            for piece in row.rest() if row else ():
                yield what, piece


class _Row:
    """The pictures of a video put in pieces of an MP4, as they come."""

    sure = False
    until = 0.0  # seconds: how far they go

    def __init__(self, stream, scale, each):
        self._scale, self._each, self._late = scale, each, stream.header.late * each
        self._number, self._batch, self._size = 0, [], 0
        self._due = self._began = None  # when the next is decoded, and the first of this piece was

    def _piece(self):
        self._number, self.until = self._number + 1, self._due / self._scale - BASE
        piece = hevc.piece(self._number, self._began, self._batch, self._each)
        self._began, self._batch, self._size = self._due, [], 0
        return piece

    def add(self, when, alone, data):
        """The pieces that are whole with that one."""
        each, late = self._each, self._late
        shown = round((BASE + when) * self._scale)
        if self._due is None:
            self._due = self._began = shown - late
        elif alone and not -2 * each <= shown - late - self._due <= 20 * each:  # the times went on otherwise
            if self._batch:
                yield self._piece()
            self._due = self._began = max(self._due, shown - late)
        self._batch.append((shown - self._due, alone, data))
        self._due, self._size = self._due + each, self._size + len(data)
        if len(self._batch) >= (FEW if self._number < QUICK else MANY) or self._size > MOST:
            yield self._piece()

    def rest(self):
        if self._batch:
            yield self._piece()


class Film(Given):
    """One in a file, or on a Blu-ray."""

    def __init__(self, source):
        """`source`: the file, open; or a Disc."""
        self._film = self._track = None
        if isinstance(source, Disc):
            self._take(tsvideo.DiscVideo(source.shelf, source.playlist))
            return
        self.size = source.seek(0, 2)
        source.seek(0)
        head = source.read(8)
        source.seek(0)
        if b"\x47" in (head[:1], head[4:5]):
            self._take(tsvideo.TsVideo(source))
            return
        if head[:4] == b"\x1a\x45\xdf\xa3":
            self._film = MkvFile(source)
            tracks = [track for track in self._film.tracks if track.type == 1]
        elif head[4:] in FIRST_BOXES:
            self._film = Mp4File(source)
            tracks = [track for track in self._film.tracks if track.private]
        else:
            raise hevc.Unknown("not a kind of file that can be read")
        tracks = [track for track in tracks if track.codec in KINDS]
        if not tracks:
            raise hevc.Unknown("no HEVC nor H.264 video in it")
        self._track, self.duration = tracks[0], self._film.duration
        self._begin(KINDS[self._track.codec], self._track.private, self._track.frame_seconds)

    def _take(self, video):
        self._video, self.size, self.duration = video, video.size, video.duration
        self.looked_at = 13  # there may be a million bytes in each
        self._begin(video.kind, every=video.every)

    def _layers(self):
        if self._track is None:
            self._video.both = True

    def _pictures(self, start):
        if self._track is None:
            return self._video.pictures(start)
        if isinstance(self._film, Mp4File):
            return self._film.pictures(self._track, start)
        return self._film.packets(self._track, start)


def _all(first, others):
    if first:
        yield first
        yield from others


class Disc:
    """A Blu-ray's playlist, open."""

    def __init__(self, shelf, name):
        """`shelf`: the disc's files, closed with this; `name`: the playlist's, as "00800"."""
        self.shelf = shelf
        try:
            self.playlist = Playlist("BDMV/PLAYLIST/%s.mpls" % name, shelf)
        except (ValueError, IndexError, struct.error):
            shelf.close()
            raise OSError("a playlist that cannot be read")
        except OSError:
            shelf.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.shelf.close()


# ---- a file that only Kodi can read, read for the web page's process


class Door:
    """In Kodi: answers whoever knows its name with parts of the file `open_it`() opens. For a disc's folder, `open_it`(name)
    opens the file of that name within it."""

    def __init__(self, open_it):
        self._open = open_it
        self.name = "spatialvision-" + os.urandom(12).hex()
        self._socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._socket.bind("\0" + self.name)
        self._socket.listen(4)
        self._inside = set()
        threading.Thread(target=self._wait, name="spatialvision-door", daemon=True).start()

    def _wait(self):
        while True:
            try:
                one, _ = self._socket.accept()
            except OSError:
                return  # closed
            self._inside.add(one)
            threading.Thread(target=self._answer, args=(one,), name="spatialvision-door", daemon=True).start()

    def _answer(self, one):
        try:
            with one, self._wanted(one) as source:
                one.sendall(struct.pack("<Q", source.seek(0, 2)))
                while True:
                    asked = one.recv(12, socket.MSG_WAITALL)
                    if len(asked) < 12:
                        return
                    at, count = struct.unpack("<QI", asked)
                    source.seek(at)
                    data = source.read(min(count, BLOCK))
                    one.sendall(struct.pack("<I", len(data)) + data)
        except Exception:  # noqa: BLE001 - gone, or not to be read: the other side sees it end
            pass
        finally:
            self._inside.discard(one)

    def _wanted(self, one):
        """The file asked for: how long its name is comes first, nothing more for the only one there is."""
        count, = struct.unpack("<H", one.recv(2, socket.MSG_WAITALL))
        return self._open(one.recv(count, socket.MSG_WAITALL).decode()) if count else self._open()

    def close(self):
        for one in [self._socket, *self._inside]:
            try:
                one.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        self._socket.close()


class Through(io.RawIOBase):
    """In the other process: that file."""

    def __init__(self, name, inside=""):
        """`inside`: which file of a disc's folder."""
        self._socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._socket.settimeout(20)
        self._socket.connect("\0" + name)
        inside = inside.encode()
        self._socket.sendall(struct.pack("<H", len(inside)) + inside)
        self._size, self._at = struct.unpack("<Q", self._take(8))[0], 0

    def _take(self, count):
        parts = []
        while count:
            part = self._socket.recv(min(count, 1 << 18))
            if not part:
                raise OSError("Kodi does not read it any more")
            parts.append(part)
            count -= len(part)
        return b"".join(parts)

    def readable(self):
        return True

    def seekable(self):
        return True

    def seek(self, offset, whence=0):
        self._at = max(0, offset + (0, self._at, self._size)[whence])
        return self._at

    def tell(self):
        return self._at

    def readinto(self, buffer):
        if self._at >= self._size:
            return 0
        self._socket.sendall(struct.pack("<QI", self._at, min(len(buffer), BLOCK)))
        data = self._take(struct.unpack("<I", self._take(4))[0])
        buffer[: len(data)] = data
        self._at += len(data)
        return len(data)

    def close(self):
        if not self.closed:
            self._socket.close()
        super().close()


class FarFolder:
    """In the other process: a disc's folder, with the calls of bluray.Folder that a playlist takes."""

    def __init__(self, door):
        self._door = door

    def open(self, name):
        return io.BufferedReader(Through(self._door, name), BLOCK)

    def size(self, name):
        with Through(self._door, name) as file:
            return file.seek(0, 2)

    def close(self):
        pass


def open_told(source):
    """What Kodi told of it, {"path"} or {"door"}: the file, open. With "playlist" too, it is a Blu-ray's folder, or its image
    if "image" says so: a Disc."""
    name = source.get("playlist")
    if name and not source.get("image"):
        return Disc(FarFolder(source["door"]) if "door" in source else Folder(source["path"]), name)
    if "door" in source:
        file = io.BufferedReader(Through(source["door"]), BLOCK)
    else:
        file = open(source["path"], "rb", buffering=1 << 18)
    return Disc(udf.Image(file), name) if name else file
