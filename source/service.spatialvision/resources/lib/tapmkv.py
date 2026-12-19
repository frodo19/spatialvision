"""The sound of a streamed Matroska film: what comes by is told apart without the file's start."""

from mkvaudio import (
    BLOCK, BLOCKGROUP, CLUSTER, CUES, INFO, SEEKHEAD, SEGMENT, SIMPLEBLOCK, TIMECODE, TRACKS,
    MkvError, MkvFile, _vint,
)
from tapread import NotIt, Reader

PIECE = 1 << 20  # bytes a cluster is looked for in at once
SCALE = 0.001  # seconds a Matroska time counts, in all but the oddest files
ENTERED = {SEGMENT, CLUSTER, BLOCKGROUP}
# The header, a checksum, padding, and what stands beside the blocks in a cluster.
PASSED = {
    0x1A45DFA3, 0xBF, 0xEC, 0xA7, 0xAB, 0x5854, 0x9B, 0xFB, 0xFA, 0xA4, 0x75A1, 0x75A2, 0xAF, 0x8E,
    SEEKHEAD, INFO, TRACKS, CUES, 0x1043A770, 0x1254C367, 0x1941A469,
}


class MkvReader(Reader):
    def __init__(self, ring, sound):
        super().__init__(ring, sound)
        self._time = None  # the cluster's
        self._steps = {}  # track: (time of its last block, packets in it, seconds each)

    def _lose(self, since):
        super()._lose(since)
        self._time = None

    def _go_on(self):
        try:
            while self._element():
                self._simple_blocks()
        except MkvError as err:
            raise NotIt from err
    def _begin(self):
        """Look for a cluster."""
        at = max(self._searched, self._low)
        while at + 32 < self._high:
            data = self._bytes(at, PIECE)
            found = data.find(b"\x1f\x43\xb6\x75")
            while 0 <= found < len(data) - 24:
                length = 9 - data[found + 4].bit_length()  # of its size, as Matroska writes it
                # A cluster begins with its time, at the most a checksum before.
                if length < 9 and data[found + 4 + length] in (0xE7, 0xBF, 0xA7, 0xAB):
                    self._at, self.found = at + found, True
                    return
                found = data.find(b"\x1f\x43\xb6\x75", found + 1)
            at += max(1, len(data) - 24)
        self._searched = at

    def _element(self):
        """Pass one; False when it is not all there yet."""
        head = self._bytes(self._at, 16) if self._at < self._high else b""
        if len(head) < 16:
            return False
        ident, pos = _vint(head, 0, keep_marker=True)
        size, after = _vint(head, pos)
        is_open = size == (1 << (7 * (after - pos))) - 1
        body = self._at + after
        if ident in ENTERED:
            self._at = body
            return True
        if is_open or ident not in PASSED and ident not in (TIMECODE, SIMPLEBLOCK, BLOCK):
            raise NotIt
        if ident == TIMECODE:
            if body + size > self._high:
                return False
            self._time = int.from_bytes(self._bytes(body, size), "big")
        elif ident in (SIMPLEBLOCK, BLOCK) and self._time is not None:
            start = self._bytes(body, 8) if body < self._high else b""
            if len(start) < 8:
                return False
            number, lead = _vint(start, 0)
            if self._sound.wants(number, size):
                if body + size > self._high:
                    return False
                self._block(number, body, self._bytes(body, size)[lead:])
        self._at = body + size
        return True

    def _simple_blocks(self):
        """Pass those in the window: nearly all there is, thousands a second when a film starts."""
        start, data = self._window
        at, end, wants = self._at - start, len(data) - 16, self._sound.wants
        if self._time is None or at < 0:
            return
        while at < end and data[at] == 0xA3:
            first = data[at + 1]
            if first & 0x80:
                size, body = first & 0x7F, at + 2
            elif first & 0x40:
                size, body = (first & 0x3F) << 8 | data[at + 2], at + 3
            elif first & 0x20:
                size, body = (first & 0x1F) << 16 | data[at + 2] << 8 | data[at + 3], at + 4
            elif first & 0x10:
                size, body = int.from_bytes(data[at + 1 : at + 5], "big") & 0xFFFFFFF, at + 5
            else:
                break
            number = data[body] & 0x7F
            if data[body] < 0x81:
                break
            if wants(number, size):
                if body + size > len(data):
                    break
                self._block(number, start + body, data[body + 1 : body + size])
            at = body + size
        self._at = start + at

    def _block(self, number, place, data):
        when = (self._time + int.from_bytes(data[0:2], "big", signed=True)) * SCALE
        if not data[2] & 6:
            self._sound.add(number, place, when, data[3:])
            return
        packets = MkvFile._unlace(data[3:], data[2] >> 1 & 3)
        last, count, each = self._steps.get(number, (when, 1, 0.0))
        if 0 < (when - last) / count < 0.1:
            each = (when - last) / count
        self._steps[number] = when, len(packets), each
        for index, packet in enumerate(packets):
            self._sound.add(number, place + index, when + index * each, packet)
