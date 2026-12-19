"""The equalizer on the TV: a bar for each speaker of the room, one for the bass, and the dB scale.

Its bars have fixed colours, green at the foot, then yellow and red (meter_bar.png): a dark cover comes
down from the top to the level, and a white line holds the loudest of the last second. As the objects
do (overlay.py), each gets its way for a few seconds as Kodi animations, and two sets of them take
turns: a single call, a window property all their animations depend on, swaps them at once.

Kodi takes some 40 µs for each effect of an animation, and what moves in the room needs most of what
it allows. So a way is as few straight pieces as keep it within TOLERANCE of the levels, at the GUI's
frames; it is told for as long as the levels are known; a bar that stays as it is, silent mostly,
gets nothing; and the bars take turns, so that their calls are spread over the frames. When the
frames are full, the ways are told coarser rather than late; when they have room, finer. What it goes
by is learnt as it plays: the GUI's frames (24, 50 or 60 a second), how far the levels are known, and
whether its calls get in.

Its words are font10, which every skin has, zoomed to the size the equalizer has: a skin's fonts do
not grow with it.
"""

import heapq
import time

import xbmcgui

FLOOR_DB = -60.0  # the foot of a bar; its top is 0 dB
SCALE = (0, -10, -20, -30, -40, -50, -60)
HOLD, DROP = 1.0, 15.0  # seconds a peak stays, then dB a second it falls, as on the web page
STEP = 1 / 24.0  # seconds between two looks at the levels at most: a GUI frame, if they come more often
LEVELS = 0.04  # seconds between two changes of the levels: 25 a second
LONGEST = 3.0  # seconds a bar's way is told for at most, when the levels are known that far
SHORTEST = 0.4  # seconds the first way after a start or a seek is told for at least, if known
SPREAD = 0.6  # seconds more for the last bar's: from then on, the bars' ways are due one after another
LEAD = 0.45  # seconds before its time a bar's next way is worked out: its calls may take some frames
LEAD_MOST = 1.0  # up to that when they keep coming too late
OVERLAP = 0.35  # seconds a way still goes on once the next is due: one that is a little late is not seen
AGAIN = 0.25  # seconds after a start, a seek or a pause from which the bars move again: all their calls take frames
PERIOD = 1 / 24.0  # seconds between two GUI frames at first; then as learnt (50 or 60 Hz on other set-ups)
PLAN_SHARE = 0.1  # of a GUI frame the bars' ways are worked out in, at most: the rest in the next frames
AGAIN_SHARE = 0.25  # the same for the first ways after a start, a seek or a pause
LATE = 1.5  # GUI frames after its time from which a way not in place is worked out anew: shown late, it would lag
URGENT = 0.17  # seconds before its time from which a way not yet in place is told coarser
TOLERANCE = 0.03  # of a bar's height that a way may be off at its frames: 5 pixels of a bar 170 high
FEWEST = 1.5  # pixels a way may be off at least, however small the bars
STILL_FRAMES, STILL_PX, STILL_OFF = 3, 0.9, 1.8  # a piece as long as that many GUI frames, moving less than
# that (pixels) in as many, may be off by no more than that (pixels): it would be seen to stand still while
# its sound moves
BUSIEST = 12.0  # pieces a second a cover has at most: a bar busier than the eye can follow is told coarser
MOST = 19  # pieces of a cover or a line in one call at most (an effect more): the panel lets 20 in a frame
COARSER = 2.0  # how much more a way may be off at most when calls do not get in: they have fewer effects
UP, DOWN = 0.25, 0.05  # how much coarser for a way given up, how much finer for one in place in time
FINEST = 0.6  # how much less, when they always get in early: more frames (60 Hz) give more room
CALLS = 3  # with a panel that can not tell what fits, at most in one GUI frame
WORDS = 6  # calls for the scale and the names in one GUI frame at most, when they get in: 3 words
FILLED = 12  # bars that fill the box (7.1.4); fewer make it narrower, more make them narrower
FAR = 0.002  # the least a cover or a hidden line is zoomed to: nothing can grow back from 0
SHOWN = "spatialvision.meters"
HOME = 10000

