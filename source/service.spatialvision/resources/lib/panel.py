"""The empty room over the film: its window, the seat, the title, and how to get at Kodi.

The controls are added to Kodi's own full-screen video window rather than to a
dialog: a script's dialog is modal and would take the remote away from the
player.

Kodi lets an add-on at its controls once a GUI frame: the first call that waits
gets in, and then Kodi keeps its door open for some 2 ms, but only if another
call is waiting right then. One thread alone mostly misses it, and makes one call
a frame. So a thread, the doorstop, keeps one cheap call waiting: then some 50
animation effects, or hundreds of cheap calls, get in every frame. Each effect of
setAnimations costs Kodi some 40 microseconds. The calls are queued, the most
urgent first, and another thread, the sender, makes them: it waits for Kodi, so
that it is there at every frame's opening, whatever the add-on is busy with.
Instead of the doorstop, a second sender may keep the door open, its own call
waiting; which way lets in the most is tried now and then (_Helpers), and the
plain way, one sender alone, is kept when neither helps. Window properties need
no opening: the first call back in a frame shows the sets whose time has come.

The controls are made with their place, size, picture and colour, which costs no
call, and are added a few at a time: Kodi's picture freezes while it adds them.

The room is in a corner of the screen, in a window of its own, or fills the screen: then the film's
title and time are at the top right and the equalizer, if wanted, at the bottom left. Only fonts that every skin has are used (font10, font12, font13),
and every picture is the add-on's own: it looks the same whatever the skin.

Or it is a module of one of one's own views (views.py): in a box anywhere over the video, on a ground of its own, with its name.
"""

import os
import shutil
import tempfile
import threading
import time

import xbmcgui

import dome
import ending
import letters
from meters import Meters, box
from scene import (
    INSIDE_GAP, INSIDE_HIGH, INSIDE_WIDE, MARGIN, MAX_OBJECTS, PANEL_H, PANEL_W, SEATS, STANDARD, Layout, edge_of, logo_heart, logo_width,
    logo_words, project, rgb, room_file, surface,
)

FULLSCREEN_VIDEO = 12005
HOME = 10000
# The sets now shown (overlay.py), as "_go__3a__7b_"; _go_ once the scene is shown at all, see _reveal().
SHOWN = "spatialvision.shown"
# Set while the room is put aside (Overlay.park()): all that is not in a set is hidden by it.
PARKED = "spatialvision.parked"
GO = "_go_"
REVEALED = "String.Contains(Window(Home).Property(%s),%s)" % (SHOWN, GO)
# While the room is made, the add-on's eye turns its ring in the middle of it (tools/make_loading.py): all
# that is in it is made unseen meanwhile, all at once, then shown in one frame. Kodi turns the ring itself.
LOADING_FILES = ("loading_eye.png", "loading_ring.png")
LOADING_SIZE, LOADING_UP = 188, 40  # panel pixels: the logo's square, and how far above the room's middle
LOADING_FADE = 0.3  # seconds the logo takes to go, and what is shown to come
LOADING_MOST = 3.0  # seconds from the opening after which the scene is shown, all made or not
LOADING_SEEN = "!%s + !String.Contains(Window(Home).Property(%s),parked)" % (REVEALED, PARKED)
OTHER = ".b"  # after those names, for one that takes the place of another that is still there (View.after): the one after it has them as they are
LOADING_TURN = ("conditional", "effect=rotate end=-360 center=auto time=2000 loop=true condition=true")
LOADING_GOES = ("hidden", "effect=fade start=100 end=0 time=%d" % round(1000 * LOADING_FADE))
WHITE = (255, 255, 255)
CLEAR = "0x00FFFFFF"  # the colour of a control not seen: any call before it is added waits for Kodi

BACK = (17, 19, 22)  # what is behind the room, see panel.png
CORNER = 18  # panel pixels: how round panel.png's corners are
GLASS, GLASS_LIGHT = (20, 23, 29), 0.66  # the boxes over the room in full screen, as on the web page
DIM = (150, 158, 172)  # words of less weight

# The title, in the panel's pixels: the format's logo, if there is one, and the words next to it.
LOGO = (22, 10, 128, 54)  # the widest logo's box; each is as wide as what it shows (scene.logo_width)
LOGO_LINE = 32  # how far down in it the format's name stands; the words stand on the same line
WORDS_AT, WORDS_GAP = 22, 18  # the words alone, or that far after the logo's right edge
WORDS_AFTER_LOGO = LOGO[0] + LOGO[2] + WORDS_GAP  # after the widest
# Or on the picture surface of the front wall (« Logo »: « Sur l'image »), behind the speakers and the objects: the
# two together in its middle, turned as it is (scene.surface(), scene.SEEN).
LETTERS = {".": 8.5, " ": 8.0, **dict.fromkeys("0123456789", 18.5)}  # 1080p pixels each takes in font13, about...
LETTER = 16.5  # ... and any other
CAPITAL, LARGEST = 21.0, 1.6  # how high its digits are; the most they are made larger, to go with a logo
LEFT, RIGHT, CENTER_X, CENTER_Y = 0, 1, 2, 4  # Kodi's XBFONT_*: the words' middle is known, whatever the font
STAND = 11  # how far below it they stand, as measured on a TV, in 1080p pixels whatever the panel's size
CHAR = 16.5  # 1080p pixels a letter of font13 takes, about, in most skins: to cut a long title in time

# Full screen, in 1080p pixels: the room as big as it fits above the equalizer, in the middle.
FULL_SCALE = 2.56
FULL_AT = (147, -100)  # the panel's corner then
FULL_TITLE = (40, 30)  # where the title is: as a window's at size 100 would have it there

# A module of one's own views, in pixels of a video 1920 x 1080, as the web page has it (shell.css): the line around it, what
# stays free around the room in it, and how opaque its ground is at least.
FRAME, FRAME_CLEAR, GROUND_LEAST = (52, 57, 68), 10, 0.9
MODULE = (14, 16, 20)  # its ground, unless it is black

# The equalizer beside a window, in 1080p pixels at size 100: stacked with it, as wide...
EQ_H, EQ_GAP, EQ_TOP, EQ_BELOW, EQ_LEFT, EQ_RIGHT = 240, 20, 24, 46, 12, 18
BESIDE = 180  # ... or, from that size on, beside it toward the centre
EQ_BESIDE = (540, 400, (10, 42, 510, 296))  # then: its window, and in it the grid (x, bars' top, width, bars)
UNIT = 1.8  # 1080p pixels of a pixel of the web page's meters, at size 100
# In full screen, in units: the box, and the grid in it (left, bars' top, right, bars' height).
EQ_FULL = (340, 139, (4, 14, 10, 99))

