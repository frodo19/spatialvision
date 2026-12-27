"""The files within an image of a disc (.iso), read in place: UDF, the file system of Blu-rays, up to 2.60.

A Blu-ray keeps all that tells where its files are together, in a file of its own (the metadata partition), and a second time
in another one, for when the first cannot be read. A file larger than 1 GB is in several stretches.
"""

import bisect
import io
import struct

SECTOR = 2048
PLACES = (256, 512, -257, -1)  # sectors at which the disc begins to tell of itself; from its end below 0
ANCHOR, PARTITION, VOLUME, END, FILES, NAME, ENTRY, MORE, LARGER = 2, 5, 6, 8, 256, 257, 261, 258, 266
FOLDER = 4  # the kind of file that has others
METADATA = b"*UDF Metadata Partition"


class UdfError(OSError):
    pass


def _tag(data):
    """What such a table is, None if it is none."""
    if len(data) < 16 or (sum(data[:4]) + sum(data[5:16])) & 255 != data[4]:
        return None
    return data[0] | data[1] << 8


def _name(data):
    return data[1:].decode("utf-16-be" if data[0] in (16, 255) else "latin-1", "replace") if data else ""


class _Stretches(io.RawIOBase):
    """A file of the image: [(where in the image, bytes)], one after the other; nowhere for what was never written."""

    def __init__(self, source, stretches, size):
        self._source, self._size, self._at = source, size, 0
        self._places, self._starts, at = [], [], 0
        for place, count in stretches:
            if self._places and place is not None and self._places[-1][0] is not None and sum(self._places[-1]) == place:
                self._places[-1] = self._places[-1][0], self._places[-1][1] + count
            else:
                self._starts.append(at)
                self._places.append((place, count))
            at += count

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self._at

    def seek(self, offset, whence=0):
        self._at = max(0, offset + (0, self._at, self._size)[whence])
        return self._at

    def readinto(self, buffer):
        count = min(len(buffer), self._size - self._at)
        number = bisect.bisect_right(self._starts, self._at) - 1
        if count <= 0 or number < 0:
            return 0
        (place, long), within = self._places[number], self._at - self._starts[number]
        count = min(count, long - within)
        if count <= 0:
            return 0
        if place is None:
            data = bytes(count)
        else:
            self._source.seek(place + within)
            data = self._source.read(count)
        buffer[: len(data)] = data
        self._at += len(data)
        return len(data)