EMPTY = (42, 46, 55)  # a bar where it is not lit
DIM = (150, 158, 172)  # the words and marks
RIGHT, CENTER_X, CENTER_Y = 1, 2, 4  # Kodi's alignments
FONT = "font10"  # the smallest that skins have in common, Kodi's default skin included
FONT_PX = 22.0  # how tall its letters are in 1080p pixels, about, whatever the skin
NAME_PX, TICK_PX = 11.0, 10.0  # those of the names and of the dB numbers, in units, as on the web page
NEVER = float("-inf")


def _hex(rgb, alpha=1.0):
    return "0x%02X%02X%02X%02X" % (int(round(255 * alpha)), *rgb)


def _ms(seconds):
    return int(round(1000 * seconds))


def _pieces(values, tolerance, still=None, most=None):
    """The steps to keep of a way, so that a straight line between two of them is never further off.

    The worst piece is cut first, where it is furthest off. A piece that hardly moves for still[2] steps
    or more, less than still[0] a step, is off by no more than still[1]: else it would look stuck."""
    last = len(values) - 1
    keep = [0, last] if last > 0 else [0]
    waiting = []

    def look(first, end):
        start, slope = values[first], (values[end] - values[first]) / (end - first)
        worst, at = tolerance, None
        if still and end - first >= still[2] and abs(slope) < still[0]:
            worst = min(tolerance, still[1])
        for k in range(first + 1, end):
            off = abs(values[k] - start - slope * (k - first))
            if off > worst:
                worst, at = off, k
        if at is not None:
            heapq.heappush(waiting, (-worst, first, end, at))

    if last > 1:
        look(0, last)
    while waiting and (most is None or len(keep) <= most):
        _, first, end, at = heapq.heappop(waiting)
        keep.append(at)
        look(first, at)
        look(at, end)
    return sorted(keep)


