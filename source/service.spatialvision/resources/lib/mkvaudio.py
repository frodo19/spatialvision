"""Read one audio track out of a Matroska file, skipping the video.

Pure Python, no dependency: Kodi's add-on interpreter has no demuxer. Works on
any seekable binary file object, so the same code reads a local file here and a
Kodi VFS file in the add-on.
"""

SEGMENT = 0x18538067
SEEKHEAD, SEEK, SEEKID, SEEKPOS = 0x114D9B74, 0x4DBB, 0x53AB, 0x53AC
INFO, TIMECODESCALE, DURATION = 0x1549A966, 0x2AD7B1, 0x4489
TRACKS, TRACKENTRY = 0x1654AE6B, 0xAE
CUES, CUEPOINT, CUETIME, CUETRACKPOS, CUECLUSTERPOS = 0x1C53BB6B, 0xBB, 0xB3, 0xB7, 0xF1
CLUSTER, TIMECODE, SIMPLEBLOCK = 0x1F43B675, 0xE7, 0xA3
BLOCKGROUP, BLOCK = 0xA0, 0xA1
ENCODINGS, ENCODING, COMPRESSION = 0x6D80, 0x6240, 0x5034
COMPALGO, COMPSETTINGS = 0x4254, 0x4255

AUDIO_TRACK = 2


class MkvError(Exception):
    pass


def _uint(data):
    return int.from_bytes(data, "big")


def _float(data):
    import struct

    if len(data) == 4:
        return struct.unpack(">f", data)[0]
    if len(data) == 8:
        return struct.unpack(">d", data)[0]
    return 0.0


def _vint(data, pos, keep_marker=False):
    """Decode an EBML variable-length integer; returns (value, new position)."""
    first = data[pos]
    if not first:
        raise MkvError("bad EBML integer")
    length = 9 - first.bit_length()
    raw = int.from_bytes(data[pos : pos + length], "big")
    if not keep_marker:
        raw &= (1 << (7 * length)) - 1
    return raw, pos + length


def _children(data):
    pos, end = 0, len(data)
    while pos < end:
        ident, pos = _vint(data, pos, keep_marker=True)
        size, pos = _vint(data, pos)
        yield ident, data[pos : pos + size]
        pos += size


class Track:
    def __init__(self, data):
        self.number = self.type = 0
        self.codec = self.name = ""
        self.language = "eng"
        self.default = True
        self.prefix = self.private = b""  # bytes the muxer stripped from every frame, and what its codec needs to be told
        self.zlib = False
        self.frame_seconds = 0.0  # one frame's length, when the file says it
        for ident, value in _children(data):
            if ident == 0xD7:
                self.number = _uint(value)
            elif ident == 0x83:
                self.type = _uint(value)
            elif ident == 0x86:
                self.codec = value.rstrip(b"\0").decode("ascii", "replace")
            elif ident == 0x536E:
                self.name = value.rstrip(b"\0").decode("utf-8", "replace")
            elif ident in (0x22B59C, 0x22B59D):
                self.language = value.rstrip(b"\0").decode("ascii", "replace")
            elif ident == 0x63A2:
                self.private = bytes(value)
            elif ident == 0x23E383:
                self.frame_seconds = _uint(value) / 1e9
            elif ident == 0x88:
                self.default = bool(_uint(value))
            elif ident == ENCODINGS:
                self._encodings(value)

    def _encodings(self, data):
        for ident, encoding in _children(data):
            if ident != ENCODING:
                continue
            for ident2, compression in _children(encoding):
                if ident2 != COMPRESSION:
                    continue
                fields = dict(_children(compression))
                algo = _uint(fields.get(COMPALGO, b""))
                if algo == 3:
                    self.prefix = bytes(fields.get(COMPSETTINGS, b""))
                elif algo == 0:
                    self.zlib = True

    def frame(self, data):
        if self.zlib:
            import zlib

            return zlib.decompress(data)
        return self.prefix + data if self.prefix else data


