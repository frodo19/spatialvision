"""Read one audio track out of an MP4 file, with the same calls as a MkvFile.

Its index, the `moov` box, holds for each track the length of every frame (a
"sample"), how many follow one another in each piece of the file (a "chunk"),
and where those pieces are.
"""

import struct

# An MP4's name for a codec -> Matroska's, which the rest of the add-on goes by
CODECS = {
    b"ec-3": "A_EAC3", b"ac-3": "A_AC3", b"mlpa": "A_TRUEHD", b"mp4a": "A_AAC",
    b"dtsc": "A_DTS", b"dtsh": "A_DTS", b"dtsl": "A_DTS", b"dtse": "A_DTS", b"dtsx": "A_DTS",
}
# "mp4a" may also stand for another codec, told by a number in its "esds" box.
ESDS_CODECS = {0xA5: "A_AC3", 0xA6: "A_EAC3", 0xA9: "A_DTS", 0xAA: "A_DTS", 0xAB: "A_DTS"}
FIRST_BOXES = (b"ftyp", b"moov", b"mdat", b"free", b"skip", b"wide")


class Mp4Error(Exception):
    pass


def _boxes(data):
    """The boxes in some bytes, as {name: contents}; of "trak", there may be several."""
    found, pos, end = {}, 0, len(data)
    while pos + 8 <= end:
        size, name = struct.unpack_from(">I4s", data, pos)
        head = 8
        if size == 1 and pos + 16 <= end:
            size, head = struct.unpack_from(">Q", data, pos + 8)[0], 16
        elif size == 0:  # up to the end
            size = end - pos
        if size < head:
            break
        found.setdefault(name, []).append(data[pos + head : pos + size])
        pos += size
    return found


def _inner(data, *names):
    """The contents of a box within boxes, empty when it is not there."""
    for name in names:
        data = _boxes(data).get(name, [b""])[0]
    return data