def _falls(covers, width):
    """Where a bar comes down (its cover grows), the levels' steps as a slope: when Kodi draws several
    frames between two changes of the levels, that is what the eye follows. Its rises stay sharp."""
    if width < 2:
        return covers
    smooth, last = list(covers), len(covers) - 1
    for k in range(last + 1):
        window = covers[max(0, k - (width - 1) // 2):min(last, k + width // 2) + 1]
        if all(a <= b for a, b in zip(window, window[1:])):
            smooth[k] = sum(window) / len(window)
    return smooth


def box(file, x, y, wide, high, radius, rgb, alpha):
    """A box of that colour, its corners rounded if `radius`: pictures that never overlap, of any size.

    Rounded, it is seven: the top, middle and bottom bands, then the corners top left, top right,
    bottom left, bottom right."""
    tint = _hex(rgb, alpha)
    radius = int(round(min(radius, wide / 2, high / 2)))
    if radius < 1:
        return [xbmcgui.ControlImage(x, y, wide, high, file("white.png"), colorDiffuse=tint)]
    pieces = [
        xbmcgui.ControlImage(x + radius, y, wide - 2 * radius, radius, file("white.png"), colorDiffuse=tint),
        xbmcgui.ControlImage(x, y + radius, wide, high - 2 * radius, file("white.png"), colorDiffuse=tint),
        xbmcgui.ControlImage(x + radius, y + high - radius, wide - 2 * radius, radius, file("white.png"),
                             colorDiffuse=tint),
    ]
    # Each corner's quarter disc has its centre toward the inside of the box.
    for left, top, which in ((x, y, "tl"), (x + wide - radius, y, "tr"), (x, y + high - radius, "bl"),
                             (x + wide - radius, y + high - radius, "br")):
        pieces.append(xbmcgui.ControlImage(left, top, radius, radius, file("corner_%s.png" % which),
                                           colorDiffuse=tint))
    return pieces


def _still_zoom(zoom, x, y):
    """A zoom that never ends, about that point."""
    return [("conditional", "condition=true effect=zoom start=%.1f,%.1f end=%.1f,%.1f center=%d,%d time=0" % (
        zoom, zoom, zoom, zoom, x, y))]


class _Set:
    """What moves in one bar: its cover and its line, shown while the property has its token.

    The cover is created seen, over the whole bar: as long as neither set of its bar is shown (at the
    start, after a seek, a pause or a hide), the bar is empty, never full. It steps aside only while
    the other set is shown. The line is created unseen, its colour wholly transparent, which takes no
    call: it is given its colour once it has its first way (ready)."""

    def __init__(self, token, other, cover, line, colours):
        self.token, self.cover, self.line = token, cover, line
        self.colours = colours  # of the cover and of the line, once seen
        self.ready = False
        shown = "String.Contains(Window(Home).Property(%s),%s)" % (SHOWN, token)
        self._while = "condition=%s reversible=false " % shown
        self._hide = ("conditional", "condition=!%s reversible=false effect=fade start=0 end=0 time=0" % shown)
        self._aside = ("conditional", "condition=String.Contains(Window(Home).Property(%s),%s) reversible=false "
                       "effect=fade start=0 end=0 time=0" % (SHOWN, other))

    def animations(self, effects, cover=False):
        return [("conditional", self._while + effect) for effect in effects] + [self._aside if cover else self._hide]


class _Bar:
    """One bar: its two sets, the one shown and what it stays at, and the next way being given."""

    def __init__(self, number, sets):
        self.number = number  # in the order of the meters
        self.sets = sets
        self.front = None  # 0 or 1: the set shown
        self.until = NEVER  # film time up to which its way was told: from then on it stays as it is
        self.end = None  # (cover, line's offset, line seen) it stays at then
        self.due = NEVER  # film time from which on the next way is wanted; NEVER: at once, after a seek
        self.pending = None  # the next way, its calls being made
        self.peaks = []  # as last worked out: (film time, peak, since)
        self.first = True  # its first way since a start or a seek: they are cut so that the bars take turns


class Meters:
    """The box, its bars and words. `frame` is the box and `grid` (left, top of the bars, width, bars'
    height), both in screen pixels; `unit` is one pixel of the web page's meters there, `skin` the
    screen's pixels for one of 1080p. `meters` as Layout.meters() gives them; `bass` the number of
    the speaker whose level the bass meter shows."""

    def __init__(self, file, meters, frame, grid, unit, names=True, notches=True, peaks=True,
                 back=(17, 19, 22), opacity=0.9, radius=0, empty=EMPTY, bass=None, skin=1.0, anchor="left"):
        self._home = None  # Kodi's home window, got once the controls are there: no call before
        self.meters = list(meters)
        self._bass = bass
        left, top, width, tall = grid
        # The marks, the notches and the peak line: an even number of whole pixels, so that each is centred
        # on a whole pixel. And as many whole pixels between two notches, 10 dB, all the way: the bars
        # are a little shorter if need be.
        thick = max(2, 2 * int(round(unit)))
        self._thick = thick
        self._step = step = max(thick + 2, int(tall // 6))
        self.top, self.tall = int(round(top)), 6 * step
        # How far off a way may be, in pixels, and when it hardly moves.
        self._off = max(FEWEST, TOLERANCE * self.tall)
        self._dt = STEP  # seconds between two looks at the levels: a GUI frame, as learnt
        self._still = (STILL_PX / STILL_FRAMES, STILL_OFF, STILL_FRAMES)
        column, gap = 26 * unit, 4 * unit
        count = max(1, len(self.meters))
        # The bars are never wider than when FILLED fill the box: with fewer, the box is narrower, on the
        # side of its `anchor` (that of the screen's edge, or of the room beside it), so nothing is empty.
        wide = min((width - column - gap * count) / count, (width - column - gap * FILLED) / float(FILLED))
        x, y, w, h = frame
        cut = int(max(0.0, width - column - count * (wide + gap)))
        w -= cut
        if anchor == "right":
            x, left = x + cut, left + cut
        self._zoomed = []  # (label, its zoom, about where, its words): they are written once zoomed
        tick_zoom = 100.0 * TICK_PX * unit / (FONT_PX * skin)
        # The names as big as on the web page, or less when the bars are narrow: never on one another.
        name_zoom = min(100.0 * NAME_PX * unit / (FONT_PX * skin), 100.0 * 0.95 * (wide + gap) / (40.0 * skin))
        tall_label, wide_label = int(round(36 * skin)), int(round(120 * skin))
        under = box(file, x, y, w, h, radius, back, opacity)
        marks, words = [], []
        bottom = self.top + self.tall
        middles = [bottom - n * step for n in range(7)]  # -60 dB at the foot, then every 10 dB up to 0
        self._notch_rows = middles[1:6]
        right = int(round(left + column - 6 * unit))
        for db, middle in zip(SCALE[::-1], middles):
            label = xbmcgui.ControlLabel(right - wide_label, middle - tall_label // 2, wide_label,
                                         tall_label, "", FONT, _hex(DIM), alignment=RIGHT | CENTER_Y)
            words.append(label)
            self._zoomed.append((label, tick_zoom, right, middle, ("%d" % db).replace("-", "−")))
            marks.append(xbmcgui.ControlImage(right + int(round(2 * unit)), middle - thick // 2,
                                              max(1, int(round(3 * unit))), thick, file("white.png"),
                                              colorDiffuse=_hex(DIM)))
        name_y = int(round(bottom + 6 * unit))
        if names:
            label = xbmcgui.ControlLabel(right - wide_label, name_y, wide_label, tall_label, "", FONT, _hex(DIM),
                                         alignment=RIGHT)
            words.append(label)
            self._zoomed.append((label, name_zoom, right, name_y, "dB"))
        self._places, self.sets, bars, notched = [], [], [], []
        colours = (_hex(empty), _hex((255, 255, 255)))
        unseen = _hex((255, 255, 255), 0.0)  # never 0 itself: Kodi would take it for none
        for k, (name, _) in enumerate(self.meters):
            x0 = int(round(left + column + gap + k * (wide + gap)))
            bar_w = max(1, int(round(left + column + gap + k * (wide + gap) + wide)) - x0)
            self._places.append((x0, bar_w))
            bars.append(xbmcgui.ControlImage(x0, self.top, bar_w, self.tall, file("meter_bar.png")))
            pair = []
            for side, other in ("ab", "ba"):
                cover = xbmcgui.ControlImage(x0, self.top, bar_w, self.tall, file("white.png"), colorDiffuse=colours[0])
                line = xbmcgui.ControlImage(x0, self.top, bar_w, thick, file("white.png"),
                                            colorDiffuse=unseen) if peaks else None
                pair.append(_Set("_m%d%s_" % (k, side), "_m%d%s_" % (k, other), cover, line, colours))
            self.sets.append(pair)
            if notches:  # thin gaps of the box's own colour, over the covers, right where the marks are
                for middle in self._notch_rows:
                    notched.append(xbmcgui.ControlImage(x0, middle - thick // 2, bar_w, thick, file("white.png"),
                                                        colorDiffuse=_hex(back, max(opacity, 0.9))))
            if names:
                centre = x0 + bar_w // 2
                label = xbmcgui.ControlLabel(centre - wide_label // 2, name_y, wide_label, tall_label, "", FONT,
                                             _hex(DIM), alignment=CENTER_X)
                words.append(label)
                self._zoomed.append((label, name_zoom, centre, name_y, name))
        moving = [each for pair in self.sets for each in pair]
        self.controls = (under + marks + bars + [each.cover for each in moving] + notched
                         + [each.line for each in moving if each.line] + words)
        self._bars = [_Bar(k, pair) for k, pair in enumerate(self.sets)]
        self._held, self._still_at, self._done_held, self._again = False, 0.0, False, None
        self._period, self._gaps, self._last = PERIOD, [], 0.0  # the GUI's frames, as learnt
        self._shown = None  # the property as last set
        self._coarse = 1.0  # how much coarser than TOLERANCE ways are told now: more when calls do not get in
        self._fits = None  # whether the panel's may() is told the effects of a call (None: not known yet)
        self._lead = LEAD  # seconds before its time a bar's next way is worked out, as learnt
        self._sent = {}  # what each moving control was last given: the same again is no call
        self._chores = self._words()
        self.swapped = self.dropped = self.spared = self.effects = 0

    def _words(self):
        """The words at their size, then written: one call at a time, when it gets in, the scale first."""
        return [chore for label, zoom, x, y, text in self._zoomed
                for chore in ((label.setAnimations, _still_zoom(zoom, x, y), 1), (label.setLabel, text, 0))]

    def first_calls(self):
        """Once the controls are on the screen: only the property cleared, which needs no turn. The bars
        are empty so far; all else comes with the ticks, a call at a time."""
        self._home = xbmcgui.Window(HOME)
        return [(self._home.clearProperty, SHOWN)]

    def restart(self, sought=True):
        """What was worked out holds no more: the film was sought, paused or went on. The peaks are
        kept when it was only paused or went on."""
        self._done_held = False
        self._again = None  # film time from which the first ways go: all bars move again together
        self._shown = None  # the property is set again at the next swap: it may have been cleared meanwhile
        for bar in self._bars:
            bar.pending, bar.due, bar.until, bar.first = None, NEVER, NEVER, True
            if sought:
                bar.peaks = []

    def hide(self, forget=False):
        """Hidden, the controls kept for a later show: what moves fades with the property, which needs no
        turn, and the next ticks start anew as after a seek. `forget` when the controls were put on the
        screen again since, so lost what they were given: it is all given again, a call at a time."""
        if self._home is not None:
            self._home.clearProperty(SHOWN)
        self.restart(True)
        self._held, self._still_at, self._last = False, 0.0, 0.0
        if forget:
            self._sent = {}
            self._chores = self._words()
            for bar in self._bars:
                bar.front = bar.end = None
                for each in bar.sets:
                    each.ready = False

    def tick(self, scene, seen, held, make, may=lambda effects=1: True):
        """Make the calls that are due; `seen` is the film time that shows next, `make(call, argument)`
        makes one, True when it had to wait for a later frame; `may(effects)` tells whether a call with
        that many animation effects still gets in with this frame without making what moves late: that
        comes first, a bar's way is told coarser rather than take its turn."""
        if held != self._held or held and abs(seen - self._still_at) > 0.05:
            sought = held == self._held  # moved while it stays paused; else paused, or going on
            self._held, self._still_at = held, seen
            self.restart(sought)
        if held and self._done_held and not self._chores:
            return
        gap, self._last = seen - self._last, seen
        if not held and 0.012 < gap < 0.07:  # the GUI's frames, as they come: 24, 50 or 60 a second
            self._gaps = self._gaps[-30:] + [gap]
            self._period = sorted(self._gaps)[len(self._gaps) // 2]
            self._dt = max(STEP / 4, min(STEP, self._period))
            frames = self._period / self._dt  # steps a GUI frame lasts: 1, or more at 50 or 60 Hz
            self._still = (STILL_PX / (STILL_FRAMES * frames), STILL_OFF, max(2, int(STILL_FRAMES * frames + 0.99)))
        period = self._period
        bars = self._bars
        for bar in bars:
            pending = bar.pending
            if pending and not held and seen > pending["start"] + LATE * period:
                bar.pending = None  # too late for it: worked out anew, from a little later on
                self.dropped += 1
                self._coarse = min(COARSER, self._coarse + UP)
                self._lead = min(LEAD_MOST, self._lead + 0.1)  # and the next ones a little sooner
                bar.due = seen + self._lead  # time enough for its calls: a way in a hurry would be late again
        # First the calls of the ways worked out before: they get in with this frame's opening, or wait.
        self._call(bars, seen, held, make, may)
        self._swap(bars, seen, held, make)
        # Then the next ways, the soonest first, for some of a frame's time: their calls go from the next frame on.
        wanted = [bar for bar in bars if bar.pending is None and (held or seen >= bar.due - self._lead)]
        began, spend = time.monotonic(), period * (AGAIN_SHARE if self._again or held else PLAN_SHARE)
        for bar in sorted(wanted, key=lambda bar: bar.due):
            if bar.due == NEVER:  # just after a start or a seek: as soon as all bars' calls may be made
                self._again = self._again or seen + AGAIN
            start = max(self._again if bar.due == NEVER else bar.due, seen + 2 * period)
            self._plan(scene, bar, seen if held else seen + round((start - seen) / period) * period)  # at a frame
            if time.monotonic() - began > spend:
                break  # the rest in the next frames
        if self._again and not any(bar.due == NEVER and bar.pending is None for bar in bars):
            self._again = None  # all have their first way
        scene.weigh(seen)  # for the next ways, now that there is no hurry: with a heat map, nobody else does it

    def _swap(self, bars, seen, held, make):
        """The ways in place whose time has come are shown, all with one call: it needs no turn of its own.
        A still picture is shown all at once."""
        if held:
            if any(bar.pending is None or bar.pending["calls"] for bar in bars):
                return
            due = bars
        else:
            due = [bar for bar in bars if bar.pending and not bar.pending["calls"]
                   and seen >= bar.pending["start"] - self._period / 2]
            if not due:
                return
        for bar in due:
            pending, bar.pending = bar.pending, None
            bar.front, bar.until, bar.end = pending["spare"], pending["end"], pending["last"]
            bar.due = max(pending["start"] + STEP, pending["end"] - OVERLAP)
            self._lead = max(LEAD, self._lead - 0.01)
        tokens = "".join(bar.sets[bar.front].token for bar in bars if bar.front is not None)
        if tokens != self._shown:
            self._shown = tokens
            if self._home is None:  # a panel that did not ask for the first calls
                self._home = xbmcgui.Window(HOME)
            make(lambda value: self._home.setProperty(SHOWN, value), tokens)
            self.swapped += 1
        self._done_held = held

    def _call(self, bars, seen, held, make, may):
        """Make the calls of the ways being given, the soonest first, as long as they get in."""
        if self._fits is None:
            try:
                may(1)
                self._fits = True
            except TypeError:  # a panel of before: it tells only whether one more call gets in at once
                self._fits = False
        made = 0
        while self._chores and made < WORDS:  # the words before the bars' ways, a few a frame
            call, argument, effects = self._chores[0]
            if not (may(max(1, effects)) if self._fits else may()):
                return
            del self._chores[0]
            made += 1
            if make(call, argument):
                return
        for bar in sorted((bar for bar in bars if bar.pending), key=lambda bar: bar.pending["start"]):
            pending = bar.pending
            urgent = held or seen >= pending["start"] - URGENT
            if urgent and pending["calls"] and not pending["coarse"] and not held:
                self._coarser(bar)
            if not pending["calls"]:
                continue
            for each in list(pending["calls"]):
                call, argument, effects = each
                if call == self._show and pending["calls"][0] is not each:
                    break  # once it has all its way
                if self._fits:
                    if not may(effects):
                        continue  # a smaller one may still get in
                elif made >= CALLS or not may():
                    return  # never in the place of what moves in the room: told coarser, or anew
                pending["calls"] = [other for other in pending["calls"] if other is not each]
                made += 1
                self.effects += effects
                if make(call, argument):
                    return  # it had to wait for another frame: enough for this one
            if not pending["calls"] and not urgent:  # all in place in time: the frames have room again
                self._coarse = max(FINEST, self._coarse - DOWN)

    def _levels(self, scene, bar, whens):
        _, number = self.meters[bar.number]
        number = self._bass if number is None else number
        try:
            return scene.volumes(number, whens) if number is not None else [-100.0] * len(whens)
        except IndexError:  # the room was changed under it: it is about to start again
            return [-100.0] * len(whens)

    def _plan(self, scene, bar, start):
        """Work out a bar's next way from `start` on, as far as the levels are known, and the calls that
        give it to its spare set; nothing when it stays as it is."""
        dt = self._dt
        if self._held:
            count = 1
        else:
            count = min(int(LONGEST / dt + 0.5), int((scene.weighed - start) / dt + 1e-6)) + 1
            if bar.first:  # short, the calls of all bars are to be made at once; then due one after another
                share = (bar.number + 1.0) / len(self._bars)
                count = min(count, int((SHORTEST + SPREAD * share) / dt) + 1)
            if count < 3:
                return  # too little is known yet
        whens = [start + dt * k for k in range(count)]
        levels = self._levels(scene, bar, whens)
        tall = float(self.tall)
        covers = _falls([tall if level <= FLOOR_DB else tall * max(FAR, min(1.0, level / FLOOR_DB))
                         for level in levels], int(LEVELS / dt + 0.5))
        off = self._off * self._coarse
        keep = _pieces(covers, off, self._still, max(3, int(BUSIEST / self._coarse * dt * count + 0.5)))
        most = int(MOST / max(1.0, self._coarse))  # smaller calls too when frames are full
        if len(keep) > most + 1:  # the rest in the next way
            count = keep[most] + 1
            whens, levels, covers, keep = whens[:count], levels[:count], covers[:count], keep[:most + 1]
        bar.first = False
        offsets, seens = [0.0] * count, [1.0] * count
        if bar.sets[0].line:
            room = self.tall - self._thick
            peaks = self._peak(bar, whens, levels)
            # Its top at the level, as on the web page.
            offsets = [min(room, tall * (1.0 - min(1.0, (peak - FLOOR_DB) / -FLOOR_DB))) if peak > FLOOR_DB
                       else room for peak in peaks]
            seens = [1.0 if peak > FLOOR_DB else FAR for peak in peaks]
            # The line's call no bigger than the cover's: else the way is cut where it still fits.
            changes = sum(seens[k] != seens[k - 1] for k in range(1, count))
            knots = _pieces(offsets, off, self._still)
            size = len(knots) + (changes + 1 if seens.count(1.0) < count else 0)
            if count > 3 and size > most + 1:
                count = knots[max(2, most + len(knots) - size)] + 1
                whens, levels, covers, offsets, seens = (each[:count] for each in (whens, levels, covers, offsets, seens))
                keep = _pieces(covers, off, self._still, most)
        last = (covers[-1], offsets[-1], seens[-1])
        if not self._held and bar.end and bar.front is not None and bar.until != NEVER:
            was_cover, was_offset, was_seen = bar.end
            if (all(abs(cover - was_cover) <= off for cover in covers) and seens.count(was_seen) == count
                    and all(abs(offset - was_offset) <= off for offset in offsets)):
                # It stays as it is, a silent speaker's bar mostly: the way shown holds it.
                bar.until, bar.due = whens[-1], max(start + dt, whens[-1] - OVERLAP)
                self.spared += 1
                return
        bar.pending = {"start": start, "end": whens[-1], "spare": 0 if bar.front is None else 1 - bar.front,
                       "last": last, "coarse": False, "covers": covers, "offsets": offsets, "seens": seens,
                       "calls": [], "dt": dt}
        self._calls(bar, keep, off, True)

    def _calls(self, bar, keep, off, cover=True, line=True):
        """Put the calls that give the spare set its way in front of those of the pending way: of its
        cover (its steps to keep known) and of its line; none for what has that way already."""
        pending = bar.pending
        each = bar.sets[pending["spare"]]
        x0, bar_w = self._places[bar.number]
        middle = x0 + bar_w // 2
        calls = []
        if cover:
            calls += self._animate(each.cover, each.animations(
                self._zooms(pending["covers"], keep, (middle, self.top), pending["dt"]), cover=True))
        if each.line and line:
            effects = self._slides(pending["offsets"], off, self._still, pending["dt"])
            calls += self._animate(each.line, each.animations(
                effects + self._seen(pending["seens"], (middle, self.top + self._thick // 2), pending["dt"])))
        if each.line and not each.ready and not pending["calls"]:  # seen once it has a way: one given up before stays unseen
            calls += [(self._show, each, 1)]
        other = bar.sets[1 - pending["spare"]]
        if cover and id(other.cover) not in self._sent:  # never given anything: it would keep the bar empty
            calls += self._animate(other.cover, other.animations([], cover=True))
        pending["calls"][:0] = calls

    def _coarser(self, bar):
        """Its calls have not got in so far: those left are told coarser, with fewer effects."""
        pending = bar.pending
        pending["coarse"] = True
        self._coarse = min(COARSER, self._coarse + 0.25)
        each = bar.sets[pending["spare"]]
        left = {id(argument[0]) for call, argument, _ in pending["calls"] if call == self._give}
        cover, line = id(each.cover) in left, each.line is not None and id(each.line) in left
        if not (cover or line):
            return
        pending["calls"] = [call for call in pending["calls"] if call[0] != self._give]
        off = self._off * COARSER
        self._calls(bar, _pieces(pending["covers"], off, self._still, MOST), off, cover, line)

    def _animate(self, control, animations):
        """The call that gives a control its way, none when it has it already: it is kept as given once
        the call is made, not before, as a way may be given up."""
        if self._sent.get(id(control)) == animations:
            return []
        return [(self._give, (control, animations), len(animations))]

    def _give(self, what):
        control, animations = what
        control.setAnimations(animations)
        self._sent[id(control)] = animations

    @staticmethod
    def _show(each):
        each.line.setColorDiffuse(each.colours[1])  # the cover is seen from the start
        each.ready = True

    def _peak(self, bar, whens, levels):
        """The loudest of late at those film times, as the web page holds it: it stays a second, then
        falls, never below the level."""
        db, since, last = -100.0, whens[0], whens[0]
        kept = [each for each in bar.peaks if whens[0] - 2 * HOLD < each[0] < whens[0] - 1e-6]
        if kept:
            last, db, since = kept[-1]
        found = []
        for when, level in zip(whens, levels):
            if level >= db:
                db, since = level, when
            elif when - since > HOLD:
                db = max(level, db - DROP * (when - last))
            last = when
            found.append(db)
            kept.append((when, db, since))
        bar.peaks = kept
        return found

    def _zooms(self, covers, keep, centre, dt):
        """How far down the cover comes, in pixels, step by step: a zoom for each piece. The first starts
        from where it is at first; those after multiply it."""
        tall = float(self.tall)
        then = keep[1] if len(keep) > 1 else 0
        effects = ["effect=zoom start=100,%.2f end=100,%.2f center=%d,%d time=%d" % (
            100 * covers[0] / tall, 100 * covers[then] / tall, centre[0], centre[1], _ms(dt * then))]
        for first, last in zip(keep[1:], keep[2:]):
            change = 100.0 * covers[last] / covers[first]
            if abs(change - 100.0) > 0.05:
                effects.append("effect=zoom start=100,100 end=100,%.2f center=%d,%d time=%d delay=%d" % (
                    change, centre[0], centre[1], max(1, _ms(dt * (last - first))), _ms(dt * first)))
        return effects

    @staticmethod
    def _seen(seens, centre, dt):
        """Whether the line is seen, step by step: nothing when it always is."""
        if seens.count(1.0) == len(seens):
            return []
        effects = ["effect=zoom start=100,%.2f end=100,%.2f center=%d,%d time=0" % (
            100 * seens[0], 100 * seens[0], centre[0], centre[1])]
        for k in range(1, len(seens)):
            if seens[k] != seens[k - 1]:
                effects.append("effect=zoom start=100,100 end=100,%.2f center=%d,%d time=%d delay=%d" % (
                    100.0 * seens[k] / seens[k - 1], centre[0], centre[1], _ms(dt), _ms(dt * (k - 1))))
        return effects

    @staticmethod
    def _slides(offsets, off, still, dt):
        """How far down the line is, step by step: slides add up. A fall is a single one."""
        keep = _pieces(offsets, off, still)
        then = keep[1] if len(keep) > 1 else 0
        effects = ["effect=slide start=0,%.2f end=0,%.2f time=%d" % (offsets[0], offsets[then], _ms(dt * then))]
        for first, last in zip(keep[1:], keep[2:]):
            if abs(offsets[last] - offsets[first]) > 0.05:
                effects.append("effect=slide start=0,0 end=0,%.2f time=%d delay=%d" % (
                    offsets[last] - offsets[first], max(1, _ms(dt * (last - first))), _ms(dt * first)))
        return effects

    def report(self):
        """One line for the log, once per show: what the equalizer did since the last one, and what it learnt."""
        line = ("equalizer: %d swaps, %d ways given up as too late, %d spared, %d effects, %.2f of the tolerance, "
                "worked out %.2f s ahead, frames of %.1f ms" % (self.swapped, self.dropped, self.spared, self.effects,
                                                                 self._coarse, self._lead, 1000 * self._period))
        self.swapped = self.dropped = self.spared = self.effects = 0
        return line

    def close(self):
        if self._home is not None:
            self._home.clearProperty(SHOWN)
