"""The pictures of a film that Kodi plays, out of the queue where they wait for its decoder.

What Kodi has read of a streamed film it takes apart at once: its pictures wait in its memory, some seconds or minutes of
them, each as it is in the file. So nothing has to be downloaded a second time, nor much of it put aside: whoever wants
them reads them there (tapfilm.py), only ever reading. The queue is a std::list of messages (CDVDMessageQueue), the newest
first, each with a DemuxPacket. One of those is told by its shape; from there two looks through the memory lead to the
list, and its beginning stays where it is until the film is over.
"""

import bisect
import collections
import struct
import threading
import time

LOOK = 0.05  # seconds between two looks at the queue
TRIES, PAUSE = 6, 1.0  # looks for it at most, and seconds between two
AT_ONCE = 60  # packets that are read before the decoder takes them: those next in turn
KEPT = 48 << 20  # bytes of those kept at most
BEHIND = 1.0  # seconds before the film's time from which on they are, at least
STILL = 1.5  # seconds of the film without anything new after which there is no more for now
JOINED = 0.5  # seconds between two that follow one another, at most
LARGEST = 1 << 24  # bytes of one picture
LONGEST = 100000  # messages in the queue
SAMPLES, FEW = 12, 3  # packets looked for in it, so many at once
ODD = 20  # looks in a row that make no sense after which it is no such queue any more
KINDS = 3  # streams tried: the video is nearly always the largest
START = 4096  # bytes of a picture that tell whether it needs no other, nearly always
NO_TIME = -1e12  # Kodi's way to say that there is none is less than that

_KNOWN = {}  # {Kodi's process: what was found last}: another film's queue often is at the same place


class _Shape:
    """How what is wanted lies in the memory of a program of 32 or 64 bits."""

    def __init__(self, wide):
        self.word = struct.Struct("<Q" if wide else "<I")
        self.node = struct.Struct("<QQQ" if wide else "<III")  # next, previous, message; at the list's beginning: how many
        self.message = struct.Struct("<QiIQ" if wide else "<IiI")  # its class, which it is, the packet
        self.held = 16 if wide else 8  # where in it that is
        # Where its bytes are and how many, stream, demuxer, group, (what comes with it, how many), when shown, decoded, how long
        self.packet = struct.Struct("<QiiqiIQiIddd" if wide else "<IiiIqiIIIddd")
        self.mark, self.marked = bytes(6) + b"\xff" * 4, 18  # the same in all of them, and where: demuxers are counted from 1


class _Picture:
    """One that waits, or did."""

    __slots__ = ("when", "turn", "place", "told", "data", "size", "key", "made")

    def __init__(self, when, turn, place, told, data, size):
        self.when, self.turn = when, turn  # seconds: when it is shown, None if that is not told, and when decoded
        self.place, self.told = place, told  # of the packet, and all that it says
        self.data, self.size = data, size
        self.key = None  # whether it needs no other, once known
        self.made = None  # what was made of it, once read


