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
"""

import os
import threading
import time

import xbmcgui

from meters import Meters, box
import scene
from screenbox import BOX as SCREEN_BOX
from scene import MAX_OBJECTS, PANEL_H, PANEL_W, SEATS, logo_width, project, rgb, room_box, room_file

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
LOADING_TURN = ("conditional", "effect=rotate end=-360 center=auto time=2000 loop=true condition=true")
LOADING_GOES = ("hidden", "effect=fade start=100 end=0 time=%d" % round(1000 * LOADING_FADE))
MARGIN = 40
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
# « Vue de face » (scene.FRAME "front"): in a window the title, the logo and the channels or objects beside it,
# stands in the upper part of the picture surface, the grey rectangle on the far wall (its panel pixels: about
# 211..429 by 82..175), the two together in its middle (a logo alone, as the Atmos one, too).
FRONT_LOGO = (219, 90, 104, 44)  # left, top, widest and height of the logo's box
FRONT_LINE = 25  # how far down in it the format's name stands
FRONT_GAP = 10
FRONT_LEFT, FRONT_RIGHT = 211, 429  # the picture surface's sides
FRONT_CHAR = 8.5  # about how wide a character of the words is, to put them in the middle with the logo
LEFT, RIGHT, CENTER_X, CENTER_Y = 0, 1, 2, 4  # Kodi's XBFONT_*: the words' middle is known, whatever the font
STAND = 11  # how far below it they stand, as measured on a TV, in 1080p pixels whatever the panel's size
CHAR = 16.5  # 1080p pixels a letter of font13 takes, about, in most skins: to cut a long title in time
WORD_CHAR = 14.8  # the same for the channels' words (digits and dots, e.g. 7.1.4): they are made smaller when the room is
WORD_SHOWN = 13.4  # what they really take a letter, for centring the block (WORD_CHAR is to be safe in fitting)
FRONT_SHIFT = 8  # and how far right the logo and the words are put from the picture surface's middle, in the header's units
WORD_ROOM = 0.92  # and the part of the room's width, beside the logo, they may take in the picture surface

# Full screen, in 1080p pixels: the room as big as it fits above the equalizer, in the middle.
FULL_SCALE = 2.56
FULL_AT = (147, -100)  # the panel's corner then
FULL_TITLE = (40, 30)  # where the title is: as a window's at size 100 would have it there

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
        self.stopped = True
        self.wanted.set()
        if self.is_alive() and self is not threading.current_thread():
            self.join(0.5)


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
        self.stopped = True
        with self.panel._work:
            self.panel._work.notify_all()
        if self.is_alive() and self is not threading.current_thread():
            self.join(0.5)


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

class View:
    """How the settings want the room: where, how big, and what goes with it.

    `meters` is None, or {"names", "notches", "peaks", "black", "size"} when the equalizer is shown.
    """

    def __init__(self, corner="bottomright", size=100, opacity=0.9, seat=1.0, seat_kind="armchair",
                 rounded=True, clock=False, black_room=False, meters=None, layout=None, screen=1.0, room=0.0,
                 studio=1.0, edge=False, inside=False, logo_opacity=1.0, channels_opacity=1.0):
        self.corner, self.size, self.opacity, self.seat, self.seat_kind = corner, size, opacity, seat, seat_kind
        self.screen = screen  # how opaque the picture surface on the front wall is, 0 when hidden
        self.room = room  # how opaque the room itself is (« Opacité de la pièce »): at 1, no film through it
        self.studio = studio  # how opaque the room's own lines and grids are (« Opacité du studio »)
        self.logo_opacity, self.channels_opacity = logo_opacity, channels_opacity  # of the format's logo, and of its channels
        self.inside = inside  # the logo and the channels on the picture surface, tilted with it (« Sur l'écran »)
        self.edge = edge  # the room against the screen's side, not its panel's empty edge (« Contre le bord »)
        self.rounded, self.clock, self.black_room = rounded, clock, black_room
        self.meters, self.layout = meters, layout

    @property
    def full(self):
        return self.corner == "full"


class Panel:
    def __init__(self, media_dir, view):
        self.view = view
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
        margin = int(MARGIN * skin)
        if view.full:
            self.scale = FULL_SCALE * skin
            self.left = int(round(FULL_AT[0] * skin))
            self.top = int(round(FULL_AT[1] * skin))
        else:
            self.scale = skin * view.size / 100.0
        width, height = self._px(PANEL_W), self._px(PANEL_H)
        if not view.full:
            blank = 0
            # The room's walls, not the panel's empty edge, stand MARGIN from the screen's side. At the left only
            # when the logo is on the picture surface: in the corner, it would be cut off there.
            on_screen = view.inside or scene.FRAME == "front"
            if view.edge and ("right" in view.corner or on_screen):
                bx, by, bz = room_box()
                xs = [project(sx * bx, sy * by, z)[0] for sx in (-1, 1) for sy in (-1, 1) for z in (0.0, bz)]
                blank = int(max(0.0, (min(xs) if "left" in view.corner else PANEL_W - max(xs)) * self.scale))
            self.left = margin - blank if "left" in view.corner else screen_w - width - margin + blank
            self.top = margin if "top" in view.corner else screen_h - height - margin
        self.width, self.height = width, height
        self.x, self.y = self.left + width // 2, self.top + height // 2

        studio = {} if getattr(view, "studio", 1.0) >= 1.0 else {
            "colorDiffuse": "0x" + argb((max(0.0, view.studio),), WHITE)}
        self.room = self._image(self.left, self.top, width, height, "studio.png", **studio)
        self.screen = None  # the picture surface, over the front wall
        if view.screen > 0.0:
            self.screen = self._image(self.left, self.top, width, height, "screen.png",
                                      colorDiffuse="0x" + argb((view.screen,), WHITE))
        # How much of the film is seen through the window; what is in it stays as it is.
        opacity = view.opacity
        if view.full:
            tint, opacity = ((0, 0, 0), 1.0) if view.black_room else (BACK, opacity)
            self.back = [self._image(0, 0, screen_w, screen_h, "white.png", colorDiffuse="0x" + argb((opacity,), tint))]
        elif view.rounded:
            self.back = [self._image(self.left, self.top, width, height, "panel.png",
                                     colorDiffuse="0x" + argb((opacity,), BACK))]
        else:
            self.back = [self._image(self.left, self.top, width, height, "white.png",
                                     colorDiffuse="0x" + argb((opacity,), BACK))]
        self.back *= opacity > 0.0
        # All the room covers, up to its outer lines, in the background's colour: the film is not seen
        # through it as opaque as it is. Its lines are over it, as they are.
        self.fill = None
        if getattr(view, "room", 0.0) > 0.0:
            self.fill = self._image(self.left, self.top, width, height, "studio_fill.png",
                                    colorDiffuse="0x" + argb((min(1.0, view.room),), BACK))
        # The seat and the head of who is in it, as one: an armchair, a sofa or a radar on the floor.
        self.seat = None
        if view.seat_kind in SEATS and view.seat > 0.0:
            x, y, wide, high = map(self._px, SEATS[view.seat_kind])
            self.seat = self._image(self.left + x, self.top + y, wide, high, "seat_%s.png" % view.seat_kind,
                                    colorDiffuse="0x" + argb((view.seat,), WHITE))
        # The loading sign, over the room's middle: the eye, then its ring.
        self.loading = []
        if all(os.path.exists(self._file(name)) for name in LOADING_FILES):
            across, up, _ = project(0.0, 0.0, 0.5)
            half = LOADING_SIZE / 2.0
            x, y, size = self._px(across - half), self._px(up - LOADING_UP - half), self._px(LOADING_SIZE)
            self.loading = [self._image(self.left + x, self.top + y, size, size, name) for name in LOADING_FILES]
        self._home = xbmcgui.Window(HOME)
        self._revealed_at = None  # when the scene was shown, see _reveal()
        self._revealed_why = ""
        self._header(view)
        self.meters = self._meters(view)

    def _header(self, view):
        """The logo, the words beside it, and the film's title and time."""
        skin = self.skin
        if view.full:  # as a window's at size 100 would have them, in the screen's corner
            left, top, scale = FULL_TITLE[0] * skin, FULL_TITLE[1] * skin, skin
            right = self.screen_w - MARGIN * skin
            start = self.screen_w / 2.0
        else:
            left, top, scale = self.left, self.top, self.scale
            right = self.left + self.width - WORDS_AT * scale
            start = self.left + self.width * 0.42  # after the logo and the number of objects
        px = lambda value: int(round(value * scale))  # noqa: E731
        self._front = not view.full and scene.FRAME == "front"
        self._span, self._char, self._tilt = (FRONT_LEFT, FRONT_RIGHT), FRONT_CHAR, None
        on_screen = SCREEN_BOX.get((scene.ROOM, scene.FRAME, scene.TALL and scene.FRAME in scene.WIDE_FRAMES))
        if not view.full and view.inside and on_screen and not self._front:
            # On the picture surface, as in the front view, as wide as it is there, and tilted as its top edge is.
            self._front = True
            left_, right_, top_, degrees = on_screen
            k = (right_ - left_) / float(FRONT_RIGHT - FRONT_LEFT)
            self._span, self._char = (left_, right_), FRONT_CHAR * k
            logo_box = (left_ + (FRONT_LOGO[0] - FRONT_LEFT) * k, top_ + (FRONT_LOGO[1] - 82) * k,
                        FRONT_LOGO[2] * k, FRONT_LOGO[3] * k)
            line, words_at, gap = FRONT_LINE * k, logo_box[0], FRONT_GAP * k
            title_wide = px(right_) - px(logo_box[0] + logo_box[2] + gap)
            if degrees:  # about the middle of the two together
                self._tilt = (degrees, int(left) + px((left_ + right_) / 2.0), int(top) + px(logo_box[1] + logo_box[3] / 2.0))
        elif self._front:
            logo_box, line, words_at, gap = FRONT_LOGO, FRONT_LINE, FRONT_LOGO[0], FRONT_GAP
            title_wide = px(FRONT_RIGHT) - px(logo_box[0] + logo_box[2] + gap)
        else:
            logo_box, line, words_at, gap = LOGO, LOGO_LINE, WORDS_AT, WORDS_GAP
            title_wide = int(self.width if not view.full else 640 * skin) - px(WORDS_AFTER_LOGO)
        self._box, self._words_at, self._gap = logo_box, words_at, gap
        x, y, wide, high = map(px, logo_box)
        self.logo = xbmcgui.ControlImage(int(left) + x, int(top) + y, wide, high, "")
        self._logo_top = int(top) + y
        middle = top + px(logo_box[1] + line) - STAND * skin
        label_high = max(high, px(34)) if self._front else high  # a line of font13 is taller than a small logo
        self._words_top = int(round(middle - label_high / 2))
        self._words_left, self._px_header = int(left), px
        self._title_wide, self._label_high, self._rot, self._hscale = title_wide, label_high, [], float(scale)
        # how opaque the logo and the channels beside it are: a fade that stays, with whatever turns them
        fade = lambda value: [] if value >= 0.995 else [(  # noqa: E731
            "conditional", "effect=fade start=%d end=%d time=0 condition=true" % (
                round(max(0.0, value) * 100), round(max(0.0, value) * 100)))]
        self._fade_logo = fade(getattr(view, "logo_opacity", 1.0))
        self._fade_words = fade(getattr(view, "channels_opacity", 1.0))
        self.title = xbmcgui.ControlLabel(
            int(left) + px(words_at), self._words_top, title_wide, label_high, "", alignment=CENTER_Y,
        )
        self.titled = ("", "")  # the logo and the words
        self.clock = None
        if view.clock:
            self._clock_width = int(right - start)
            self.clock = xbmcgui.ControlLabel(int(start), self._words_top, self._clock_width, label_high, "",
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
        if not view.meters or not layout or not layout.meters():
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

    def _add(self, under=(), over=()):
        """What to put on the screen, with these below the seat and those above it. It is added a part
        at a time, see prepare(). What is not to be seen at first is made so (CLEAR, no words):
        any call before a control is added waits for Kodi, long."""
        controls = [self._stop_control, *self.back] + [self.fill] * bool(self.fill) + [self.room]
        controls += [self.screen] * bool(self.screen)
        controls += self.loading  # with the first: it is there while the rest is added
        controls += list(under) + [self.seat] * bool(self.seat)
        controls += list(over)
        if self.meters:
            controls += self.meters.controls
        controls += [self.logo, self.title] + [self.clock] * bool(self.clock)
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
        self._home.clearProperty(SHOWN)  # nothing shown yet: the loading sign is

    def _reveal(self, tokens, why, since=None):
        """Show the scene: the loading sign goes and all that is in it comes, in one frame (one window
        property, which needs no opening). `since`: when it was asked for, the opening by default."""
        self._revealed_at = time.monotonic()
        self._revealed_why += "%s%.2f s (%s)" % (", then " if self._revealed_why else "",
                                                 self._revealed_at - (self._opened if since is None else since), why)
        self._home.setProperty(SHOWN, GO + tokens)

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
        if (logo, words) == self.titled:
            return
        calls = []
        # The words are drawn in a font of the skin's, the same at every size of the room: when the room is small they
        # are made smaller (zoomed about where they begin) to be seen whole, and the block they make with the logo
        # is as wide as they are then.
        letters = len(words) * WORD_CHAR * self.skin
        path = logo and self._file("logo_%s.png" % logo)
        wide = logo_width(path, self._box[3]) if logo else 0
        if self._front and logo:
            room = self._px_header(self._span[1] - self._span[0] - wide - self._gap) * WORD_ROOM
        else:
            room = self._title_wide
        # as the logo is: smaller with a smaller room (the size's percent), and not beyond what the room has
        fit = max(0.4, min(1.0, self._hscale, room / letters)) if letters else 1.0
        words_wide = len(words) * WORD_SHOWN * self.skin * fit / self._hscale  # in the header's own units
        at = self._words_at
        if logo:  # as wide as it is, the words right after it
            at = self._box[0]
            if self._front:  # the logo and the words after it, together in the picture surface's middle
                block = wide + (self._gap + words_wide if words else 0)
                at = (self._span[0] + self._span[1] - block) / 2 + FRONT_SHIFT
            at_words = at + wide + self._gap
        else:
            at_words = self._words_at
        if logo != self.titled[0] or self._front and words != self.titled[1]:
            if logo:
                calls.append((self.logo.setWidth, max(1, self._px_header(wide))))
                calls += [(self._put_logo, at)] * self._front
                calls.append((self._put_words, at_words))
            else:
                calls.append((self._put_words, self._words_at))
            calls.append((self._show_logo, path))
        elif words != self.titled[1] and logo and self._front:
            calls.append((self._put_words, at_words))
        self.titled = (logo, words)
        if self._tilt:  # once: both turn about the same point
            calls.append((self._tilt_both, self._tilt))
            self._tilt = None
        left = self._words_left + self._px_header(at_words)
        calls.append((self._fit_title, (fit, left, int(self._words_top + self._label_high / 2 + STAND * self.skin), int(letters * 1.2) + 8)))  # about the logo's line
        self._later(calls + [(self.title.setLabel, words)])

    def _fit_title(self, fit):
        fit, x, y, wide = fit
        self.title.setWidth(max(self._title_wide, wide))  # not cut short before it is made smaller
        zoom = []
        if fit < 0.995:
            zoom = [("conditional", "effect=zoom start=%d end=%d center=%d,%d time=0 condition=true"
                     % (round(fit * 100), round(fit * 100), x, y))]
        self.title.setAnimations(self._rot + zoom + self._fade_words)
        if self._fade_logo or self._rot:  # the logo's too, now that it is in the window
            self.logo.setAnimations(self._rot + self._fade_logo)

    def _tilt_both(self, turn):
        degrees, x, y = turn
        # On the TV the other way turns the edge's way: the picture's top edge goes down toward the right, so its angle is
        # negative here.
        animation = [("conditional", "effect=rotate start=%g end=%g center=%d,%d time=0 condition=true"
                      % (-degrees, -degrees, x, y))]
        self._rot = animation
        self.logo.setAnimations(animation + self._fade_logo)
        self.title.setAnimations(animation + self._fade_words)

    def _put_logo(self, x):
        self.logo.setPosition(self._words_left + self._px_header(x), self._logo_top)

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

    def close(self):
        self._doorstop.stop()
        for sender in self._senders:
            sender.stop()
        if self.meters:
            self.meters.close()
        try:
            if self.controls:
                self.window.removeControls(self.controls)
        except RuntimeError:
            pass  # the skin was reloaded and took them with it
        self.controls = []
        self._home.clearProperty(SHOWN)