# Kodi's door. What a frame's opening takes, in animation effects of some 40 microseconds: at first,
# then as learnt (more when calls keep getting in), and what a call without effects costs.
DOOR, DOOR_LEAST, DOOR_MOST = 44, 16, 72
CHEAP = 0.12
EQ_SHARE = 20  # effects of each frame's opening the equalizer may take while the room has nothing due
EQ_PART = 0.18  # of the effects that get in each frame, the equalizer's at least, be the room's calls due
EQ_FLOOR = 2.5  # frames: the equalizer has one call in so many at the least
PAUSE = 0.003  # seconds the doorstop waits after each of its calls: one flat out would slow the GUI
# Seconds from a frame's opening during which the add-on's own work waits, and before it: the sender
# and the doorstop need Python's lock then, which a busy thread keeps for up to 5 ms.
DOOR_TIME, DOOR_AHEAD = 0.003, 0.001
# The controls are added in parts: so many at most, or that many KB of pictures not shown before.
ADD_CONTROLS, ADD_KB = 100, 40.0
# What is queued, most urgent first: the objects that move, those that come up, the others, the
# speakers' lights, then the rest (the title). The equalizer takes what is left.
MOVING, APPEARING, OBJECT, SPEAKER, PANEL, PARK = range(6)
LOADING = -1  # the loading sign's turning, given once before all

_SIZES = {}  # picture -> its size in KB


def argb(light, tint):
    """`light` is (opacity,), then in that tint, or (opacity, red, green, blue)."""
    shades = [int(round(255 * min(1.0, max(0.0, each)))) for each in light]
    return "%02X%02X%02X%02X" % tuple(shades if len(shades) == 4 else shades + list(tint))


def effects_of(argument):
    """How many animation effects a call's argument gives: a list of animations, or (control, them)."""
    if isinstance(argument, tuple) and len(argument) == 2 and isinstance(argument[1], list):
        argument = argument[1]
    if isinstance(argument, list) and argument and isinstance(argument[0], tuple):
        return len(argument)
    return 0


def _kb(path):
    size = _SIZES.get(path)
    if size is None:
        try:
            size = os.path.getsize(path) / 1024.0
        except OSError:
            size = 0.0
        _SIZES[path] = size
    return size


class Job:
    """Calls that go together, made in order: [(call, argument, effects)]. `rank` tells which job is
    the most urgent, `due` the film time by which it has to be done (None if it may wait), `late`
    the one from which on a job not begun is worked out anew instead."""

    def __init__(self, calls, rank, due=None, late=None):
        self.calls, self.rank, self.due, self.late = calls, rank, due, late
        self.begun = False

    @property
    def effects(self):
        return sum(effects for _, _, effects in self.calls)


class _Doorstop(threading.Thread):
    """Keeps a cheap call waiting for Kodi, so that it opens its door every frame, and tells the panel
    each time it got in: the start of a frame's opening."""

    def __init__(self, control, entered):
        super().__init__(name="spatialvision doorstop", daemon=True)
        self.control, self.entered = control, entered
        self.wanted = threading.Event()
        self.stopped = False
        self.calls = 0
        self.fault = None

    def run(self):
        try:
            while not self.stopped:
                if not self.wanted.wait(0.25):
                    continue
                if self.stopped:
                    break
                self.control.setVisible(False)
                self.calls += 1
                if not self.stopped:
                    self.entered(time.monotonic())
                time.sleep(PAUSE)
        except Exception as err:  # the main thread does it all then, as before
            self.fault = "%s: %s" % (type(err).__name__, err)

    def stop(self):
        """Its last call may still be under way: see ending.over()."""
        self.stopped = True
        self.wanted.set()


class _Sender(threading.Thread):
    """Makes the queued calls, the most urgent first, one after the other: see Panel._send_one(). A
    second one, while it helps (see _Helpers), has its call waiting when the first one's is made:
    Kodi lets it in with the same opening, whatever Python does meanwhile."""

    def __init__(self, panel, number):
        super().__init__(name="spatialvision sender %d" % (number + 1), daemon=True)
        self.panel, self.number = panel, number
        self.stopped = False
        self.fault = None

    def run(self):
        panel = self.panel
        try:
            while not self.stopped:
                if (not self.number or panel._helpers.mode == "two") and panel._send_one(me=self):
                    continue
                with panel._work:
                    if not self.stopped and not panel._queue:
                        panel._work.wait(0.1)
                    elif not self.stopped:
                        panel._work.wait(0.02 if self.number else 0.005)  # nothing it may make now
        except Exception as err:  # the add-on's thread makes them then, as before
            self.fault = "%s: %s" % (type(err).__name__, err)

    def stop(self):
        """Its last call may still be under way: see ending.over()."""
        self.stopped = True
        with self.panel._work:
            self.panel._work.notify_all()