class Image:
    """The files by their names, as "BDMV/STREAM/00001.m2ts"; one reader at a time, as they share the image."""

    def __init__(self, source):
        """`source`: the image, open: closed with this."""
        self._source, self._folders = source, {}
        try:
            self._begin()
        except (IndexError, struct.error, OSError) as err:
            source.close()
            raise err if isinstance(err, OSError) else UdfError("the image of the disc is cut short")

    def close(self):
        self._source.close()

    def _read(self, place, count):
        self._source.seek(place)
        return self._source.read(count)

    # ---- how the disc tells of itself
    def _begin(self):
        end = self._source.seek(0, 2) // SECTOR
        volume, partitions = None, {}
        for place in PLACES:
            anchor = self._read((place if place > 0 else end + place) * SECTOR, 512)
            if _tag(anchor) != ANCHOR:
                continue
            for count, since in (struct.unpack_from("<II", anchor, 16), struct.unpack_from("<II", anchor, 24)):  # told twice
                for number in range(min(count // SECTOR, 64)):
                    data = self._read((since + number) * SECTOR, SECTOR)
                    kind = _tag(data)
                    if kind == PARTITION:
                        partitions[struct.unpack_from("<H", data, 22)[0]] = struct.unpack_from("<I", data, 188)[0]
                    elif kind == VOLUME:
                        volume = data
                    elif kind in (END, None):
                        break
                if volume and partitions:
                    break
            if volume and partitions:
                break
        if not volume or not partitions:
            raise UdfError("not the image of a disc in UDF")
        if struct.unpack_from("<I", volume, 212)[0] != SECTOR:
            raise UdfError("a disc with odd sectors")
        self._parts = []  # for each: the sector it begins at, or for the metadata its stretches
        at = 440
        for _ in range(struct.unpack_from("<I", volume, 268)[0]):
            kind, size = volume[at], volume[at + 1]
            number, = struct.unpack_from("<H", volume, at + (4 if kind == 1 else 38))
            if number not in partitions:
                raise UdfError("a part of the disc is not told")
            self._parts.append(partitions[number])
            if kind == 2 and volume[at + 5 : at + 5 + len(METADATA)] == METADATA:
                self._parts[-1] = self._metadata(partitions[number], *struct.unpack_from("<II", volume, at + 40))
            at += size
        count, block, part = self._long(volume, 248)
        files = self._read(self._place(part, block), SECTOR)
        if _tag(files) != FILES:
            raise UdfError("the disc does not tell its files")
        _, block, part = self._long(files, 400)
        self._root = part, block

    def _metadata(self, since, *files):
        """Where that part is, from the file it is in or the other that is the same."""
        self._parts[-1] = since  # its own stretches are of the partition it is in
        for block in files:
            try:
                _, stretches, _ = self._entry(len(self._parts) - 1, block)
                whole = _Stretches(self._source, stretches, sum(count for _, count in stretches))
                if _tag(whole.read(16)):
                    return whole
            except (UdfError, IndexError, struct.error):
                continue
        raise UdfError("where the files are cannot be read")

    @staticmethod
    def _long(data, at):
        """(bytes, block, part) of a place told in full."""
        return struct.unpack_from("<IIH", data, at)

    def _place(self, part, block):
        """Where in the image a block is."""
        if part >= len(self._parts):
            raise UdfError("a part of the disc is not told")
        since = self._parts[part]
        if isinstance(since, int):
            return (since + block) * SECTOR
        number = bisect.bisect_right(since._starts, block * SECTOR) - 1
        place, count = since._places[number]
        within = block * SECTOR - since._starts[number]
        if place is None or within >= count:
            raise UdfError("a place that is not on the disc")
        return place + within

    def _entry(self, part, block):
        """(its kind, its stretches as [(where in the image, bytes)] or the file itself if it is told in there, its size)."""
        data = self._read(self._place(part, block), SECTOR)
        kind = _tag(data)
        if kind not in (ENTRY, LARGER):
            raise UdfError("a file is not told")
        size, how = struct.unpack_from("<Q", data, 56)[0], data[34] & 7
        skipped, count = struct.unpack_from("<II", data, 168 if kind == ENTRY else 208)
        at = (176 if kind == ENTRY else 216) + skipped
        told = data[at : at + count]
        if how == 3:
            return data[27], bytes(told[:size]), size
        if how not in (0, 1):
            raise UdfError("a file told in an odd way")
        row, stretches, at = 16 if how else 8, [], 0
        while at + row <= len(told):
            count, block = struct.unpack_from("<II", told, at)
            own = struct.unpack_from("<H", told, at + 8)[0] if how else part
            state, count = count >> 30, count & 0x3FFFFFFF
            at += row
            if not count:
                break
            if state == 3:  # the others are told there
                more = self._read(self._place(own, block), SECTOR)
                if _tag(more) != MORE:
                    raise UdfError("a file is not told to its end")
                told, at = more[24 : 24 + struct.unpack_from("<I", more, 20)[0]], 0
                continue
            stretches.append((None if state else self._place(own, block), count))
        return data[27], stretches, size

    # ---- the files
    def _file(self, part, block):
        kind, stretches, size = self._entry(part, block)
        if isinstance(stretches, bytes):
            return kind, io.BytesIO(stretches), size
        return kind, _Stretches(self._source, stretches, size), size

    def _folder(self, names):
        """{name in capitals: (name, part, block)} of what is in a folder, told by the names that lead there."""
        if names not in self._folders:
            if names:
                there = self._folder(names[:-1]).get(names[-1])
                if there is None:
                    raise FileNotFoundError("/".join(names))
                part, block = there[1:]
            else:
                part, block = self._root
            kind, source, size = self._file(part, block)
            if kind != FOLDER:
                raise NotADirectoryError("/".join(names))
            data, found, at = source.read(min(size, 1 << 24)), {}, 0
            while at + 38 <= len(data):
                if _tag(data[at : at + 16]) != NAME:
                    break
                about, long = data[at + 18], data[at + 19]
                _, block, own = self._long(data, at + 20)
                begin = at + 38 + struct.unpack_from("<H", data, at + 36)[0]
                name = _name(data[begin : begin + long])
                if not about & 12:  # not one that is gone, nor the folder this one is in
                    found[name.upper()] = name, own, block
                at = (begin + long + 3) & ~3
            self._folders[names] = found
        return self._folders[names]

    def _find(self, name):
        *folder, last = name.strip("/").upper().split("/")
        there = self._folder(tuple(folder)).get(last)
        if there is None:
            raise FileNotFoundError(name)
        return self._file(*there[1:])

    def names(self, folder):
        """What is in a folder."""
        return [name for name, _, _ in self._folder(tuple(folder.strip("/").upper().split("/"))).values()]

    def size(self, name):
        return self._find(name)[2]

    def open(self, name):
        return io.BufferedReader(self._find(name)[1], 1 << 18)