def _table(data, form, skip=4):
    """The rows of a table, behind its version, its flags and its count."""
    if len(data) < skip + 4:
        return []
    count = struct.unpack_from(">I", data, skip)[0]
    row = struct.Struct(form)
    count = min(count, (len(data) - skip - 4) // row.size)
    return list(row.iter_unpack(data[skip + 4 : skip + 4 + count * row.size]))


class Track:
    def __init__(self, data, movie_scale):
        self.number = 0
        self.codec = self.name = ""
        self.begins = None  # the time of its first picture or sound
        media = _inner(data, b"mdia")
        kind = _inner(media, b"hdlr")[8:12]
        self.audio = kind == b"soun"
        if not self.audio and kind != b"vide":
            return
        header = _inner(data, b"tkhd")
        self.number = struct.unpack_from(">I", header, 20 if header[0] else 12)[0]
        header = _inner(media, b"mdhd")
        self.scale, = struct.unpack_from(">I", header, 20 if header[0] else 12)
        self.delay = self._delay(_inner(data, b"edts", b"elst"), movie_scale)
        tables = _boxes(_inner(media, b"minf", b"stbl"))
        if tables.get(b"stsz", [b""])[0][8:12] not in (b"", b"\0\0\0\0"):
            shown = tables.get(b"ctts", [b""])[0][12:16]  # how much later than it is decoded
            self.begins = self.delay + int.from_bytes(shown, "big", signed=True) / self.scale
        if not self.audio:
            return
        packed, = struct.unpack_from(">H", header, 32 if header[0] else 20)
        self.language = "".join(chr(0x60 + (packed >> shift & 31)) for shift in (10, 5, 0))
        self._tables = tables
        self.codec = self._codec(bytes(self._tables.get(b"stsd", [b""])[0][8:]))

    @staticmethod
    def _codec(entry):
        codec = CODECS.get(entry[4:8], "")
        at = entry.find(b"esds")
        if codec == "A_AAC" and at >= 0:
            pos = at + 8  # past its name, version and flags
            for tag, fixed in ((0x03, 3), (0x04, 0)):
                if entry[pos : pos + 1] != bytes([tag]):
                    return codec
                pos += 1
                while entry[pos] & 0x80:  # its length, on up to four bytes
                    pos += 1
                pos += 1 + fixed
            return ESDS_CODECS.get(entry[pos], codec)
        return codec

    def _delay(self, data, movie_scale):
        """Seconds between the track's own time and the film's."""
        wide = data[:1] == b"\1"
        delay = 0.0
        for length, since, _ in _table(data, ">QqI" if wide else ">IiI"):
            if since >= 0:
                return delay - since / self.scale
            delay += length / movie_scale  # nothing is heard for that long
        return delay

    def samples(self, start):
        """Yield (seconds, offset, size) of each frame, from the one at `start` on."""
        tables = {name: contents[0] for name, contents in self._tables.items()}
        same, count = struct.unpack_from(">II", tables[b"stsz"], 4)
        sizes = None if same else tables[b"stsz"]
        if b"co64" in tables:
            chunks = _table(tables[b"co64"], ">Q")
        else:
            chunks = _table(tables[b"stco"], ">I")
        durations = iter(_table(tables[b"stts"], ">II"))
        runs = _table(tables[b"stsc"], ">III")  # (first chunk, from 1; frames in each; kind)

        sample, tick, left, step = 0, 0, 0, 0
        for number, (first, each, _) in enumerate(runs):
            last = runs[number + 1][0] if number + 1 < len(runs) else len(chunks) + 1
            for chunk in range(first - 1, min(last - 1, len(chunks))):
                offset = chunks[chunk][0]
                for _ in range(min(each, count - sample)):
                    while not left:
                        left, step = next(durations, (count, step))
                    size = same or struct.unpack_from(">I", sizes, 12 + 4 * sample)[0]
                    when = tick / self.scale + self.delay
                    if when + step / self.scale > start:
                        yield when, offset, size
                    offset += size
                    tick += step
                    sample += 1
                    left -= 1


def tracks_of(moov):
    """All of the tracks an index tells of, in Kodi's time: the first of them begins at 0."""
    header = _inner(moov, b"mvhd")
    scale, = struct.unpack_from(">I", header, 20 if header[0] else 12)
    tracks = [Track(data, scale) for data in _boxes(moov).get(b"trak", [])]
    first = min((track.begins for track in tracks if track.begins is not None), default=0.0)
    for track in tracks if first > 0.0 else ():
        if track.audio:
            track.delay -= first
    return tracks


class Mp4File:
    def __init__(self, fileobj):
        moov = self.index(fileobj)
        self.f = fileobj
        if b"mvex" in _boxes(moov):
            raise Mp4Error("an MP4 in fragments is not supported")
        self.tracks = tracks_of(moov)

    @staticmethod
    def index(fileobj):
        """What its "moov" box holds; the film itself is left unread."""
        fileobj.seek(0)
        while True:
            at = fileobj.tell()
            head = fileobj.read(8)
            if len(head) < 8:
                raise Mp4Error("no index in this MP4")
            size, name = struct.unpack(">I4s", head)
            if not at and name not in FIRST_BOXES:
                raise Mp4Error("no MP4 at all")
            if size == 1:
                size = struct.unpack(">Q", fileobj.read(8))[0]
            if name == b"moov":
                return fileobj.read(at + size - fileobj.tell() if size else -1)
            if size < 8:  # it goes on up to the end
                raise Mp4Error("no index in this MP4")
            fileobj.seek(at + size)

    def audio_tracks(self):
        return [track for track in self.tracks if track.audio]

    def packets(self, track, start=0.0):
        """Yield (seconds, frame) for one track, from the frame at `start` on."""
        at = None
        for when, offset, size in track.samples(start):
            if offset != at:
                self.f.seek(offset)
            frame = self.f.read(size)
            if len(frame) < size:
                return
            at = offset + size
            yield when, frame