class _Helpers:
    """Which threads help the calls in: "stop", the doorstop and one sender; "two", two senders whose
    calls wait for Kodi together; or "alone", one sender, the plain way. Each try runs the one in use,
    then another, for so many frames in which calls waited; the other is kept if more calls get in
    with each frame and Kodi's frames come no slower. A helper that brings little is not kept: the
    plain way is kept if it lets in nearly as many."""

    MODES = ("stop", "two", "alone")
    THREADS = {"stop": 2, "two": 2, "alone": 1}  # threads that wait for Kodi
    FIRST, SECOND, EVERY = 2.0, 30.0, 90.0  # seconds after the room is there until the tries
    FRAMES, LONGEST = 48, 6.0  # frames to judge a way from, seconds that may take at most
    MORE = 1.1  # times the calls a frame that more threads must bring; fewer may bring less by as much
    SLOWER = 1.1  # how much longer they may make Kodi's frames
    LEAST = 1.1  # calls a frame with a helper, under which it does not help any more

    def __init__(self, now):
        self.mode = "stop"  # in use
        self.kept = "stop"  # the one a try came back to
        self.trying = None  # None, or the way being judged while trying
        self.tried = 0
        self.next = now + self.FIRST
        self.since = now
        self.calls = self.frames = 0
        self.gaps = []
        self.found = {}  # mode -> (calls a frame, seconds between frames)
        self.steady = [0, 0]  # calls, frames with a helper: is it still worth it?
        self.tries = []  # what each try found, for the report

    def begin(self, now):
        """The room is there: the first try soon."""
        self.next = now + self.FIRST

    def frame(self, now, calls, gap):
        """A frame was seen; the one before had `calls` (None: it does not tell), `gap` seconds long."""
        if calls is not None:
            self.calls += calls
            self.frames += 1
            if gap < 0.1:
                self.gaps.append(gap)
        if self.trying is None:
            if calls is not None and self.mode != "alone":
                self.steady[0] += calls
                self.steady[1] += 1
                if self.steady[1] >= 4 * self.FRAMES:
                    if self.steady[0] < self.LEAST * self.steady[1]:
                        self.mode = self.kept = "alone"  # it does not help any more
                    self.steady = [0, 0]
            if now >= self.next:
                self._judge(now, self.kept)
            return
        if self.frames < self.FRAMES:
            if now - self.since > self.LONGEST:  # too little to tell from: as before, and try later
                self._done(now, self.kept)
            return
        self.gaps.sort()
        self.found[self.trying] = (self.calls / self.frames, self.gaps[len(self.gaps) // 2] if self.gaps else 0.0)
        if self.trying == self.kept:
            others = [mode for mode in self.MODES if mode != self.kept]
            self._judge(now, others[self.tried % len(others)])
            return
        other, kept = self.trying, self.kept
        (calls_other, gap_other), (calls_kept, gap_kept) = self.found[other], self.found[kept]
        threads = self.THREADS[other] - self.THREADS[kept]
        more = self.MORE if threads > 0 else 1.0 / self.MORE if threads < 0 else 1.0
        better = calls_other >= more * calls_kept and (not gap_kept or gap_other <= self.SLOWER * gap_kept)
        self.tries.append("%s %.1f, %s %.1f calls a frame, %.1f/%.1f ms" % (
            other, calls_other, kept, calls_kept, 1000 * gap_other, 1000 * gap_kept))
        self.tried += 1
        self._done(now, other if better else kept)

    def _judge(self, now, mode):
        self.trying = self.mode = mode
        self.since = now
        self.calls = self.frames = 0
        self.gaps = []

    def _done(self, now, mode):
        self.trying, self.mode, self.kept = None, mode, mode
        self.next = now + (self.SECOND if self.tried < 2 else self.EVERY)
        self.steady = [0, 0]


def pixels(place, skin):
    """A box told at 1080 lines (left, top, width, height), in whole pixels of the skin."""
    left, top, right, foot = (int(round(each * skin)) for each in (place[0], place[1], place[0] + place[2], place[1] + place[3]))
    return left, top, right - left, foot - top


def fitted(place, name, how):
    """(scale, left, top) of the room in a module, at 1080 lines: as large as its box lets it be, in the middle of it below its name,
    `name` wide, or of all of it where it stays beside that. Nothing that moves in it is ever cut either."""
    import stage

    left, top, wide, high = place
    (first, up, last, down), (least_x, least_y, most_x, most_y) = stage.reach(how)

    def below(above):
        tall = high - above - FRAME_CLEAR
        x, y, middle_x, middle_y = wide / 2.0, above + tall / 2.0, (first + last) / 2.0, (up + down) / 2.0
        k = min((wide - 2 * FRAME_CLEAR) / (last - first), tall / (down - up),
                (x - 4) / (middle_x - least_x), (x - 4) / (most_x - middle_x), (y - 4) / (middle_y - least_y), (high - y - 4) / (most_y - middle_y))
        return k, left + x - k * middle_x, top + y - k * middle_y

    scale, x, y = below(FRAME_CLEAR)
    if name and x + scale * first < left + name + FRAME_CLEAR:
        scale, x, y = below(letters.NAME_HIGH)
    return scale, x, y


def sign_in(place, scale, x, y):
    """(left, top, size) at 1080 lines of the loading sign in a module, its middle wanted there: all of it below the module's name."""
    left, top, wide, high = place
    size = min(LOADING_SIZE * scale, 0.6 * min(wide, high - letters.NAME_HIGH))
    least, most = (left + FRAME_CLEAR, top + letters.NAME_HIGH), (left + wide - FRAME_CLEAR - size, top + high - FRAME_CLEAR - size)
    return (*(min(max(at - size / 2.0, first), last) for at, first, last in zip((x, y), least, most)), size)


class View:
    """How the settings want the room: where, how big, and what goes with it.

    `meters` is None, or {"names", "notches", "peaks", "black", "size"} when the equalizer is shown.

    In one of one's own views it is a module, with a `box` in place of a corner and a size: (left, top, width, height) in pixels of
    a video 1920 x 1080. `beside`: the other modules of the sound there, [(kind, box)], "meters" or "objects" (boards.py). `words`:
    their names and what they say (boards.words_of()); `ground`: how opaque the ground of them all is, by default as `opacity`, but no
    less than GROUND_LEAST; `black`: whether it is black (« Fond noir »); `notches`, `peaks`: of the levels; `crowded`: whether windows of
    the picture's analysis go on beside them all, for which Kodi needs time too; `edged`: whether each has a line around it.
    """

    def __init__(self, corner="bottomright", size=100, opacity=0.9, seat=1.0, seat_kind="armchair",
                 rounded=True, clock=False, black_room=False, meters=None, layout=None, screen=1.0, room=0.0, grid=1.0,
                 edge=False, inside=False, dome=None, headphones=True, box=None, beside=(), words=None, ground=None, black=True,
                 notches=True, peaks=True, crowded=False, edged=True, after=None, logo_opacity=1.0, channels_opacity=1.0):
        self.corner, self.size, self.opacity, self.seat, self.seat_kind = corner, size, opacity, seat, seat_kind
        self.screen = screen  # how opaque the picture surface on the front wall is, 0 when hidden
        self.room = room  # how opaque the room itself is (« Opacité de la pièce »): at 1, no film through it
        self.grid = grid  # how opaque its lines are (« Opacité du quadrillage »)
        self.edge = edge  # its outer line, not the window's, is MARGIN from the picture's side (« Contre le bord »): edge_of()
        self.inside = inside  # the logo and the channels on the picture surface, not at the top (« Sur l'image »)
        self.logo_opacity, self.channels_opacity = logo_opacity, channels_opacity  # of the format's logo, and of the channels beside it
        self.dome = dome  # in place of the room, the binaural view: one of dome.VIEWS (« Angle de vue »)
        self.headphones = headphones  # whether its listener has them (« Casque »)
        self.rounded, self.clock, self.black_room = rounded, clock, black_room
        self.meters, self.layout = meters, layout
        self.box, self.beside, self.words, self.black, self.notches, self.peaks = box, tuple(beside), words or {}, black, notches, peaks
        self.ground = max(opacity, GROUND_LEAST) if ground is None else ground
        self.crowded, self.edged = crowded, edged
        self.after = after  # the room this one takes the place of, there until this one has its first picture: no loading sign (stageoverlay.py)

    @property
    def full(self):
        return self.corner == "full" and not self.box


class Panel:
    called = "scene"  # which of View.words is its name as a module

    def __init__(self, media_dir, view, how=None, room=True):
        """`how`: what is in the room, as stage.of() takes it, for it to be as large as its box lets it be; `room`: whether there is one
        at all, or only what is beside it (View.beside)."""
        self.view = view
        self.side = 1 - view.after.side if view.after else 0  # whether its marks are the other ones (OTHER)
        self._marks = [name + OTHER * self.side for name in (SHOWN, PARKED)]
        self._media = media_dir
        self._full_media = None
        full = os.path.join(media_dir, "full")
        if view.full and os.path.isdir(full):
            self._full_media = full, set(os.listdir(full))
        self._opened = time.monotonic()
        # How Kodi is got at: learnt from when calls get in.
        self._lock = threading.Lock()  # what the threads share
        self._work = threading.Condition(self._lock)  # the sender waits on it for calls to make
        self._sending = {}  # sender -> (the job of the call it is making, since when)
        self._entered = None  # when Kodi let us in, in the frame we are at
        self._period = 1 / 24.0  # between two GUI frames that let us in
        self._gaps = []
        self._let_in = self._beat = 0.0  # when Kodi last let us in, and when that frame began
        self._calls = self._effects = 0
        self._given_up = 0  # jobs that would have come too late
        self._last_call = 0.0  # when the last call came back
        self._bursts = self._missed = 0
        self._used = 0.0  # effects made in this frame's opening so far
        self._door = DOOR  # what fits in an opening, as learnt
        self._clock = None  # (monotonic time, film time then, held) of the last round
        self._queue = []  # Jobs
        self.controls, self._parts = [], []
        self._files = {}  # id of a control -> the picture it shows, see _image()
        self._grounds, self._own = [], None  # the modules': (control, its picture), and the folder those are in
        self._added = False
        self._added_at = None
        self._door_at = 0.0  # when the last frame's opening began, about
        self._eq_credit, self._eq_time = 0.0, 0.0  # effects the equalizer may take, be the room's calls due
        self._eq_last = 0.0  # when its last call came back
        self._frame_calls, self._frame_waited = 0, False  # calls back in this frame, whether one waited for it
        self._helpers = _Helpers(self._opened)  # which threads help the calls in, as tried
        # The doorstop's own control: never seen. It waits until the controls are added: no call
        # before that needs Kodi's door.
        self._stop_control = xbmcgui.ControlImage(0, 0, 1, 1, os.path.join(media_dir, "white.png"),
                                                  colorDiffuse=CLEAR)
        self._doorstop = _Doorstop(self._stop_control, self._at_door)
        self._doorstop.start()
        self._senders = [_Sender(self, number) for number in range(2)]
        for sender in self._senders:
            sender.start()

        self.window = xbmcgui.Window(FULLSCREEN_VIDEO)
        self.screen_w = screen_w = self.window.getWidth() or 1920
        self.screen_h = screen_h = self.window.getHeight() or 1080
        # Skins lay their windows out at 1080 or 720 lines.
        self.skin = skin = screen_h / 1080.0
        if not room:
            self._bare()
            return
        margin = int(MARGIN * skin)
        if view.box:
            if how is None:  # as much as there may be: overlay.py's
                how = {"layout": view.layout or Layout(STANDARD), "cubes": "glass", "lines": True, "object_lines": "all", "wave": True, "stands": "dark",
                       "always": True, "seat": (view.seat_kind, view.seat)}
            name = view.words.get(self.called, "")
            scale, left, top = fitted(view.box, letters.name_wide(media_dir, name) if name else 0.0, how)
            self.scale, self.left, self.top = scale * skin, int(round(left * skin)), int(round(top * skin))
        elif view.full:
            self.scale = FULL_SCALE * skin
            self.left = int(round(FULL_AT[0] * skin))
            self.top = int(round(FULL_AT[1] * skin))
        else:
            self.scale = skin * view.size / 100.0
        width, height = self._px(PANEL_W), self._px(PANEL_H)
        blank = cut = 0
        if not view.full and not view.box:
            if view.edge:
                blank, cut = edge_of(view.corner, self.scale, skin, dome.Camera(view.dome).sides() if view.dome else None)
            self.left = margin - blank if "left" in view.corner else screen_w - width - margin + blank
            self.top = margin if "top" in view.corner else screen_h - height - margin
        self.width, self.height = width, height
        self.x, self.y = self.left + width // 2, self.top + height // 2
        # Its background, up to a little beyond the room there; and where the header starts: never past the margin.
        ground = (self.left + cut if "left" in view.corner else self.left, self.top, width - cut, height)
        self._head = self.left + blank if "left" in view.corner else self.left

        grid = {} if view.grid >= 1.0 else {"colorDiffuse": "0x" + argb((view.grid,), WHITE)}
        self.room = self._image(self.left, self.top, width, height,
                                "dome_back_%s.png" % view.dome if view.dome else "studio.png", **grid)
        self.front = None  # what is before all that moves: the binaural view's glass
        if view.dome:
            self.front = self._image(self.left, self.top, width, height, "dome_front_%s.png" % view.dome)
        self.screen = None  # the picture surface, over the front wall
        if view.screen > 0.0:
            self.screen = self._image(self.left, self.top, width, height, "screen.png",
                                      colorDiffuse="0x" + argb((view.screen,), WHITE))
        # How much of the film is seen through the window; what is in it stays as it is.
        opacity = view.opacity
        if view.box:
            self.back, opacity = self._module(view.box, name), 1.0
        elif view.full:
            tint, opacity = ((0, 0, 0), 1.0) if view.black_room else (BACK, opacity)
            self.back = [self._image(0, 0, screen_w, screen_h, "white.png", colorDiffuse="0x" + argb((opacity,), tint))]
        elif view.rounded:
            self.back = [self._image(*ground, "panel.png",
                                     colorDiffuse="0x" + argb((opacity,), BACK))]
        else:
            self.back = [self._image(*ground, "white.png",
                                     colorDiffuse="0x" + argb((opacity,), BACK))]
        self.back *= opacity > 0.0
        # All the room covers, up to its outer lines, in the background's colour: the film is not seen
        # through it as opaque as it is. Its lines are over it, as they are.
        self.fill = None
        if getattr(view, "room", 0.0) > 0.0:
            self.fill = self._image(self.left, self.top, width, height, "studio_fill.png",
                                    colorDiffuse="0x" + argb((min(1.0, view.room),), BACK))
        # The seat and the head of who is in it, as one: an armchair, a sofa or a radar on the floor.
        self.seat, place, name = None, SEATS.get(view.seat_kind), "seat_%s.png" % view.seat_kind
        if view.dome:  # the listener, until there is a picture with them in it
            place, name = dome.HEADS[view.dome], "dome_%s_%s.png" % ("listener" if view.headphones else "barelistener", view.dome)
        if place and view.seat > 0.0:
            x, y, wide, high = map(self._px, place)
            self.seat = self._image(self.left + x, self.top + y, wide, high, name,
                                    colorDiffuse="0x" + argb((view.seat,), WHITE))
        # The loading sign, over the room's middle: the eye, then its ring.
        self.loading = []
        if not view.after and all(os.path.exists(self._file(name)) for name in LOADING_FILES):
            across, up = dome.LOADING if view.dome else project(0.0, 0.0, 0.5)[:2]
            half = LOADING_SIZE / 2.0
            x, y, size = self._px(across - half), self._px(up - LOADING_UP - half), self._px(LOADING_SIZE)
            if view.box:
                x, y, size = (int(round(each * skin)) for each in sign_in(view.box, scale, left + across * scale, top + (up - LOADING_UP) * scale))
                x, y = x - self.left, y - self.top
            self.loading = [self._image(self.left + x, self.top + y, size, size, name) for name in LOADING_FILES]
        self._home = xbmcgui.Window(HOME)
        self._revealed_at = None  # when the scene was shown, see _reveal()
        self._revealed_why = ""
        self._header(view)
        self.meters = self._meters(view)

    def _bare(self):
        """There is no room."""
        self.scale, self.left, self.top, self.width, self.height = self.skin, 0, 0, 0, 0
        self.room = self.front = self.screen = self.fill = self.seat = self.meters = None
        self.back, self.loading = [], []
        self._home = xbmcgui.Window(HOME)
        self._revealed_at, self._revealed_why = None, ""
        self._no_header()

    def _no_header(self):
        self.logo = self.title = self.clock = self._inside = None
        self.titled = ("", "")

    def _module(self, place, name, small=""):
        """The controls of what a module stands on (letters.ground()), with its name and what is beside that."""
        view, made = self.view, []
        self._own = self._own or tempfile.mkdtemp(prefix="spatialvision-")
        for data, (x, y, wide, high) in letters.ground(self._media, place[2], place[3], name, small, (0, 0, 0) if view.black else MODULE,
                                                       view.ground, FRAME if view.edged else None, view.rounded):
            path = os.path.join(self._own, "%d.png" % len(self._grounds))
            with open(path, "wb") as file:
                file.write(data)
            made.append(xbmcgui.ControlImage(*pixels((place[0] + x, place[1] + y, wide, high), self.skin), ""))
            self._grounds.append((made[-1], path))
        return made

    def _header(self, view):
        """The logo, the words beside it, and the film's title and time."""
        if view.box:
            self._no_header()
            return
        skin = self.skin
        if view.full:  # as a window's at size 100 would have them, in the screen's corner
            left, top, scale = FULL_TITLE[0] * skin, FULL_TITLE[1] * skin, skin
            right = self.screen_w - MARGIN * skin
            start = self.screen_w / 2.0
        else:
            left, top, scale = self._head, self.top, self.scale
            right = self.left + self.width - WORDS_AT * scale
            start = self.left + self.width * 0.42  # after the logo and the number of objects
        px = lambda value: int(round(value * scale))  # noqa: E731
        x, y, wide, high = map(px, LOGO)
        self.logo = xbmcgui.ControlImage(int(left) + x, int(top) + y, wide, high, "")
        middle = top + px(LOGO[1] + LOGO_LINE) - STAND * skin
        self._words_top = int(round(middle - high / 2))
        self._words_left, self._px_header = int(left), px
        self.title = xbmcgui.ControlLabel(
            int(left) + px(WORDS_AT), self._words_top, int(self.width if not view.full else 640 * skin) - px(
                WORDS_AFTER_LOGO), high, "", alignment=CENTER_Y,
        )
        self.titled = ("", "")  # the logo and the words
        # how opaque the logo and the channels beside it are: a fade that stays, with whatever turns them
        fade = lambda value: [] if value >= 0.995 else [(  # noqa: E731
            "conditional", "effect=fade start=%d end=%d time=0 condition=true" % (
                round(max(0.0, value) * 100), round(max(0.0, value) * 100)))]
        self._fade_logo, self._fade_words = fade(view.logo_opacity), fade(view.channels_opacity)
        self._inside = surface() if view.inside and not view.full else None  # on the picture surface: _put_inside()
        self.clock = None
        if view.clock:
            self._clock_width = int(right - start)
            self.clock = xbmcgui.ControlLabel(int(start), self._words_top, self._clock_width, high, "",
                                              alignment=RIGHT | CENTER_Y)

    def set_film(self, title, total):
        """The film's title and how long it is, in seconds: the time elapsed follows by itself."""
        if not self.clock:
            return
        hours = int(total) // 3600
        letters = len("%d:00:00" % hours if hours else "00:00") * 2 + 3
        room = int((self._clock_width / self.skin) / CHAR) - letters - 2
        title = title.replace("[", "(").replace("]", ")")  # not to be taken for Kodi's own marks
        if len(title) > room:
            title = title[:max(0, room - 1)].rstrip() + "…" if room > 4 else ""
        time_words = "[COLOR FF%02X%02X%02X]$INFO[Player.Time] / $INFO[Player.Duration][/COLOR]" % DIM
        self._later([(self.clock.setLabel, ("[B]%s[/B]   " % title if title else "") + time_words)])

    def _meters(self, view):
        layout = view.layout
        if not view.meters or view.box or not layout or not layout.meters():
            return None
        skin, wanted = self.skin, view.meters
        if view.full:
            unit = UNIT * wanted.get("size", 100) / 100.0 * skin
            wide, high, (pad_left, pad_top, pad_right, bars) = EQ_FULL
            frame = (int(MARGIN * skin), int(round(self.screen_h - MARGIN * skin - high * unit)),
                     int(round(wide * unit)), int(round(high * unit)))
            grid = (frame[0] + pad_left * unit, frame[1] + pad_top * unit,
                    frame[2] - (pad_left + pad_right) * unit, bars * unit)
            black = wanted.get("black") or view.black_room
            back, opacity = ((0, 0, 0), 1.0) if black else (GLASS, GLASS_LIGHT)
            radius = 14 * unit
        else:
            s = view.size / 100.0
            x_r, y_r, w_r, h_r = self.left / skin, self.top / skin, self.width / skin, self.height / skin
            g = round(EQ_GAP * s)
            if view.size >= BESIDE:
                eq_w, eq_h, (gx, gy, gw, gh) = EQ_BESIDE
                e = min(s, (1920 - 2 * MARGIN - w_r - g) / float(eq_w))
                w_e, h_e = round(eq_w * e), round(eq_h * e)
                x_e = x_r - g - w_e if "right" in view.corner else x_r + w_r + g
                y_e = y_r if "top" in view.corner else y_r + h_r - h_e
                grid = (x_e + gx * e, y_e + gy * e, gw * e, gh * e)
                unit = UNIT * e
            else:
                h_e = min(round(EQ_H * s), 1080 - 2 * MARGIN - h_r - g)
                x_e, w_e = x_r, w_r
                y_e = y_r - g - h_e if "bottom" in view.corner else y_r + h_r + g
                grid = (x_e + EQ_LEFT * s, y_e + EQ_TOP * s, w_e - (EQ_LEFT + EQ_RIGHT) * s,
                        max(1.0, h_e - (EQ_TOP + EQ_BELOW) * s))
                unit = UNIT * s
            frame = tuple(int(round(value * skin)) for value in (x_e, y_e, w_e, h_e))
            grid = tuple(value * skin for value in grid)
            unit *= skin
            back, opacity = BACK, view.opacity  # as the room's window
            radius = CORNER * s * skin if view.rounded else 0
        bass = layout.subs[0] if layout.subs else None
        return Meters(self._file, layout.meters(), frame, grid, unit, names=wanted.get("names", True),
                      notches=wanted.get("notches", True), peaks=wanted.get("peaks", True), back=back,
                      opacity=opacity, radius=radius, bass=bass, skin=skin,
                      anchor="right" if not view.full and "right" in view.corner else "left")

    def _add(self, under=(), over=(), beside=()):
        """What to put on the screen, with these below the seat and those above it, and `beside` over all. It is added a part
        at a time, see prepare(). What is not to be seen at first is made so (CLEAR, no words):
        any call before a control is added waits for Kodi, long."""
        controls = [self._stop_control, *self.back] + [self.fill] * bool(self.fill) + [self.room] * bool(self.room)
        controls += [self.screen] * bool(self.screen)
        header = [self.logo, self.title] * bool(self.title)
        controls += header * bool(self._inside)  # on the picture surface: behind all that is in the room
        controls += self.loading  # with the first: it is there while the rest is added
        controls += list(under) + [self.seat] * bool(self.seat)
        controls += list(over) + [self.front] * bool(self.front)
        if self.meters:
            controls += self.meters.controls
        controls += header * (not self._inside) + [self.clock] * bool(self.clock) + list(beside)
        self.controls = []  # those added so far
        # In parts: Kodi's picture stands still while it adds them, and loads the pictures not loaded yet.
        parts, part, seen, kb = [], [], set(), 0.0
        for control in controls:
            path = self._files.get(id(control))
            more = _kb(path) if path and path not in seen else 0.0
            if part and (len(part) >= ADD_CONTROLS or kb + more > ADD_KB):
                parts.append((part, kb))
                part, kb = [], 0.0
            if path:
                seen.add(path)
            part.append(control)
            kb += more
        if part:
            parts.append((part, kb))
        self._parts = parts

    def prepare(self):
        """Put the next parts of the room on the screen; True once it is all there. Cheap enough to be
        called in every round, also before there is anything to draw."""
        if self._added:
            return True
        if not self.controls and not self._parts:
            return False  # not laid out yet
        if not self.controls:
            self._first_calls()
        count = 0
        while self._parts and count < 2 * ADD_CONTROLS:
            part, kb = self._parts.pop(0)
            self.window.addControls(part)
            self.controls += part
            count += len(part)
            if kb > ADD_KB / 4:
                break  # Kodi's picture stood still a while: the next part in the next round
        if self._parts:
            return False
        self._added, self._added_at = True, time.monotonic()
        self._helpers.begin(self._added_at)
        # The ring turns, and the logo goes once the scene is shown: given once, Kodi does the rest. Before
        # any other call (LOADING, the first rank).
        if self._grounds:  # not from Kodi's texture cache, which would keep them for good
            self._later([(lambda path, control=control: control.setImage(path, False), path) for control, path in self._grounds], LOADING)
        if self.loading:
            eye, ring = self.loading
            self._later([(ring.setAnimations, [LOADING_TURN, LOADING_GOES]), (eye.setAnimations, [LOADING_GOES]),
                         (eye.setVisibleCondition, LOADING_SEEN), (ring.setVisibleCondition, LOADING_SEEN)], LOADING)
        later = []
        if self.meters:
            later += self.meters.first_calls()
        if later:
            self._later(later)
        self._send()
        return True

    def _first_calls(self):
        """What is done once, before the first controls are added."""
        self._home.clearProperty(self._marks[0])  # nothing shown yet: the loading sign is

    def _reveal(self, tokens, why, since=None):
        """Show the scene: the loading sign goes and all that is in it comes, in one frame (one window
        property, which needs no opening). `since`: when it was asked for, the opening by default."""
        self._revealed_at = time.monotonic()
        self._revealed_why += "%s%.2f s (%s)" % (", then " if self._revealed_why else "",
                                                 self._revealed_at - (self._opened if since is None else since), why)
        self._home.setProperty(self._marks[0], GO + tokens)

    def _image(self, x, y, wide, high, name, **how):
        """A ControlImage of one of the add-on's pictures; which file it shows is kept, to add it in time."""
        path = self._file(name)
        control = xbmcgui.ControlImage(x, y, wide, high, path, **how)
        self._files[id(control)] = path
        return control

    def _file(self, name):
        if self._full_media and name in self._full_media[1]:
            return os.path.join(self._full_media[0], name)
        return os.path.join(self._media, room_file(self._media, name))  # the room drawn's own, if it has one

    def _px(self, value):
        return int(round(value * self.scale))

    def set_title(self, logo, words):
        """`logo` is one of the logo_*.png, or "" for words only."""
        if (logo, words) == self.titled or not self.title:
            return
        calls = []
        if self._inside:
            path = logo and self._file("logo_%s.png" % logo)
            calls += self._put_inside(logo_width(path, 1.0) if logo else 0.0, logo_heart(logo), logo_words(logo),
                                      sum(LETTERS.get(each, LETTER) for each in words))
            if logo != self.titled[0]:
                calls.append((self._show_logo, path))
        elif logo != self.titled[0]:
            path = logo and self._file("logo_%s.png" % logo)
            if logo:  # as wide as it is, the words right after it
                wide = logo_width(path, LOGO[3])
                calls += [(self.logo.setWidth, max(1, self._px_header(wide))),
                          (self._put_words, LOGO[0] + wide + WORDS_GAP)]
            else:
                calls.append((self._put_words, WORDS_AT))
            calls.append((self._show_logo, path))
            calls += [(self.logo.setAnimations, self._fade_logo), (self.title.setAnimations, self._fade_words)]
        self.titled = (logo, words)
        self._later(calls + [(self.title.setLabel, words)])

    def _put_inside(self, shape, heart, stands, letters):
        """The calls that put the logo, so many times as wide as it is high and its middle that far down in it (0 to 1),
        and the words, that many 1080p pixels wide in their font, together in the middle of the picture surface and
        turned as it is. That font has one size: the words are made smaller, or larger, to stand on the line of the
        logo's name and be as high as goes with it (`stands`: scene.logo_words())."""
        across, up, long, degrees = self._inside
        k = self.scale
        high = INSIDE_HIGH * long
        gap = INSIDE_GAP * long if shape and letters else 0.0
        # The words' height, in the panel's pixels: as the logo's name, or alone as at the size of a window of 100 %
        tall = stands[1] * high if shape else CAPITAL * min(1.0, long / 218.0)
        fit = min(1.0, INSIDE_WIDE * long / max(1.0, shape * high + gap + letters * tall / CAPITAL))
        high, gap, tall = high * fit, gap * fit, tall * fit
        small = min(LARGEST if shape else 1.0, tall * k / (CAPITAL * self.skin))
        words = letters * self.skin / k * small
        wide = shape * high
        x = across - (wide + gap + words) / 2.0
        top = up - heart * high
        # What they both stand on; the words alone are in the middle themselves
        line = top + stands[0] * high if shape else up + STAND * self.skin * small / k
        spot = lambda value, start: int(round(start + value * k))  # noqa: E731
        centre = "%d,%d" % (spot(across, self.left), spot(up, self.top))
        turned = [("conditional", "effect=rotate start=%.2f end=%.2f center=%s time=0 condition=true"
                   % (-degrees, -degrees, centre))] if abs(degrees) > 0.05 else []
        put = lambda control: lambda place: control.setPosition(*place)  # noqa: E731
        calls = []
        if shape:
            calls += [(put(self.logo), (spot(x, self.left), spot(top, self.top))),
                      (self.logo.setWidth, max(1, int(round(wide * k)))), (self.logo.setHeight, max(1, int(round(high * k)))),
                      (self.logo.setAnimations, turned + self._fade_logo)]
        if letters:
            start, stand = spot(x + wide + gap, self.left), spot(line, self.top)
            label = int(round(40 * self.skin))  # a line of font13 needs no more
            zoomed = [("conditional", "effect=zoom start=%d end=%d center=%d,%d time=0 condition=true"
                       % (round(100 * small), round(100 * small), start, stand))] * (abs(small - 1.0) > 0.005)
            calls += [(put(self.title), (start, int(round(stand - STAND * self.skin - label / 2.0)))),
                      (self.title.setHeight, label), (self.title.setWidth, int(1.6 * letters * self.skin) + 8),
                      (self.title.setAnimations, turned + zoomed + self._fade_words)]
        return calls

    def _show_logo(self, path):
        # Not from Kodi's texture cache: it would keep the logo of an older version, of the same name.
        self.logo.setImage(path, False)

    def _put_words(self, x):
        self.title.setPosition(self._words_left + self._px_header(x), self._words_top)

    # -- getting at Kodi ---------------------------------------------------------------------------

    def _begin(self, now, held):
        """A new round: the film's time `now`, as it is at this moment."""
        self._clock = (time.monotonic(), now, held)
        self._entered = None
        if self._doorstop.fault or not self._doorstop.is_alive():
            self._doorstop.wanted.clear()

    def _expected(self, margin):
        """(when the next frame that may let us in begins, the film time it shows) from `margin`
        seconds from now on."""
        at, now, held = self._clock
        frames = max(1, -(-(at + margin - self._beat) // self._period))
        expected = self._beat + frames * self._period
        # What is drawn when Kodi lets us in shows from the next refresh on.
        return expected, now if held else now + (expected - at) + self._period

    def _shown_at(self, moment):
        """The film time a frame whose opening is at that moment shows."""
        at, now, held = self._clock
        return now if held else now + (moment - at) + self._period

    def _want(self, more=False):
        """Whether the doorstop is needed now: while calls are queued, or the equalizer moves."""
        if not self._doorstop.fault and self._helpers.mode == "stop" and self._added and (
                more or self._queue or self._sending or (
                self.meters and self._clock and not self._clock[2])):
            self._doorstop.wanted.set()
        else:
            self._doorstop.wanted.clear()

    def _fits(self, effects):
        """Whether a call with that many effects, made now, still gets in with this frame's opening."""
        since = time.monotonic() - self._door_at
        return 0.0 <= since < self._period / 4 and self._used + effects + CHEAP <= self._door

    def keep_clear(self, busy):
        """Wait first if work of `busy` seconds would hold Python's lock through a frame's opening: the
        sender and the doorstop need it then. For the add-on's other long work too."""
        if not self._added:
            return
        since = (time.monotonic() - self._beat) % self._period  # since the last opening
        if since < DOOR_TIME:
            time.sleep(DOOR_TIME - since)
        elif self._period - since < busy + DOOR_AHEAD:
            time.sleep(self._period - since + DOOR_TIME)

    def _queue_job(self, job):
        with self._work:
            self._queue.append(job)
            self._work.notify_all()

    def _later(self, calls, rank=PANEL):
        """Calls (call, argument) to make when there is room for them."""
        self._queue_job(Job([(call, argument, effects_of(argument)) for call, argument in calls],
                            (rank, time.monotonic())))

    def _send(self, *_):
        """Have the queued calls made: by the sender, or here should it have stopped, as many as get in
        with the next frame's opening."""
        if not self._senders[0].fault and self._senders[0].is_alive():
            with self._work:
                self._work.notify_all()
            return
        careful = False
        while self._send_one(careful):
            careful = True

    def _pick(self, me=None):
        """The most urgent job `me` may make, under the lock; those that would come too late are worked
        out anew. The second sender takes no job without an object (those go in order, one after the
        other), and neither takes one of an object whose call the other is making: a job's calls are
        made in order, by either."""
        if not self._added:
            return None  # a call before its control is added waits for Kodi, long
        self._queue.sort(key=lambda job: job.rank)
        seen = self._shown_at(time.monotonic()) if self._clock else None
        flying = {getattr(job, "slot", None) for sender, (job, _) in self._sending.items() if sender is not me}
        k = 0
        while k < len(self._queue):
            job = self._queue[k]
            if not job.begun and job.late is not None and seen is not None and seen > job.late:
                del self._queue[k]
                self._given_up += 1
                self._dropped(job)
                continue
            slot = getattr(job, "slot", None)
            if not (slot is None and me is not None and me.number) and (slot is None or slot not in flying):
                return job
            k += 1
        return None

    def _send_one(self, careful=False, me=None):
        """Make the next queued call; False when there is none (or, `careful`, it does not fit now)."""
        empty = False
        with self._lock:
            job = self._pick(me)
            if job is not None and not job.calls:  # nothing to make: it is done
                self._queue.remove(job)
                empty = True
            elif job is not None:
                call, argument, effects = job.calls[0]
                if careful and not self._fits(effects):
                    return False
                del job.calls[0]
                job.begun = True
                began = time.monotonic()
                self._sending[me] = (job, began)
        if job is None:
            return False
        if empty:
            self._done(job)
            return True
        finished = False
        try:
            call(argument)
        finally:
            with self._lock:
                self._sending.pop(me, None)
                # Done with its last call: taken from the queue at once, before the other sender
                # could look at it.
                if not job.calls and job in self._queue:
                    self._queue.remove(job)
                    finished = True
                self._work.notify_all()  # the other sender may make what it waited for
        self._count(effects, began)
        if finished:
            self._done(job)
        return True

    def _dropped(self, job):
        """A job given up before any of its calls was made: under the lock."""

    def _done(self, job):
        """All calls of a job are made."""

    def _count(self, effects, began):
        """A call came back: how much of the frame's opening it took."""
        now = time.monotonic()
        alone = self._doorstop.fault or not self._doorstop.is_alive() or self._helpers.mode != "stop"
        with self._lock:
            self._calls += 1
            self._effects += effects
            new = now - self._door_at > self._period / 2
            if new:  # it got in with an opening the doorstop did not tell of (yet)
                self._new_frame(now, began)
            self._used += effects + CHEAP
            self._frame_calls += 1
            self._frame_waited = self._frame_waited or now - began > DOOR_TIME
        if new:  # the first call back in this frame: what is due in it is shown now
            if alone:
                self._learn(now)
            self._door_swaps(now)

    def _new_frame(self, now, began):
        """A frame's opening was seen first at that moment. Under the lock."""
        self._learn_door(began)
        # The last frame tells how many calls get in with an opening, if one had waited for it and
        # some were still to be made after it.
        if self._frame_waited and (self._queue or self._sending):
            sample = self._frame_calls, now - self._door_at
        else:
            sample = None, None
        mode = self._helpers.mode
        self._helpers.frame(now, *sample)
        if self._helpers.mode != mode:
            self._want()  # the doorstop, as the way now tried or kept wants it
        self._door_at, self._used = now, 0.0
        self._frame_calls, self._frame_waited = 0, False

    def _learn_door(self, began):
        """A new frame's opening: if a call was made from the start of the last one on and then had to
        wait, all that got in with it is what fits. Under the lock."""
        if began is not None and 0.0 <= began - self._door_at < self._period / 4 and self._used > 1.0:
            self._door += 0.25 * (min(DOOR_MOST, max(DOOR_LEAST, self._used)) - self._door)

    def _make(self, call, argument, expected=None, effects=0):
        """Make one call from the add-on's own thread; True when it was cut off from those before,
        into a later frame."""
        began = time.monotonic()
        call(argument)
        self._count(effects, began)
        now = time.monotonic()
        entered = self._entered
        self._last_call = now
        if entered is not None and now - entered <= self._period / 2:
            return False
        self._entered = now
        if entered is not None:
            return True
        if expected is not None:  # what the room draws: did it get in with the frame it was meant for?
            self._bursts += 1
            self._missed += now - expected > self._period / 2
        return False

    def _at_door(self, moment):
        """The doorstop got in: a frame's opening has begun."""
        with self._lock:
            if moment - self._door_at > self._period / 2:
                self._new_frame(moment, min(began for _, began in self._sending.values()) if self._sending else None)
            self._used += CHEAP
        self._learn(moment)
        self._door_swaps(moment)

    def _door_swaps(self, moment):
        """What is to be done right at the start of a frame's opening."""

    def _learn(self, let_in):
        """Kodi has just let us in, in a new frame."""
        with self._lock:
            gap = let_in - self._let_in
            self._let_in = let_in
            # A call may come back well after its frame began, never before it.
            beat = self._beat + round((let_in - self._beat) / self._period) * self._period
            if let_in < beat or gap > 0.5:
                self._beat = let_in
            else:
                self._beat = beat + 0.1 * (let_in - beat)
            if 0.012 < gap < 0.07:
                self._gaps = self._gaps[-30:] + [gap]
                self._period = sorted(self._gaps)[len(self._gaps) // 2]

    def _tick_meters(self, scene, seen, held, expected, quiet=True):
        """The equalizer's calls that are due. It has its part of what gets in, be the room's calls due:
        a call when it fits in the opening beside the room's next one (all of it when the room has none
        due by the next frame, `quiet`), EQ_PART of the effects let in each frame, and one call every
        EQ_FLOOR frames at the least."""
        if not self.meters or not self._added:
            return
        moment = time.monotonic()
        if self._eq_time:  # its part of what gets in, since the last round
            self._eq_credit = min(EQ_SHARE + CHEAP, self._eq_credit + EQ_PART * self._door * (
                moment - self._eq_time) / self._period)
        self._eq_time = moment
        with self._lock:
            jobs = [job for job in self._queue if job.calls]
            ahead = 0.0 if quiet or not jobs else min(jobs, key=lambda job: job.rank).calls[0][2] + CHEAP

        def may(effects=1):
            cost = effects + CHEAP
            now = time.monotonic()
            if cost <= EQ_SHARE and (self._eq_credit >= cost or now - self._eq_last >= EQ_FLOOR * self._period):
                return True
            used = self._used if now - self._door_at <= self._period / 4 else 0.0  # this opening, or the next
            return used + cost + ahead <= self._door

        def make(call, argument, effects=None):
            if effects is None:
                effects = effects_of(argument)
            slipped = self._make(call, argument, None, effects)  # not the room's: not in its "% missed"
            self._eq_last = time.monotonic()
            self._eq_credit = max(0.0, self._eq_credit - effects - CHEAP)
            return slipped

        self.meters.tick(scene, seen, held, make, may)
    def report(self):
        """What the log is told once the room is put away: a line, and the equalizer's."""
        line = self._line()
        if self.meters and hasattr(self.meters, "report"):
            line += "\n" + self.meters.report()
        return line

    def _line(self):
        shown = max(0.001, time.monotonic() - self._opened)
        threads = []
        for name, thread in (("doorstop", self._doorstop), *(("sender", sender) for sender in self._senders)):
            if thread.fault:
                threads.append("%s stopped: %s" % (name, thread.fault))
        return ("shown %.0f s: %.0f calls a second, frames of %.1f ms, %.1f%% missed, %.0f effects a second, "
                "%.0f in an opening, added after %s s, scene shown after %s, doorstop %.0f calls a second, "
                "helpers %s%s, %d jobs given up%s" % (
                    shown, self._calls / shown, 1000 * self._period, 100.0 * self._missed / max(1, self._bursts),
                    self._effects / shown, self._door,
                    "%.2f" % (self._added_at - self._opened) if self._added_at else "-",
                    self._revealed_why or "-",
                    self._doorstop.calls / shown, self._helpers.mode,
                    "".join(" (%s)" % "; ".join(self._helpers.tries[-3:]) for _ in self._helpers.tries[:1]),
                    self._given_up, "".join(", " + each for each in threads)))

    def close(self, others=()):
        """`others`: more threads that call its controls, told to end."""
        self._doorstop.stop()
        for sender in self._senders:
            sender.stop()
        if self.meters:
            self.meters.close()
        try:
            if ending.over([self._doorstop, *self._senders, *others]) and self.controls:  # else Kodi stands still: they are left there
                self.window.removeControls(self.controls)
        except RuntimeError:
            pass  # the skin was reloaded and took them with it
        self.controls = []
        if self._own:
            shutil.rmtree(self._own, ignore_errors=True)
        self._home.clearProperty(self._marks[0])