class MkvFile:
    def __init__(self, fileobj):
        self.f = fileobj
        self.scale = 1000000
        self.duration = 0.0
        self.tracks = []
        self.first_cluster = None
        self._cues = None
        self._cues_at = self._tracks_at = None
        ident, size = self._header()
        if ident != 0x1A45DFA3:
            raise MkvError("not a Matroska file")
        self.f.seek(size, 1)
        ident, _ = self._header()
        if ident != SEGMENT:
            raise MkvError("no segment")
        self.base = self.f.tell()
        self._read_head()

    def _header(self):
        """Next element's (id, size); size is None when the muxer left it open."""
        first = self.f.read(1)
        if not first or not first[0]:
            raise EOFError
        length = 9 - first[0].bit_length()
        ident = int.from_bytes(first + self.f.read(length - 1), "big")
        first = self.f.read(1)
        if not first or not first[0]:
            raise EOFError
        length = 9 - first[0].bit_length()
        mask = (1 << (7 * length)) - 1
        size = int.from_bytes(first + self.f.read(length - 1), "big") & mask
        return ident, None if size == mask else size

    def _read_head(self):
        while True:
            at = self.f.tell()
            try:
                ident, size = self._header()
            except EOFError:
                break
            if ident == CLUSTER:
                self.first_cluster = at
                break
            if size is None:
                raise MkvError("open-ended element before the first cluster")
            if ident == SEEKHEAD:
                for kind, entry in _children(self.f.read(size)):
                    if kind != SEEK:  # a checksum, or padding
                        continue
                    fields = dict(_children(entry))
                    at = self.base + _uint(fields.get(SEEKPOS, b""))
                    if _uint(fields.get(SEEKID, b"")) == CUES:
                        self._cues_at = at
                    elif _uint(fields.get(SEEKID, b"")) == TRACKS:
                        self._tracks_at = at
            elif ident == INFO:
                fields = dict(_children(self.f.read(size)))
                self.scale = _uint(fields.get(TIMECODESCALE, b"")) or 1000000
                self.duration = _float(fields.get(DURATION, b"")) * self.scale / 1e9
            elif ident == TRACKS:
                self._read_tracks(size)
            elif ident == CUES:
                self._cues_at = at
                self.f.seek(size, 1)
            else:
                self.f.seek(size, 1)
        if not self.tracks and self._tracks_at:
            # A tool that changed them found no room for them where they were.
            self.f.seek(self._tracks_at)
            ident, size = self._header()
            if ident == TRACKS and size is not None:
                self._read_tracks(size)

    def _read_tracks(self, size):
        self.tracks = [
            Track(entry) for kind, entry in _children(self.f.read(size)) if kind == TRACKENTRY
        ]

    def audio_tracks(self):
        return [t for t in self.tracks if t.type == AUDIO_TRACK]

    def _load_cues(self):
        self._cues = []
        if self._cues_at is None:
            return
        try:
            self.f.seek(self._cues_at)
            ident, size = self._header()
        except EOFError:  # the file's end is not there: it is still being copied, or damaged
            return
        if ident != CUES or size is None:
            return
        # A long film has tens of thousands: only their times are read here.
        data, scale, pos = self.f.read(size), self.scale / 1e9, 0
        while pos < len(data):
            kind, pos = _vint(data, pos, keep_marker=True)
            length, pos = _vint(data, pos)
            if kind == CUEPOINT and data[pos] == CUETIME:
                end = pos + 2 + (data[pos + 1] & 0x7F)  # a time never takes 127 bytes
                self._cues.append(
                    (int.from_bytes(data[pos + 2 : end], "big") * scale, data[end : pos + length])
                )
            pos += length
        self._cues.sort(key=lambda cue: cue[0])

    def cluster_at(self, seconds):
        """File offset of the last indexed cluster starting at or before `seconds`."""
        if self._cues is None:
            self._load_cues()
        if not self._cues and seconds > 0 and self.first_cluster is not None:
            return self._walk_to(seconds)
        for when, rest in reversed(self._cues):
            if when <= seconds:
                for ident, value in _children(rest):
                    fields = dict(_children(value)) if ident == CUETRACKPOS else {}
                    if CUECLUSTERPOS in fields:
                        return self.base + _uint(fields[CUECLUSTERPOS])
        return self.first_cluster

    def _walk_to(self, seconds):
        """The same in a file without an index: from one cluster to the next, their times alone read."""
        f, scale, at, best = self.f, self.scale / 1e9, self.first_cluster, self.first_cluster
        try:
            while True:
                f.seek(at)
                ident, size = self._header()
                if size is None:
                    return best
                end = f.tell() + size
                while ident == CLUSTER and f.tell() < end:
                    kind, length = self._header()
                    if length is None:
                        return best
                    if kind == TIMECODE:
                        if _uint(f.read(length)) * scale > seconds:
                            return best
                        best = at
                        break
                    f.seek(length, 1)
                at = end
        except EOFError:
            return best

    def packets(self, track, start=0.0):
        """Yield (seconds, frame) for one track, from the cluster at `start`.

        A block may hold several frames under one time: each gets its own.
        """
        f, header, scale = self.f, self._header, self.scale / 1e9
        f.seek(self.cluster_at(start))
        cluster_time = 0
        step, last_when, last_count = track.frame_seconds, None, 0
        while True:
            try:
                ident, size = header()
            except EOFError:
                return
            # Entered rather than skipped, which also copes with open sizes.
            if ident in (CLUSTER, BLOCKGROUP):
                continue
            if size is None:
                raise MkvError("open-ended element 0x%X" % ident)
            if ident == TIMECODE:
                cluster_time = _uint(f.read(size))
            elif ident in (SIMPLEBLOCK, BLOCK):
                first = f.read(1)
                if first and first[0] == 0x80 | track.number:
                    data = f.read(size - 1)
                    rel = int.from_bytes(data[0:2], "big", signed=True)
                    when = (cluster_time + rel) * scale
                    frames = self._unlace(data[3:], data[2] >> 1 & 3)
                    if not track.frame_seconds and last_count:
                        # The file does not say: the blocks' spacing tells.
                        spacing = (when - last_when) / last_count
                        step = spacing if 0 < spacing < 0.1 else step
                    last_when, last_count = when, len(frames)
                    for index, frame in enumerate(frames):
                        yield when + index * step, track.frame(frame)
                else:
                    f.seek(size - 1, 1)
            else:
                f.seek(size, 1)

    @staticmethod
    def _unlace(data, lacing):
        if not lacing:
            return [data]
        count, pos, sizes = data[0] + 1, 1, []
        if lacing == 2:  # fixed
            each = (len(data) - 1) // count
            sizes = [each] * count
        elif lacing == 1:  # Xiph
            for _ in range(count - 1):
                size = 0
                while data[pos] == 255:
                    size += 255
                    pos += 1
                sizes.append(size + data[pos])
                pos += 1
            sizes.append(len(data) - pos - sum(sizes))
        else:  # EBML: first size, then signed differences
            size, pos = _vint(data, pos)
            sizes.append(size)
            for _ in range(count - 2):
                before = pos
                diff, pos = _vint(data, pos)
                size += diff - ((1 << (7 * (pos - before) - 1)) - 1)
                sizes.append(size)
            sizes.append(len(data) - pos - sum(sizes))
        frames = []
        for size in sizes:
            frames.append(data[pos : pos + size])
            pos += size
        return frames


def truehd_units(data):
    """Split a frame into TrueHD access units (a muxer may pack several)."""
    pos, end = 0, len(data)
    while pos + 4 <= end:
        size = ((data[pos] & 0x0F) << 8 | data[pos + 1]) * 2
        if size < 4 or pos + size > end:
            break
        yield data[pos : pos + size]
        pos += size