class Queue(threading.Thread):
    """Goes along with the queue while pages take from it, in place of tapfilm.Pictures."""

    def __init__(self, ring, clock, wanted, anchor=None):
        """`ring`: a tap.Ring, for its ways into Kodi's memory; `clock()`: the film's time; `wanted`(): whether to go on;
        `anchor`: what _find() gave, if that is known from before."""
        super().__init__(daemon=True)
        self._ring, self._clock, self._wanted, self.anchor = ring, clock, wanted, anchor
        self._shape = _Shape(ring.wide)
        self.found = None  # whether there is such a queue, None while it is looked for
        self.took = 0.0  # seconds until it was found
        self.news = threading.Condition()
        self.made = None  # what hevc.Stream.picture() makes of one: given once the film's start is known
        self._making = threading.Lock()
        self._all, self._first, self._run = collections.deque(), 0, 0  # those of now, the first one's number, a number for them
        self._read, self._size = 0, 0  # up to which number they were read, and bytes of those kept
        self._places = {}  # {packet's place: number}
        self._added = 0.0  # the film's time when the last one came
        self._class = None  # of the messages that have a packet
        self.pages = 0
        self.sparse = False  # only those that need no other are wanted, of a film in HEVC: the others are not read, and told without a byte

    # ---- where it is
    def _parse(self, raw):
        """(where its bytes are, how many, stream, demuxer, when shown, when decoded), None if that is no packet."""
        if len(raw) < self._shape.packet.size:
            return None
        told = self._shape.packet.unpack(raw)
        data, size, stream = told[:3]
        demuxer, group = told[3:5] if self._ring.wide else told[4:6]
        shown, decoded, length = told[-3:]
        if not (data and 0 < size < LARGEST and 0 <= stream < 1 << 16 and 0 < demuxer < 1 << 31 and group == -1 and 0 <= length < 1e7):
            return None
        if not all(0 <= each < 1e12 or each < NO_TIME for each in (shown, decoded)):
            return None
        return data, size, stream, demuxer, shown, decoded

    def _bytes(self, at, count):
        return self._ring.read(at, count) if at else b""

    def _node(self, at):
        raw = self._bytes(at, self._shape.node.size)
        return self._shape.node.unpack(raw) if len(raw) == self._shape.node.size else None

    def _packet(self, message):
        """(its place, all that it says, the same understood) of the packet in a message; None if it has none."""
        raw = self._bytes(message, self._shape.message.size)
        if len(raw) < self._shape.message.size:
            return None
        kind, *_, place = self._shape.message.unpack(raw)
        if self._class not in (None, kind):
            return None
        raw = self._bytes(place, self._shape.packet.size)
        told = self._parse(raw)
        return told and (place, raw, told)

    def _find(self):
        """What _list_of() gives; None if there is none to be found."""
        likely = sorted(self._ring.places(True) + self._ring.heap())
        for pieces in (likely, self._ring.places(False)):
            streams = collections.defaultdict(dict)
            for _, at, raw in self._ring.hits(pieces, [self._shape.mark], self._shape.marked, self._shape.packet.size):
                told = self._parse(raw)
                if told:
                    streams[told[2:4]][at - self._shape.marked] = told
            if not self._wanted():
                return None
            for packets in sorted(streams.values(), key=lambda each: -sum(told[1] for told in each.values()))[:KINDS]:
                places = sorted(packets)[:: max(1, len(packets) // SAMPLES)]
                places = [place for place in places if self._is_video(*packets[place][:2])]
                # What leads to them lies near them as a rule.
                near = {bisect.bisect_right(pieces, (place, 1 << 62)) - 1 for place in packets} if places else ()
                near = [pieces[number] for number in near]
                for some, where in [(places[:FEW], near)] + [(places[since : since + FEW], pieces) for since in range(0, len(places), FEW)]:
                    anchor = some and self._list_of(where, some)
                    if anchor:
                        return anchor
        return None

    def _is_there(self, at, kind):
        """Whether such a list with pictures begins there."""
        node = self._node(at)
        first = node and node[0] != at and node[2] <= LONGEST and self._node(node[0])
        self._class = kind
        packet = first and first[1] == at and self._packet(first[2])
        self._class = None
        return bool(packet) and self._is_video(*packet[2][:2])

    def _is_video(self, data, size):
        """Whether it begins as pictures do: units with their length before them, or with a mark."""
        start = self._bytes(data, 8)
        if start[:3] == b"\0\0\1" or start[:4] == b"\0\0\0\1":
            return True
        at = 0
        for _ in range(64):  # units
            if at + 4 >= size:
                break
            at += 4 + int.from_bytes(self._bytes(data + at, 4), "big")
        return at == size

    def _list_of(self, pieces, places):
        """Where the list begins that has some of these packets, and what class its messages with packets are of."""
        word, node = self._shape.word, self._shape.node
        messages = {at - self._shape.held for _, at, _ in self._ring.hits(pieces, [word.pack(place) for place in places])}
        messages = [each for each in messages if self._packet(each)]
        if not messages:
            return None
        for _, at, _ in self._ring.hits(pieces, [word.pack(each) for each in messages[:FEW]]):
            since = at - 2 * word.size
            told = self._node(since)
            around = told and (self._node(told[0]), self._node(told[1]))
            if not around or None in around or around[0][1] != since or around[1][0] != since:
                continue
            round_, at = [], since
            while told and len(round_) < LONGEST:
                round_.append((at, told[2]))
                at = told[0]
                if at == since:
                    break
                told = self._node(at)
            if at != since:
                continue
            for at, count in round_:
                # While they were counted some came, some went.
                if abs(count - (len(round_) - 1)) < 64 and not self._packet(count):
                    return at, self._shape.message.unpack(self._bytes(messages[0], self._shape.message.size))[0]
        return None

    # ---- going along with it
    def run(self):
        began = time.monotonic()
        for turn in range(TRIES):
            known = self.anchor or _KNOWN.get(self._ring.pid)
            self.anchor = known if known and self._is_there(*known) else self._find()
            if self.anchor is not None or not self._wanted():
                break
            time.sleep(PAUSE)
        self.took = time.monotonic() - began
        self.found, odd = self.anchor is not None, 0
        if self.found:
            self._beginning, self._class = _KNOWN[self._ring.pid] = self.anchor
        while self.found and self._wanted():
            if self.made:
                odd = 0 if self._look() else odd + 1
                if odd > ODD:
                    self.found = self.anchor = None  # to be looked for anew
                    break
            time.sleep(LOOK)
        with self.news:
            self._run += 1
            self._forget(self._first + len(self._all))
            self.news.notify_all()

    def _look(self):
        """What came, and what is about to go; False if this does not look like that list."""
        beginning = self._node(self._beginning)
        if not beginning or beginning[2] > LONGEST:
            return False
        at, before, new, joined = beginning[0], self._beginning, [], False
        last = self._all[-1] if self._all else None
        while at != self._beginning and len(new) < LONGEST:
            node = self._node(at)
            if not node or node[1] != before:  # it went meanwhile, as all before it did; or another came
                if at == beginning[0]:
                    return False
                break
            packet = self._packet(node[2])
            if packet:
                place, raw, told = packet
                if last and place == last.place and raw == last.told:
                    joined = True
                    break
                new.append(_Picture(told[4] / 1e6 if told[4] > NO_TIME else None, told[5] / 1e6 if told[5] > NO_TIME else None, place, raw, *told[:2]))
            before, at = at, node[0]
        new.reverse()
        oldest = (self._node(self._beginning) or beginning)[1]
        node = self._node(oldest) if oldest != self._beginning else None
        packet = node and self._packet(node[2])
        with self.news:
            if new:
                turn = new[0].turn if new[0].turn is not None else new[0].when
                known = last and (last.turn if last.turn is not None else last.when)
                if not joined and last and (None in (turn, known) or not 0 < turn - known < JOINED):  # sought
                    self._run += 1
                    self._forget(self._first + len(self._all))
                for each in new:
                    self._places[each.place] = self._first + len(self._all)
                    self._all.append(each)
                self._added = self._clock() or 0.0
            number = self._places.get(packet[0]) if packet else None
            if number is not None and self._first <= number < self._first + len(self._all) and self._all[number - self._first].told == packet[1]:
                self._keep(number)
            elif oldest == self._beginning:  # none waits
                self._keep(self._first + len(self._all))
            self._trim()
            self.news.notify_all()
        return True

    def _keep(self, number):
        """Read those next in turn, from the oldest there is, that `number`, on."""
        for each in range(max(self._read, self._first), min(number + AT_ONCE, self._first + len(self._all))):
            one = self._all[each - self._first]
            one.made = self._take(one)
            self._read = each + 1
            if one.made is None:  # it was quicker: those before are of no use without it
                self._forget(each + 1)
            else:
                one.key = one.made[0]
                self._size += len(one.made[2])

    def _take(self, one):
        """What is made of it, read there; None if it is not there any more."""
        if self.sparse and (one.key is False or one.key is None and needs_others(self._ring.read(one.data, min(one.size, START)))):
            return False, None, b""
        data = self._ring.read(one.data, one.size)
        if len(data) < one.size or self._ring.read(one.place, len(one.told)) != one.told:
            return None
        with self._making:
            return self.made(data)

    def _trim(self):
        """Drop what the film is past, from the last one before that needs no other."""
        clock, keep = (self._clock() or 0.0) - BEHIND, self._first
        for number, one in enumerate(self._all, self._first):
            if number >= self._read or one.when is not None and one.when > clock + 2:
                break
            if one.key and one.when is not None and one.when <= clock:
                keep = number
        self._forget(keep)
        if self._size > KEPT:
            size = self._size
            for number, one in enumerate(self._all, self._first):
                if number >= self._read or size <= KEPT:
                    break
                size, keep = size - len(one.made[2]), number + 1
            self._forget(keep)

    def _forget(self, before):
        """All before that number. With the lock."""
        while self._first < before and self._all:
            one = self._all.popleft()
            if one.made:
                self._size -= len(one.made[2])
            if self._places.get(one.place) == self._first:
                del self._places[one.place]
            self._first += 1
        self._read = max(self._read, self._first)

    # ---- for the pages
    def begin(self, start):
        """(number, when) of the one to begin with for that moment: the last before it that needs no other, else the next after
        it. None while there is none."""
        with self.news:
            first, run, some = self._first, self._run, list(self._all)
        if not some or max(one.when or 0.0 for one in some[-8:]) < start + 0.3:
            return None
        best = None
        for number, one in enumerate(some, first):
            if one.when is not None and one.when > start + 0.02 and best:
                break
            if one.key is None:
                made = self._take(one)
                if not made:
                    return None  # sought just now
                one.key = made[0]
            if one.key and one.when is not None:
                best = number, one.when
                if one.when > start + 0.02:
                    break
        return best if run == self._run else None

    def following(self, number):
        """(when, what was made) of each from that one on, up to where one is missing or no more comes."""
        with self.news:
            self.pages += 1
            run = self._run
        try:
            while True:
                with self.news:
                    while run == self._run and number >= self._first + len(self._all):
                        if not self.is_alive() or abs((self._clock() or 0.0) - self._added) > STILL:
                            return
                        self.news.wait(0.5)
                    if run != self._run or number < self._first:
                        return
                    one = self._all[number - self._first]
                    made = one.made
                made = made or self._take(one) or one.made
                if not made:
                    return
                number += 1
                yield one.when, made
        finally:
            with self.news:
                self.pages -= 1

    def speed(self):
        """Bytes a second."""
        with self.news:
            some = [one for one in self._all if one.when is not None]
        length = some[-1].when - some[0].when if some else 0.0
        return sum(one.size for one in some) / length if length > 1 else 0


def needs_others(start):
    """Whether a picture in HEVC that begins with these bytes does; False too if they do not tell."""
    at, marks = 0, start[:3] == b"\0\0\1" or start[:4] == b"\0\0\0\1"
    while True:
        if marks:
            at = start.find(b"\0\0\1", at) + 3
            if at < 3:
                return False
        else:
            at += 4
        if at >= len(start):
            return False
        kind = start[at] >> 1 & 63
        if kind < 32:  # the first part of the picture itself
            return kind < 16
        if not marks:
            at += int.from_bytes(start[at - 4 : at], "big")


def with_lengths(data):
    """A picture whose units begin with a mark, as in a transport stream: with their length before them instead, on 4 bytes."""
    units = [unit.rstrip(b"\0") for unit in data.split(b"\0\0\1")[1:]]
    return b"".join([each for unit in units if len(unit) > 1 for each in (len(unit).to_bytes(4, "big"), unit)])
