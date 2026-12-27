"""The room: how a point in it lands on the panel, and what is in it now.

No Kodi import here, so the tests and the texture generator share this exact
projection with the add-on.

Engine coordinates: x -1 left .. 1 right, y -1 back .. 1 front, z 0 ear .. 1 top.
"""

import bisect
import collections
import functools
import itertools
import math
import os

import dome
from path import Path

# The panel's own size, in pixels of a 1920x1080 skin. studio.png is drawn for it.
PANEL_W, PANEL_H = 640, 400
SEAT = (264, 140, 180, 160)  # left, top, width, height of what the seat's pictures show of it
MAX_OBJECTS = 24

SILENT_DB = -70.0
STALE = 0.35  # seconds after which a level not followed by another is over
HELD = 1.5  # and one that is followed by another: decoded in haste, they may be as far apart as that
BLOCK = 0.012  # seconds of sound the engine decodes at a time: a level's last ones begin at the time it is told for
FIRST = 0.6  # seconds of sound the very first level may stand for
HAIR = 0.35  # seconds after the moment asked for in which the first sound may be
FORGOTTEN = 1.5  # seconds after which a level has fallen far below any that counts (FALL)
WEIGHED = 0.9  # and of how loud the speakers were
FALL = 120.0  # dB a second at which a level that stopped sounding fades
FAINT = 0.27  # how opaque the faintest object is
BLINK = 0.3  # seconds of silence between two sounds in which an object stays, at its faintest
LOOK = 1 / 24.0  # seconds between two looks for such a silence
PAST = 1.2  # seconds for which it is remembered where an object was
STILL, MOVING = 0.08, 0.16  # how far one goes within a second to be at rest, or on its way

# How a speaker shows how loud it is: the louder, the more opaque, all the
# way up, from a dark green to a bright one, then to yellow and red. The two
# greens are far apart, with little in between. (dB, opacity, colour)
DARK, GREEN, YELLOW, RED = (44, 140, 72), (120, 255, 110), (255, 214, 60), (255, 64, 48)
LOUDNESS_MADE = (
    (SILENT_DB, 0.15, DARK), (-44.0, 0.42, DARK), (-32.0, 0.82, GREEN),
    (-18.0, 0.92, YELLOW), (-6.0, 1.0, RED),
)
LOUDNESS = list(LOUDNESS_MADE)  # or one's own colours: set_speaker_colours()


def set_speaker_colours(stops):
    """The speakers' (dB, opacity, colour) stops, as colours.loudness() makes them."""
    LOUDNESS[:] = [tuple(each) for each in stops] or LOUDNESS_MADE
# The engine has the fixed channels on a circle around the listener, in a room
# of its own proportions: how far the front one is there, where the side is 1.
CIRCLE = 0.5
# These stand in the corners, as Atmos has them, and not 30 degrees off the middle.
CORNERS = {
    "L": (-1.0, 1.0, 0.0), "R": (1.0, 1.0, 0.0),
    "Lb": (-1.0, -1.0, 0.0), "Rb": (1.0, -1.0, 0.0),
}

# Where Atmos has its fixed channels: the seven around the listener, then those of
# the ceiling. It sends them as objects, see channels.py.
SPOTS = [(x, y, 0.0) for x in (-1.0, 1.0) for y in (-1.0, 0.0, 1.0)] + [(0.0, 1.0, 0.0)]
SPOTS += [(x, y, 1.0) for x in (-1.0, 1.0) for y in (-1.0, 0.0, 1.0)]
# The speakers of a 7.1.4 room are the cubes, whatever the film's format: each
# shows all it has to play, channels and objects. They come after the objects.
SPEAKERS = [spot for spot in SPOTS if spot[1] or not spot[2]]
BASS = ("LFE", "LFE2")
SUBWOOFER = (0.5, 1.0, 0.0)  # a place of its own, between the centre and the right
SPEAKERS.append(SUBWOOFER)
THINGS = MAX_OBJECTS + len(SPEAKERS)
# Its index among them. As large as the cubes, it is a dark box that stays, and its round
# driver lights up as loud as the bass is, and with it a wave on the floor, in the same picture.
SUB = THINGS - 1
# To Atmos, those of the ceiling are in its corners. In a studio they hang closer, 45
# degrees up from the listener, in the same directions as those at ear height. What is
# shown is the latter: the higher a sound is, the closer. So one that Atmos has in
# a corner of the ceiling is at the speaker that plays it.
OVERHEAD = 0.6
# A speaker is a cube, of glass or solid, as big either way: half its edge, where half the room's
# width is 1, the size of the balls that go with it, in 1080p pixels at the room's centre, and its
# pictures. Glass has two, what is behind a ball inside it and what is in front.
CUBES = {"glass": (0.075, 31, ("behind", "glass")), "solid": (0.075, 34, ("solid",))}
# A ball as the classic view draws it, also in the fog: its picture is BALL wide in 1080p pixels as
# created, zoomed to what it needs; BALL_EDGE of that, from its centre, is the ball, the rest is glow.
BALL, BALL_EDGE = 34, 0.34
EAR = 0.02  # up to that height it is on the floor, with no line to it
STEM_LIGHT, SHADOW_LIGHT = 0.31, 0.56  # how opaque its line to the floor is, and its shadow there
# « Pieds des enceintes » (the setting speaker_stands, its values in this order): in the high room, a stand
# under each speaker at ear height: "dark", a thin round bar, opaque (stand.png), STAND_WIDTH of the width of the
# shadow one up high has; "light", as the line below one up high; or "none". It stands on a flat round base
# (base_<speaker>.png, tools/make_bases.py).
STANDS = ("dark", "light", "none")
STAND_WIDTH = 0.16
STAND_EDGE, STAND_MIDDLE = (34, 37, 44), (86, 93, 108)  # the bar's greys: at its sides, and in its middle
# The base: how far it goes from its middle and how thick it is, in the room's units, less all that a wall leaves no
# place for: half round against one, a quarter in a corner; its rim's grey, for each kind of stand (its top and its side are
# darker: tools/make_bases.py); and how many panel pixels wide its picture is at the room's centre, half as high.
BASE_ROUND, BASE_THICK = 0.062, 0.012
BASE_RIM = {"dark": (104, 112, 130), "light": (150, 156, 165)}
BASE_PICTURE = 26
# The line below what is in a wall stands beside that wall, inside the room: so far from it, in the room's units, is
# its middle at least; and that of a dark stand (foot()).
LINE_IN, STAND_IN = 0.014, 0.0175
BESIDE = 1.0 - BASE_ROUND  # no further than that from the middle, each way, a thing is near no wall and no stand: foot() is right below it
# « Enceintes au repos » shown (the setting speakers_always): what a cube is while nothing is heard of it, below
# its own colour once something is: its grey, and how opaque, of glass or solid. Of glass, only its front (glass_), an
# empty cube whose back is filled by the sound: its colours stay as they are. A subwoofer's box is as ever, unlit; of glass,
# with its edges in that grey too, REST_EDGES opaque.
REST = {"glass": ((158, 166, 180), 0.85), "solid": ((96, 102, 114), 1.0)}
REST_EDGES = 0.55
# As no speaker moves, each has pictures of its own, drawn as seen from here: that many
# panel pixels wide at the room's centre, the middle of the cube in the middle.
CUBE_PICTURE = 44
DRIVER_PICTURE = 132  # that of the subwoofer's driver: its wave is wider than the box
SPILL = 0.012  # of an object's power: a speaker that gets less is left out of it
MOMENT = 0.04  # seconds between two looks at how loud the speakers are
EXACT = 0.03  # at most that far from a place, to be right there
NEAR = 0.25  # an eighth of the room: one that has a place may be moved that much
STAYS = 0.4  # seconds it has to stay there to take it
CHECK = 0.25  # seconds between two looks at who is where, if nobody moves
HIGH = 0.2  # up from there on, a fixed channel is one of the ceiling's: some 12 degrees

# Room proportions, camera and framing: those of the classic room; use_room() sets those of another.
_DEPTH, _HEIGHT = 1.25, 0.95
_YAW, _PITCH, _DISTANCE = -0.25, 0.34, 6.0
_LOOK_Z = 0.30
# Chosen for these angles so that the whole room fits under the title.
_FOCAL, _CENTRE_X, _CENTRE_Y = 1060.0, 354.0, 211.0
_FOCAL_MADE = _FOCAL  # the pictures' sizes are for it: each is zoomed by project()'s scale
_BASE = None  # the height of the middle of what is at ear height; None: half a cube, on the floor
FLOATING = False  # what is at ear height is up in the air (the high room): each object has its line
ROOM = "classic"

# ---- « Position » (the setting room_frame, its values in the order of FRAMES): where the walls
# and the ceiling drawn are, and from where the room is seen.
#   tight  « Dans les murs »: the walls through the speakers' middles, as the room was first drawn: those on
#          the walls are half outside it; seen from beyond the right wall. The first, as at first.
#   wide   « Contre les murs »: the walls half a cube and ROOM_CLEAR beyond the places the speakers may have: every speaker and
#          subwoofer on the floor or at ear height stands inside the room, against a wall or in a corner, and
#          no line of the room goes through one. The ceiling is where it is in "tight": those on it have it
#          through their middle as before, those up on a wall their top, so that all are at the top. A pair on
#          the front or rear wall's top edge (« Height alignée », INLINE) would stand out above that edge: with
#          one, the room is "tall" (room_tall()), its ceiling as far above them as the walls are beyond those
#          against them, all inside. Seen from within the side walls (_CAMERAS), so that a speaker against the
#          right wall is seen against it, as one against the left wall is; framed in the same place under the
#          title (_framed()), tall or not: only the room's lines and fill differ (_TALL_FOLDERS).
#   raised « Dans la pièce »: the walls as in "wide", the ceiling as far above the speakers' places: all inside,
#          those up high under it, all as high: those on a wall too (stood()). Seen as "tight" is, the room a little smaller about a point of the panel:
#          the same pictures of the speakers, the subwoofers and the seats, smaller (as 0.27.0 drew "wide").
# The speakers, and the objects that go to them, are at the same places of the room in each, but for that.
FRAMES = ("tight", "wide", "raised")
FRAME = "tight"
ROOM_CLEAR = 0.01  # in "wide" and "raised", between such a speaker and the wall, in the room's units
_MARGINS = {"tight": 0.0, "wide": CUBES["glass"][0] + ROOM_CLEAR, "raised": CUBES["glass"][0] + ROOM_CLEAR}
_ROOM_MARGIN = 0.0  # that of the frame drawn
TALL = False  # the room drawn is "tall" (in "wide" only: use_room(), room_tall())
_RAISE = 0.0  # how far above the ceiling's place (z = 1) that of the room drawn is, in the room's units
# Yaw, pitch and distance of the camera in each frame. In "wide", the eye is in front of the room within its
# side walls (about 0.84 to the right of its middle, the walls at 1.085).
_CAMERAS = {"tight": (_YAW, _PITCH, _DISTANCE), "wide": (-0.13, _PITCH, _DISTANCE), "raised": (_YAW, _PITCH, _DISTANCE)}
# Panel pixels, top and bottom, of the room's outline in "tight": "wide" fits its own in the same, with the
# middle of its width where "tight" has it.
_BAND = (55.129, 383.569)

# ---- « Vue » (the setting room_view, its values in the order of VIEWS): where the room is seen from.
#   default  each frame's own camera (_CAMERAS), a little from the side.
#   front    from the back of the room, straight on.
#   top      from above, the front of the room at the top. The only one with a true perspective (_plain()):
#            with the depth taken at the floor, as in the others, the ceiling would hide it.
#   side     from beyond the right wall, the front of the room on the right.
# The page has views of its own: this one is the TV's alone.
VIEWS = ("default", "front", "top", "side")
VIEW = "default"
_VIEW_CAMERAS = {"front": (0.0, _PITCH, _DISTANCE), "top": (0.0, math.pi / 2, _DISTANCE), "side": (-math.pi / 2, 0.12, _DISTANCE)}
_WIDEST = 588.0  # panel pixels: the room is no wider, seen from the side: its nearest speakers are in the window


def _plain(pitch):
    """How much of its height above the floor counts in how near a thing is: none (project()), but seen from above."""
    return 1.0 if pitch > 1.0 else 0.0


_LENS = 0.0  # that of the room drawn


def _seen(x, y, z, camera):
    """project()'s (right / depth, up / depth) of a point in the room's units (y and z not scaled)."""
    yaw, pitch, distance = camera
    right = x * math.cos(yaw) - y * math.sin(yaw)
    ahead = x * math.sin(yaw) + y * math.cos(yaw)
    depth = distance + ahead * math.cos(pitch) + (_LOOK_Z - _plain(pitch) * z) * math.sin(pitch)
    return right / depth, (ahead * math.sin(pitch) + (z - _LOOK_Z) * math.cos(pitch)) / depth


def _framed(height, margin, camera, middle):
    """(focal length, centre's height, centre's x) with which a room that high, its walls `margin` beyond the
    speakers' places, seen from `camera`, fits in _BAND, the middle of its width at the panel's x `middle`."""
    seen = [_seen(x, y, z, camera) for x in (-1.0 - margin, 1.0 + margin) for y in (-_DEPTH - margin, _DEPTH + margin)
            for z in (0.0, height)]
    across, up = [right for right, _ in seen], [high for _, high in seen]
    focal = (_BAND[1] - _BAND[0]) / (max(up) - min(up))
    if focal * (max(across) - min(across)) > _WIDEST:  # seen from the side: as wide as fits, in the middle of _BAND
        focal = _WIDEST / (max(across) - min(across))
        return focal, (sum(_BAND) + focal * (max(up) + min(up))) / 2.0, middle - focal * (min(across) + max(across)) / 2.0
    return focal, _BAND[0] + focal * max(up), middle - focal * (min(across) + max(across)) / 2.0


def _middle(focal, centre_x, height):
    """The panel's x of the middle of the width of a room that high in "tight"."""
    across = [_seen(x, y, z, _CAMERAS["tight"])[0] for x in (-1.0, 1.0) for y in (-_DEPTH, _DEPTH) for z in (0.0, height)]
    return centre_x + focal * (min(across) + max(across)) / 2.0

# ---- The listener's own room: which speakers there are, and where (resources/lib/layoutwindow.py).
# A speaker on a wall up high has the top of its cube at the ceiling.
_LIFT = CUBES["glass"][0] / _HEIGHT
WALL_TOP = (1.0 - 2.0 * _LIFT) / (1.0 - _LIFT)
_TOP = WALL_TOP  # how high it is in the room drawn: at the ceiling's place where the ceiling is above it (use_room())
# Where each may stand, as the room shows it: x, y, z as project() takes them, after in_studio().
PLACES = {
    "L": (-1.0, 1.0, 0.0), "C": (0.0, 1.0, 0.0), "R": (1.0, 1.0, 0.0),
    "Lw": (-1.0, 0.5, 0.0), "Rw": (1.0, 0.5, 0.0),  # wides, between the front and the sides
    "Ls": (-1.0, 0.0, 0.0), "Rs": (1.0, 0.0, 0.0),
    # Or a little behind the listener (« Surrounds »: « En retrait »), at 110 degrees from the centre instead
    # of 90: within Dolby's 90 to 110 and the ITU's 100 to 120 (BS.775).
    "Lsb": (-1.0, -0.2912, 0.0), "Rsb": (1.0, -0.2912, 0.0),
    "Lrs": (-1.0, -1.0, 0.0), "Rrs": (1.0, -1.0, 0.0),
    "Cs": (0.0, -1.0, 0.0),  # the one behind the listener, in the middle of the rear wall (6.1)
    # On the ceiling, as Dolby has them: in front of the listener, above, behind.
    "Ltf": (-OVERHEAD, OVERHEAD, 1.0), "Rtf": (OVERHEAD, OVERHEAD, 1.0),
    "Ltm": (-OVERHEAD, 0.0, 1.0), "Rtm": (OVERHEAD, 0.0, 1.0),
    "Ltr": (-OVERHEAD, -OVERHEAD, 1.0), "Rtr": (OVERHEAD, -OVERHEAD, 1.0),
    # On a wall, right above the speaker below, at the top.
    "Lfh": (-1.0, 1.0, WALL_TOP), "Rfh": (1.0, 1.0, WALL_TOP),
    "Lmh": (-1.0, 0.0, WALL_TOP), "Rmh": (1.0, 0.0, WALL_TOP),
    "Lrh": (-1.0, -1.0, WALL_TOP), "Rrh": (1.0, -1.0, WALL_TOP),
    # Or, in front and behind, on the wall's top edge in line with the Top pair of the middle: all six
    # in two straight lines, at the same height.
    "Lfi": (-OVERHEAD, 1.0, 1.0), "Rfi": (OVERHEAD, 1.0, 1.0),
    "Lri": (-OVERHEAD, -1.0, 1.0), "Rri": (OVERHEAD, -1.0, 1.0),
    # Or on the same line, against the wall, as high as the others on a wall: the cube's top at the ceiling.
    "Lfn": (-OVERHEAD, 1.0, WALL_TOP), "Rfn": (OVERHEAD, 1.0, WALL_TOP),
    "Lrn": (-OVERHEAD, -1.0, WALL_TOP), "Rrn": (OVERHEAD, -1.0, WALL_TOP),
    # Subwoofers: on the speakers' line, halfway between two neighbours; half of the box is in the wall.
    "Sfl": (-0.5, 1.0, 0.0), "Sfr": (0.5, 1.0, 0.0), "Srm": (0.0, -1.0, 0.0),
    "Srl": (-0.5, -1.0, 0.0), "Srr": (0.5, -1.0, 0.0),
}
# As a receiver has them: 1 is the centre alone, 4 the 5 without the centre, 6 the 5 with one behind.
# Each is kept in the settings by its key; 4 has two: the surrounds at the sides, or in the rear corners.
FOUR_CORNERS = 40  # the key of 4 in the four corners (a key, not a number of speakers)
FLOORS = {
    1: ("C",), 2: ("L", "R"), 3: ("L", "C", "R"), 4: ("L", "R", "Ls", "Rs"), FOUR_CORNERS: ("L", "R", "Lrs", "Rrs"),
    5: ("L", "C", "R", "Ls", "Rs"), 6: ("L", "C", "R", "Ls", "Rs", "Cs"), 7: ("L", "C", "R", "Ls", "Rs", "Lrs", "Rrs"),
    9: ("L", "C", "R", "Lw", "Rw", "Ls", "Rs", "Lrs", "Rrs"),
}
FLOOR_ORDER = (1, 2, 3, 4, FOUR_CORNERS, 5, 6, 7, 9)  # as a choice goes round them
BEHIND = {"Ls": "Lsb", "Rs": "Rsb"}  # the speakers at the sides that may stand a little behind instead
SPOTS_UP = ("front", "middle", "rear")  # where a pair up high may be, front to back
KINDS_UP = ("top", "height")  # on the ceiling, or on a wall
INLINE = ("Lfi", "Rfi", "Lri", "Rri")  # on a wall too, in line with the Top pair of the middle
INNER = ("Lfn", "Rfn", "Lrn", "Rrn")  # the same line, against the wall under the ceiling
PAIR_KINDS = ("top", "height", "inline", "inner")  # of a pair up high, as the settings keep it
PAIRS = {
    ("front", "top"): ("Ltf", "Rtf"), ("middle", "top"): ("Ltm", "Rtm"), ("rear", "top"): ("Ltr", "Rtr"),
    ("front", "height"): ("Lfh", "Rfh"), ("middle", "height"): ("Lmh", "Rmh"), ("rear", "height"): ("Lrh", "Rrh"),
    ("front", "inline"): ("Lfi", "Rfi"), ("rear", "inline"): ("Lri", "Rri"),
    ("front", "inner"): ("Lfn", "Rfn"), ("rear", "inner"): ("Lrn", "Rrn"),
}
SUBWOOFERS = {0: (), 1: ("Sfr",), 2: ("Sfl", "Sfr"), 3: ("Sfl", "Sfr", "Srm"), 4: ("Sfl", "Sfr", "Srl", "Srr")}
# The pairs up high a number of them has at first, as Dolby advises them.
FIRST_PAIRS = {0: (), 1: (("middle", "top"),), 2: (("front", "top"), ("rear", "top")),
               3: (("front", "top"), ("middle", "top"), ("rear", "top"))}
# As the meters name them: a pair in front up on a wall is the front Height, where it stands on it, and the
# surrounds are the surrounds, a little behind or not.
SAID = {"Lsb": "Ls", "Rsb": "Rs",
        "Lfi": "Lfh", "Rfi": "Rfh", "Lri": "Lrh", "Rri": "Rrh", "Lfn": "Lfh", "Rfn": "Rfh", "Lrn": "Lrh", "Rrn": "Rrh"}
SEAT_KINDS = ("armchair", "sofa", "radar", "none")
# Of each seat, what its picture shows of it in the panel: left, top, width, height.
SEATS = {"armchair": SEAT, "sofa": (188, 112, 336, 196), "radar": (250, 221, 208, 85)}
# A seat that wide hides what is below a speaker in front of the listener: that is drawn before it.
SEAT_HIDES = {"sofa": 0.3}  # from that y on, toward the screen

# ---- The room as it is drawn: the setting "room" (« Hauteur »).
#   classic    the speakers at ear height stand on the floor; the listener's head is well above them.
#   listening  the same room, the listener lowered until the head is at the floor, the speakers' level: the
#              seat sinks under it.
#   high       a taller room: the speakers at ear height are up in the air, at the head's height, as far
#              below the ceiling as in the others; the subwoofers stay on the floor, as everywhere.
# The pictures that differ from the classic room's are in a folder of the room's name (room_file()).
ROOMS = ("classic", "listening", "high")
HEAD = 1.10 * 0.370  # the middle of the head of the seats (tools/chairs.py), in the room's units
SINK = HEAD - CUBES["glass"][0]  # how far the seat of "listening" is lowered: its head at the cubes' middle
_GAP = _HEIGHT - CUBES["glass"][0]  # from the middle of a cube at ear height to the ceiling: kept
# Its height, focal length, centre's height (as large as fits in the same place), _BASE and centre's x; in
# each frame (FRAMES), "wide" worked out from "tight" (_framed()).
_ROOM_SHAPES = {
    ("classic", "tight"): (_HEIGHT, _FOCAL, _CENTRE_Y, None, _CENTRE_X),
    ("listening", "tight"): (_HEIGHT, _FOCAL, _CENTRE_Y, None, _CENTRE_X),
    ("high", "tight"): (HEAD + _GAP, 933.81, 231.54, HEAD / (HEAD + _GAP), _CENTRE_X),
}
# A "tall" room (room_tall()) is framed the same way, its ceiling higher: the room in "wide" a little smaller,
# from the same camera. Each speaker's, subwoofer's and seat's picture is the same, only smaller (project()'s
# scale, _ROOM_SEATS); the room's lines, fill, picture surface and heat maps are its own (_TALL_FOLDERS).
_TALL_SHAPES = {}
for _name in ROOMS:
    _height, _focal, _, _base, _centre_x = _ROOM_SHAPES[_name, "tight"]
    _middle_x = _middle(_focal, _centre_x, _height)
    _focal, _centre_y, _centre_x = _framed(_height, _MARGINS["wide"], _CAMERAS["wide"], _middle_x)
    _ROOM_SHAPES[_name, "wide"] = (_height, _focal, _centre_y, _base, _centre_x)
    _focal, _centre_y, _centre_x = _framed(_height + _MARGINS["wide"], _MARGINS["wide"], _CAMERAS["wide"], _middle_x)
    _TALL_SHAPES[_name] = (_height, _focal, _centre_y, _base, _centre_x)
    # "raised": seen as in "tight", the middle of the panel where it is there (no other x for its centre)
    _focal, _centre_y, _ = _framed(_height + _MARGINS["raised"], _MARGINS["raised"], _CAMERAS["raised"], _middle_x)
    _ROOM_SHAPES[_name, "raised"] = (_height, _focal, _centre_y, _base, _ROOM_SHAPES[_name, "tight"][4])
_CLASSIC_HEIGHT = _HEIGHT
# In the other views (VIEWS): each room framed the same way, "raised" standing for the "tall" one too (the same
# walls and ceiling, seen from the same place).
_VIEW_SHAPES = {}
for _view, _camera in _VIEW_CAMERAS.items():
    for _name in ROOMS:
        _height, _, _, _base, _ = _ROOM_SHAPES[_name, "tight"]
        for _frame in FRAMES:
            _over = _MARGINS[_frame] if _frame == "raised" else 0.0
            _focal, _centre_y, _centre_x = _framed(_height + _over, _MARGINS[_frame], _camera, PANEL_W / 2.0)
            _VIEW_SHAPES[_view, _name, _frame] = (_height, _focal, _centre_y, _base, _centre_x)

# What each seat's picture shows of the panel, in each room (SEATS: the room's) and frame; in "wide", as
# tools/frame_seats.py finds them (the pictures are drawn as seen from its camera, tools/seats.py).
_ROOM_SEATS = {
    ("classic", "tight"): dict(SEATS),
    ("listening", "tight"): dict(SEATS, armchair=(276, 222, 148, 84), sofa=(236, 220, 230, 82)),
    ("high", "tight"): {"armchair": (274, 168, 160, 144), "sofa": (208, 144, 296, 172), "radar": (262, 240, 184, 76)},
    ("classic", "wide"): {"armchair": (276, 190, 149, 98), "sofa": (235, 190, 231, 100), "radar": (308, 242, 87, 36)},
    ("listening", "wide"): {"armchair": (285, 231, 131, 64), "sofa": (243, 230, 214, 67), "radar": (308, 242, 87, 36)},
    ("high", "wide"): {"armchair": (285, 212, 132, 87), "sofa": (249, 212, 204, 89), "radar": (313, 259, 78, 32)},
}


def _smaller(boxes, shape, other):
    """Boxes of the panel in a room (shape: its _ROOM_SHAPES) where another seen from the same camera, smaller
    (other: its), has them."""
    k = other[1] / shape[1]
    return {kind: (round(other[4] + k * (x - shape[4]), 3), round(other[2] + k * (y - shape[2]), 3), round(k * w, 3),
                   round(k * h, 3)) for kind, (x, y, w, h) in boxes.items()}


_TALL_SEATS = {name: _smaller(_ROOM_SEATS[name, "wide"], _ROOM_SHAPES[name, "wide"], _TALL_SHAPES[name]) for name in ROOMS}
for _name in ROOMS:
    _ROOM_SEATS[_name, "raised"] = _smaller(_ROOM_SEATS[_name, "tight"], _ROOM_SHAPES[_name, "tight"],
                                            _ROOM_SHAPES[_name, "raised"])
# Where the pictures of each room in each frame are that differ from the classic room's in "tight", in the
# order they are looked for (room_file()). In "wide", all those drawn as seen from its camera (the room's
# lines, its picture surface, the speakers, the subwoofers, the seats and the heat maps) in a folder of their
# own: the listening room's seats in theirs, the rest as in the classic room's.
_FOLDERS = {
    ("classic", "tight"): (), ("listening", "tight"): ("listening",), ("high", "tight"): ("high",),
    ("classic", "wide"): ("wide",), ("listening", "wide"): ("listening_wide", "wide"), ("high", "wide"): ("high_wide",),
    # "raised": its room's lines, picture surface and heat maps; the rest is "tight"'s, smaller
    ("classic", "raised"): ("raised",), ("listening", "raised"): ("raised", "listening"),
    ("high", "raised"): ("high_raised", "high"),
}
# A "tall" room's own pictures, looked for first: its lines, its fill, its picture surface, the ceiling of the
# speaker layout window and the heat maps (tools/make_media.py, make_window_media.py, make_heat.py,
# make_fog.py); the rest is that of the room in "wide", made smaller (_TALL_SHAPES).
_TALL_FOLDERS = {"classic": "wide_tall", "listening": "wide_tall", "high": "high_wide_tall"}
# The seats in the other views, in the classic and the listening room in "tight" (tools/frame_seats.py); elsewhere
# the same pictures, larger or smaller.
_VIEW_SEATS = {
    ("front", "classic"): dict(armchair=(240, 196, 160, 105), sofa=(194, 196, 252, 105), radar=(272, 254, 96, 39)),
    ("front", "listening"): dict(armchair=(250, 242, 140, 68), sofa=(204, 242, 232, 68), radar=(272, 254, 96, 39)),
    ("top", "classic"): dict(armchair=(273, 160, 94, 100), sofa=(247, 160, 146, 100), radar=(291, 190, 58, 58)),
    ("top", "listening"): dict(armchair=(279, 171, 82, 103), sofa=(252, 171, 136, 103), radar=(291, 190, 58, 58)),
    ("side", "classic"): dict(armchair=(247, 202, 178, 108), sofa=(244, 202, 185, 117), radar=(271, 283, 98, 21)),
    ("side", "listening"): dict(armchair=(225, 267, 180, 59), sofa=(221, 267, 188, 69), radar=(271, 283, 98, 21)),
}
for (_view, _name), _boxes in list(_VIEW_SEATS.items()):
    for _frame in FRAMES:
        for _other in ROOMS:
            if _other == _name or _other == "high" and _name == "classic":
                _VIEW_SEATS[_view, _other, _frame] = _smaller(_boxes, _VIEW_SHAPES[_view, _name, "tight"],
                                                              _VIEW_SHAPES[_view, _other, _frame])


def _view_folders(view, name, frame, tall):
    """Where the pictures of the room `name` seen in `view` (not the default one) are looked for, in this order:
    the listening room's seats, sunk; those of its lines, picture surface and fill, in a folder for each height and frame;
    the speakers and the fog, in one for the classic height and one for the high room's; the floor's heat maps, in
    one for the walls through the speakers and one ("_wide") for those beyond them; the seats and the subwoofers, the
    same in all, larger or smaller (tools/make_views.py)."""
    frame = "raised" if tall and frame == "wide" else frame
    high, beyond = "_high" if name == "high" else "", "" if frame == "tight" else "_" + frame
    return tuple(dict.fromkeys(
        [view + "_listening"] * (name == "listening") + [view + high + beyond, view + high]
        + [view + "_wide"] * bool(beyond) + [view]))


_ROOM_FILES = {}  # (media folder, folder of a room): the names of the pictures it has of its own
SEAT_FADE = 0.12  # "listening": how deep under the floor its seat fades out (tools/seats.py, app.js)


def pick_frame(name):
    """The frame `name` (FRAMES), the first for any other."""
    return name if name in FRAMES else FRAMES[0]


def room_tall(pairs):
    """Whether a room with these pairs up high (Layout.pairs: (spot, kind)) is "tall" in "wide": one of them
    on the front or rear wall's top edge (« Height alignée »)."""
    return any(kind == "inline" for _, kind in (pairs or ()))


def pick_view(name):
    """The view `name` (VIEWS), the default one for any other."""
    return name if name in VIEWS else VIEWS[0]


def use_room(name, frame=None, tall=None, view=None):
    """Draw the room `name` (ROOMS) from now on, in the frame `frame` (FRAMES; None: the one drawn now), "tall"
    or not (room_tall(); None: as the room drawn now is; in "wide" only), seen in `view` (VIEWS; None: the one drawn
    now): project(), lifted(), SEATS, room_box(), room_file()."""
    global ROOM, FRAME, _HEIGHT, _FOCAL, _CENTRE_Y, _BASE, FLOATING, _ROOM_MARGIN, _CENTRE_X, _YAW, _PITCH, _DISTANCE
    global TALL, _RAISE, _TOP, VIEW, _LENS
    VIEW = VIEW if view is None else pick_view(view)
    ROOM = name if name in ROOMS else ROOMS[0]
    FRAME = FRAME if frame is None else pick_frame(frame)
    TALL = bool(TALL if tall is None else tall)
    tall = TALL and FRAME == "wide"  # in "wide" only
    _HEIGHT, _FOCAL, _CENTRE_Y, _BASE, _CENTRE_X = _TALL_SHAPES[ROOM] if tall else _ROOM_SHAPES[ROOM, FRAME]
    _YAW, _PITCH, _DISTANCE = _CAMERAS[FRAME]
    if VIEW != "default":
        _HEIGHT, _FOCAL, _CENTRE_Y, _BASE, _CENTRE_X = _VIEW_SHAPES[VIEW, ROOM, "raised" if tall else FRAME]
        _YAW, _PITCH, _DISTANCE = _VIEW_CAMERAS[VIEW]
    _LENS = _plain(_PITCH)
    _ROOM_MARGIN = _MARGINS[FRAME]
    _RAISE = _ROOM_MARGIN if tall or FRAME == "raised" else 0.0
    _TOP = 1.0 if _RAISE else WALL_TOP
    FLOATING = _BASE is not None
    SEATS.clear()
    SEATS.update(_VIEW_SEATS[VIEW, ROOM, "raised" if tall else FRAME] if VIEW != "default" else
                 _TALL_SEATS[ROOM] if tall else _ROOM_SEATS[ROOM, FRAME])


SEAT_AT = 0.05  # how far to the front of the room its middle is


def behind_seat(place, kind):
    """Whether what is below a speaker there is behind the seat `kind` (SEAT_KINDS), and so drawn before it: seen from
    behind, that of a speaker in front of a seat as wide as a sofa; from the side, that of one beyond any seat."""
    if kind not in SEATS or VIEW == "top":
        return False
    return place[0] < 0.0 if VIEW == "side" else place[1] > SEAT_HIDES.get(kind, 9.0)


def beyond_seat(place):
    """Whether what is at that place of the room, wherever it is, is further from the one who looks than the seat."""
    return VIEW != "top" and (place[0] < 0.0 if VIEW == "side" else place[1] > SEAT_AT)


def near_foot():
    """The middle of the edge at a cube's foot on the side one sees, as corner_at() takes it: its line to the floor
    begins there."""
    return (1, 0, -1) if VIEW == "side" else (0, -1, -1)


def stood(place):
    """One of PLACES as the room drawn has it: a speaker on a wall up high is as high as fits under the ceiling. Where
    that is above the speakers' places ("raised", "tall"), it is as high as those on the ceiling."""
    return (place[0], place[1], _TOP) if place[2] == WALL_TOP else place


def room_box():
    """(x, y, z) of a far corner of the room drawn, as project() takes them: its walls at -x and x, -y and y,
    its floor at 0 and its ceiling at z. In "wide", its walls half a cube and ROOM_CLEAR further out than the
    speakers' places; its ceiling where it is in "tight" (1), as far above it as that when "tall"."""
    return 1.0 + _ROOM_MARGIN, 1.0 + _ROOM_MARGIN / _DEPTH, 1.0 + _RAISE / _HEIGHT


def floor_corners():
    """The panel's (x, y) of the corners of the floor drawn, one after the other around it: what lies on it, the shadows,
    ends there."""
    wide, deep, _ = room_box()
    return [project(x, y, 0.0)[:2] for x, y in ((-wide, -deep), (-wide, deep), (wide, deep), (wide, -deep))]


def foot(x, y, bases=(), inside=LINE_IN, up=0.0):
    """The panel's (x, y) of the foot of the line down from what is at (x, y) in the room: right below it, but no nearer to a
    wall than `inside`, so that no side of the line is in the wall or beyond it; `up`: how far above the floor. `bases`:
    where the stands are (bases_of()): above one, the line ends on its base."""
    wide, deep, _ = room_box()
    for base_x, base_y in bases:
        if abs(x - base_x) < BASE_ROUND and abs(y - base_y) * _DEPTH < BASE_ROUND:
            up = BASE_THICK
    wide, deep = wide - inside, deep - inside / _DEPTH
    return project(min(max(x, -wide), wide), min(max(y, -deep), deep), up / _HEIGHT)[:2]


def stand_foot(x, y, kind):
    """The same of a speaker's stand (STANDS): on its base."""
    return foot(x, y, (), STAND_IN if kind == "dark" else LINE_IN, BASE_THICK)


def bases_of(places, kind):
    """[(x, y)] of the stands of that kind (STANDS) the speakers at these places have, in the room drawn."""
    return [place[:2] for place in places if place[2] <= EAR] if FLOATING and kind in ("dark", "light") else []


def base_box(x, y):
    """(left, top, width, height) in the panel of the picture of the base of the stand there."""
    across, floor, near = project(x, y, 0.0)
    wide = BASE_PICTURE * near
    return across - wide / 2.0, floor - 0.285 * wide, wide, wide / 2.0  # a little higher: its top is above the floor


def sides_of(corners):
    """[(a, b, c)] of a flat shape with these corners: a * x + b * y + c is how far inside each of its sides a point is."""
    found, (mx, my) = [], (sum(each) / len(corners) for each in zip(*corners))
    for (x0, y0), (x1, y1) in zip(corners, corners[1:] + corners[:1]):
        long = math.hypot(x1 - x0, y1 - y0)
        a, b = (y0 - y1) / long, (x1 - x0) / long
        c = -(a * x0 + b * y0)
        turn = 1.0 if a * mx + b * my + c > 0.0 else -1.0
        found.append((turn * a, turn * b, turn * c))
    return found


def shadow_file(media, name):
    """The shadow on the floor below the speaker `name`: one of its own, that ends where the floor does, if it is that close
    to a wall (tools/make_shadows.py)."""
    own = "shadow_%s.png" % name
    return own if room_file(media, own) != own or own in _files_of(media, "") else "shadow.png"


SURFACE = (0.72, 0.12, 0.80)  # the picture surface on the front wall: half its width, its foot and its top (tools/make_media.py)


def surface():
    """The middle of the picture surface in the panel: (its x and y, how wide the surface is, how many degrees it goes down
    toward the right); None in the views that show it from its side or from above."""
    if VIEW in ("top", "side"):
        return None
    deep = room_box()[1]
    left, right = ([project(x, deep, z)[:2] for z in SURFACE[1:]] for x in (-SURFACE[0], SURFACE[0]))
    (x0, y0), (x1, y1) = ([sum(each) / 2.0 for each in zip(*side)] for side in (left, right))
    # Not in the middle but higher, above the line the front speakers and their stands make: INSIDE_RAISE of the surface's height
    high = (abs(left[0][1] - left[-1][1]) + abs(right[0][1] - right[-1][1])) / 2.0
    return (x0 + x1) / 2.0, (y0 + y1) / 2.0 - INSIDE_RAISE * high, math.hypot(x1 - x0, y1 - y0), math.degrees(math.atan2(y1 - y0, x1 - x0))


# The format's logo in the middle of it (« Logo »: « Sur l'image »), alone or with the words after it. In parts of
# its width: how high the logo is, the space before the words, and the most both may take.
INSIDE_HIGH, INSIDE_GAP, INSIDE_WIDE = 0.21, 0.045, 0.86
INSIDE_RAISE = 0.2  # how far up from the middle of the surface, in parts of its height
SEEN = {"auro_3d": (34, 64), "dolby_atmos": (19, 106), "dolby_digital": (19, 107), "dolby_digital_plus": (19, 102),
        "dolby_truehd": (19, 107), "dts": (1, 64), "dts_hd_hra": (20, 95), "dts_hd_ma": (20, 97), "dts_x": (9, 84)}
# ^ the first and the last row of each logo_*.png, of its 108, with something drawn
NAME_FOOT = 64  # the row its name ("Dolby", "dts") stands on, in all
WORDS_HIGH = {"auro_3d": 28, "dts": 40, "dts_hd_hra": 34, "dts_hd_ma": 34}  # rows the capitals of the words beside it
WORDS_ROWS = 36  # take, to go with its name, and those beside any other: four fifths of "Dolby"


def logo_heart(logo):
    """How far down in its picture the middle of what a logo shows is, 0 to 1."""
    return sum(SEEN.get(logo, (0, 108))) / 216.0


def logo_words(logo):
    """In parts of the height of a logo's picture: how far down in it its name stands, and how high the capitals of the
    words beside it are to be, to go with it."""
    return NAME_FOOT / 108.0, WORDS_HIGH.get(logo, WORDS_ROWS) / 108.0


def logo_inside(logo, shape):
    """(left, top, width, height) in the panel of the logo alone in the middle of the picture surface, so many times as
    wide as it is high, and how many degrees it goes down toward the right (surface(), which must be seen)."""
    across, up, long, degrees = surface()
    high = min(INSIDE_HIGH, INSIDE_WIDE / shape) * long
    return (across - shape * high / 2.0, up - logo_heart(logo) * high, shape * high, high), degrees


MARGIN = 40  # how far a window is from the picture's sides, in 1080p pixels
EDGE_PAD, EDGE_LEAST = 8, 6  # « Contre le bord »: panel pixels of the window's background beyond all that is in the
# room, and how far from the picture's side it ends at least, in 1080p pixels


def edge_of(corner, scale, skin, sides=None):
    """(how far a window in that corner goes past its margin, how much of its background is left out there), in pixels,
    for the room's outer line to be MARGIN from the picture's side (« Contre le bord »): as far as all that is in the
    room, and a little of the background beyond, stays in the picture. `sides`: another drawing's than the room's."""
    first, last, least, most = sides or room_sides()
    line, outer = (first, least) if "left" in corner else (PANEL_W - last, PANEL_W - most)
    blank, cut = max(0.0, line * scale), max(0.0, (outer - EDGE_PAD) * scale)
    blank -= max(0.0, (blank - cut) - (MARGIN - EDGE_LEAST) * skin)
    return int(round(max(0.0, blank))), int(round(min(cut, max(0.0, blank) + (MARGIN - EDGE_LEAST) * skin)))


def room_sides():
    """The panel's x of the leftmost and the rightmost line of the room drawn, and those of all that is in it: speakers
    in its corners may go beyond its lines."""
    wide, deep, high = room_box()
    half = CUBES["glass"][0]
    lines = [project(x, y, z)[0] for x in (-wide, wide) for y in (-deep, deep) for z in (0.0, high)]
    cubes = [project(x + a * half, y + b * half / _DEPTH, z)[0] for x in (-1, 1) for y in (-1, 1) for z in (0.0, 1.0)
             for a in (-1, 1) for b in (-1, 1)]
    return min(lines), max(lines), min(lines + cubes), max(lines + cubes)


def _folders(name, frame, tall, view=None):
    """Where the pictures of the room `name` in the frame `frame`, "tall" or not, are looked for (_FOLDERS), as seen
    in `view` (None: the one drawn now)."""
    view = VIEW if view is None else pick_view(view)
    if view != "default":
        return _view_folders(view, name, frame, tall)
    folders = _FOLDERS[name, frame]
    return ((_TALL_FOLDERS[name],) + folders) if tall and frame == "wide" else folders


def room_folder(name=None, frame=None, tall=None, view=None):
    """The folder of the media directory the pictures of its own of the room `name` in the frame `frame`,
    "tall" or not (those drawn now for None) go to: "" for the classic room in "tight" (tools/)."""
    folders = _folders(ROOM if name is None else name, FRAME if frame is None else pick_frame(frame),
                       TALL if tall is None else tall, view)
    return folders[0] if folders else ""


def room_told(name=None, frame=None, tall=None):
    """The room drawn, or the room `name` in the frame `frame`, "tall" or not, as the web page is told it
    (app.js). "floor": the height (in the room's units, its width being 2) of the floor the heat maps lie on
    (the room's in each); "under": that of the bottom of the speakers at ear height, where the dots of the
    heat map begin (tools/make_heat.py); "ear": that of the point the fog of each sound goes toward
    (tools/make_fog.py), as far above it as in the classic room. "walls": where its walls and its ceiling are
    drawn, in the same units (room_box()): half its width, half its depth, its height; "frame", which of
    FRAMES; "tall", whether its ceiling is higher (in "wide" only); "camera", the yaw and pitch it is seen
    from in the default view (the page's first one, whatever the TV's: VIEWS)."""
    name = ROOM if name is None else name if name in ROOMS else ROOMS[0]
    frame = FRAME if frame is None else pick_frame(frame)
    height, _, _, base, _ = _ROOM_SHAPES[name, frame]
    cube, margin = CUBES["glass"][0], _MARGINS[frame]
    tall = bool(TALL if tall is None else tall) and frame == "wide"
    under = 0.0 if base is None else base * height - cube
    return {"name": name, "frame": frame, "height": height, "base": base, "floating": base is not None,
            "sink": SINK if name == "listening" else 0.0, "fade": SEAT_FADE, "floor": 0.0,
            "under": round(under, 5), "ear": round(under + 0.34 * _CLASSIC_HEIGHT, 5),
            "walls": [round(1.0 + margin, 5), round(_DEPTH + margin, 5),
                      round(height + (margin if tall or frame == "raised" else 0.0), 5)],
            "tall": tall, "camera": list(_CAMERAS[frame][:2])}


def heat_floor():
    """The height the heat maps of the room drawn lie at (room_told())."""
    return room_told()["floor"]


def fog_ear():
    """The height the fog of the room drawn goes toward (room_told())."""
    return room_told()["ear"]


def _files_of(media, folder):
    """The names of the pictures in that folder of the media directory: looked at once."""
    files = _ROOM_FILES.get((media, folder))
    if files is None:
        try:
            files = frozenset(os.listdir(os.path.join(media, folder)))
        except OSError:
            files = frozenset()
        _ROOM_FILES[(media, folder)] = files
    return files


def room_file(media, name, room=None, frame=None, tall=None, view=None):
    """The picture `name` as the room drawn (or the room `room` in the frame `frame`, "tall" or not, in `view`) has it:
    "<folder>/<name>" if it has its own (_FOLDERS, _TALL_FOLDERS, _view_folders()), else `name`."""
    for folder in _folders(ROOM if room is None else room, FRAME if frame is None else pick_frame(frame),
                           TALL if tall is None else tall, view):
        if name in _files_of(media, folder):
            return folder + "/" + name
    return name


_PNG_SIZES = {}


def png_size(path):
    """A PNG's (width, height), from its header; None if it cannot be read."""
    if path not in _PNG_SIZES:
        size = None
        try:
            with open(path, "rb") as f:
                head = f.read(24)
            if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
                size = int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
        except OSError:
            pass
        _PNG_SIZES[path] = size
    return _PNG_SIZES[path]


def logo_width(path, high):
    """How wide a logo_*.png is when shown `high`: each is as wide as what it shows (108 rows high)."""
    size = png_size(path)
    return high * size[0] / float(size[1]) if size and size[1] else high * 256 / 108.0


class Layout:
    """The speakers of a room, then its subwoofers: names, places as shown, and how sound is shared out."""

    def __init__(self, names):
        self.things = list(names)
        self.names = [name for name in self.things if not name.startswith("S")]  # the speakers
        self.subs = [number for number, name in enumerate(self.things) if name.startswith("S")]
        self.kinds = [_kind(name) for name in self.things]
        # Where in Atmos's room each plays from: a pair up high, at the ceiling whatever its own place; the
        # surrounds at the sides, a little behind or not.
        self.aims = [_aim(name) for name in self.things]
        self._shares = {}
        self._drawn = {}  # by _TOP: places, _ceiling(), peak
        # Who plays the bass, and how much of it: each subwoofer all of it, as its cube shows.
        self.lows = [(number, 1.0) for number in self.subs]
        self._heard = {}

    def _room(self):
        """(places, ceiling, peak) in the room drawn: where the speakers are; how far out the ceiling's rows are in
        front, in the middle and behind: [(half its width, part of the room's depth, its height)]; and the least of
        those heights.

        The rows are where the speakers up high are: at the walls with those on a wall (Height), closer with those on
        the ceiling (Top). Where there is no pair, as the nearest one has it, and in the middle where the straight
        line from the front one to the rear one is, right above the listener: a sound that goes from one speaker to
        the next, on a wall or on the ceiling, stays on the line between them. With none at all, as with Tops."""
        found = self._drawn.get(_TOP)
        if found is None:
            places, rows = [stood(PLACES[name]) for name in self.things], {}
            for name, kind, (x, _, z) in zip(self.things, self.kinds, places):
                if kind in KINDS_UP:
                    rows[_spot(name)] = abs(x), 1.0 if kind == "height" else OVERHEAD, z
            first = rows.get("front") or rows.get("middle") or rows.get("rear") or (OVERHEAD, OVERHEAD, 1.0)
            last = rows.get("rear") or rows.get("middle") or first
            middle = rows.get("middle") or (first if first == last else tuple(
                (a * last[1] + b * first[1]) / (first[1] + last[1]) for a, b in zip(first, last)))
            found = self._drawn[_TOP] = places, (first, middle, last), min(first[2], middle[2], last[2])
        return found

    @property
    def places(self):
        """Where each is shown, in the room drawn (stood())."""
        return self._room()[0]

    @property
    def peak(self):
        """The height an object at the ceiling is shown at, the least there is of it: its colour is the ceiling's."""
        return self._room()[2]

    def drawn(self, x, y, z):
        """Where in the room shown something is that Atmos has there: in front, behind, left, right and as high as
        the film has it, the ceiling as wide and as deep as the speakers up high are (_room()). So what is at the
        place of one of them is in its cube. With those on the ceiling (Top), or none, as in_studio()."""
        first, middle, last = self._room()[1]
        row, far = first if y >= 0.0 else last, abs(y)
        across = middle[0] + (row[0] - middle[0]) * far
        return (x * (1.0 - (1.0 - across) * z), y * (1.0 - (1.0 - row[1]) * z),
                z * (middle[2] + (row[2] - middle[2]) * far))

    def for_heat(self):
        """The same room, for the heat maps: the bass shared among the subwoofers, as their power adds
        up; with none, the front pair plays it (or the centre alone), as an amplifier does then."""
        layout = Layout(self.things)
        layout.__dict__.update({key: value for key, value in self.__dict__.items() if not key.startswith("_")})
        front = [self.things.index(name) for name in ("L", "R") if name in self.things] or [
            number for number, kind in enumerate(self.kinds) if kind == "floor"]
        layout.lows = [(number, 1.0 / len(self.subs)) for number in self.subs] if self.subs else [
            (number, 1.0 / len(front)) for number in front]
        return layout

    def heard_from(self, x, y, z):
        """[(place as shown, part of the power)] from where a sound that Atmos has there is heard in this room.

        In between the speakers that play it, where their loudness puts it. But what two speakers on both
        sides of the listener play together is heard from each side."""
        key = (x, y, z, _TOP)
        found = self._heard.get(key)
        if found is None:
            found = heard_between([(self.places[number], part) for number, part in self.shares(x, y, z)])
            if len(self._heard) >= 8192:
                self._heard.clear()
            self._heard[key] = found
        return found

    def neighbours(self, high=True, wide=False):
        """[(speaker, speaker, the one that stands in between or None)] of those next to one another: what
        both play alike is heard from in between them, if the one between them does not play louder.

        On the floor round the room, but not across the listener; up high, side by side, and front to back
        on each side. `wide`: the front and the sides too where wides stand in between, which a film of 5.1
        or 7.1 does not play from."""
        floor = [number for number in range(len(self.things)) if self.kinds[number] == "floor"]
        floor.sort(key=lambda number: _turn(self.places[number]))
        found = []
        for k, a in enumerate(floor):
            b = floor[(k + 1) % len(floor)]
            gap = (_turn(self.places[b]) - _turn(self.places[a])) % 360.0
            if a != b and gap < ACROSS and (a, b, None) not in found and (b, a, None) not in found:
                found.append((a, b, None))
        names = {SAID.get(name, name): number for number, name in enumerate(self.things)}
        if {"L", "C", "R"} <= set(names):  # the centre is what is heard from there, if it plays
            found.append((names["L"], names["R"], names["C"]))
        if wide:
            found += [(names[side], names[side + "s"], names[side + "w"]) for side in "LR"
                      if {side, side + "s", side + "w"} <= set(names)]
        if high:
            up = [number for number in range(len(self.things)) if self.kinds[number] in KINDS_UP]
            up.sort(key=lambda number: SPOTS_UP.index(_spot(self.things[number])))
            for side in "LR":
                row = [number for number in up if self.things[number][0] == side]
                found += [(a, b, None) for a, b in zip(row, row[1:])]
            for a in up:
                found += [(a, b, None) for b in up if self.things[a][0] == "L" and self.things[b][0] == "R"
                          and _spot(self.things[a]) == _spot(self.things[b])]
        return found

    @classmethod
    def chosen(cls, floor=7, subwoofers=1, pairs=FIRST_PAIRS[2], behind=False):
        """A room as the listener has it: so many speakers on the floor, subwoofers, pairs up high; `behind`:
        the surrounds a little behind the listener, not at the sides (BEHIND), if it has them there."""
        floor = floor if floor in FLOORS else 7
        subwoofers = subwoofers if subwoofers in SUBWOOFERS else 1
        spots, kept = set(), []
        for pair in pairs:  # never two pairs at the same spot
            if pair in PAIRS and pair[0] not in spots and len(kept) < 3:
                spots.add(pair[0])
                kept.append(pair)
        kept.sort(key=lambda pair: SPOTS_UP.index(pair[0]))
        up = [name for pair in kept for name in PAIRS[pair]]
        subs = list(SUBWOOFERS[subwoofers])
        if "Cs" in FLOORS[floor] and "Srm" in subs:  # its place is taken: halfway to the right, as in front
            subs[subs.index("Srm")] = "Srr"
        layout = cls([BEHIND.get(name, name) if behind else name for name in FLOORS[floor]] + up + subs)
        layout.floor, layout.subwoofers, layout.pairs, layout.behind = floor, subwoofers, tuple(kept), bool(behind)
        return layout

    @classmethod
    def read(cls, floor, subwoofers, pairs, behind=False):
        """As kept() has it: pairs as "front-top,rear-top"."""
        return cls.chosen(floor, subwoofers, [tuple(each.split("-", 1)) for each in pairs.split(",") if "-" in each],
                          behind)

    @classmethod
    def of(cls, addon):
        """The listener's, from the add-on's settings."""
        return cls.read(addon.getSettingInt("floor"), addon.getSettingInt("subwoofers"),
                        addon.getSettingString("heights") or "", addon.getSettingBool("surrounds_behind"))

    @property
    def text(self):
        """As it is written: "7.1.4"."""
        return "%d.%d.%d" % (len(self.names) - self.high, len(self.subs), self.high)

    @property
    def high(self):
        return sum(kind != "floor" for kind in self.kinds if kind != "sub")

    def written(self):
        """The pairs up high as the settings keep them."""
        return ",".join("%s-%s" % pair for pair in getattr(self, "pairs", ()))

    def kept(self):
        """What read() makes the same room from."""
        return [self.floor, self.subwoofers, self.written(), self.behind]

    def told(self):
        """This room as the web page is told it (app.js layoutOf()): the speakers it draws, and its meters. Their
        places are those of PLACES: the page has them as its room does (its stood())."""
        return {"text": self.text, "names": self.things, "places": [list(PLACES[name]) for name in self.things], "kinds": self.kinds,
                "meters": [[name, number] for name, number in self.meters()], "subs": self.subs}

    def meters(self):
        """[(name, number)] of the meters: the floor, the bass (LFE) right after the front as in the
        channels' standard order (L, R, C, LFE, then the surrounds), then up high.

        The bass is one meter whatever the number of subwoofers: number None."""
        floor = [(name, n) for n, name in enumerate(self.things) if self.kinds[n] == "floor"]
        high = [(name, n) for n, name in enumerate(self.things) if self.kinds[n] in KINDS_UP]
        high.sort(key=lambda pair: (SPOTS_UP.index(_spot(pair[0])), pair[0][0] != "L"))
        front = sum(name in ("L", "C", "R") for name, n in floor)  # the floor's first ones
        floor = [(SAID.get(name, name), n) for name, n in floor]
        return (floor[:front] + [("LFE", None)] * bool(self.subs) + floor[front:]
                + [(SAID.get(name, name), n) for name, n in high])

    def shares(self, x, y, z):
        """[(speaker, part of the power it plays)] of a sound that is there, Atmos's place.

        As Atmos pans: between floor and up high, then between the rows front to back, then
        across each row. A room with nothing up high plays all of it on the floor."""
        key = (x, y, z)
        found = self._shares.get(key)
        if found is not None:
            return found
        found = []
        layers = {}
        for number, (ax, ay, az) in enumerate(self.aims):
            if self.kinds[number] != "sub":
                layers.setdefault(az, {}).setdefault(ay, []).append((ax, number))
        heights = sorted(layers)
        for height, above in (_between(z, heights) if len(heights) > 1 else {heights[0]: 1.0}).items():
            rows = layers[height]
            ys = sorted(rows)
            for row, along in (_between(y, ys) if len(ys) > 1 else {ys[0]: 1.0}).items():
                parts = _across(x, rows[row])
                if len(rows[row]) == 1 and rows[row][0][0] == 0.0 and len(ys) > 1 and x:
                    # A lone speaker in the middle of its row (the one behind, in 6.1): what is off
                    # to a side is heard between it and the next row's speaker on that side, by angle.
                    near = min((other for other in ys if other != row), key=lambda other: abs(other - row))
                    out = x * x / (x * x + (near - row) ** 2)
                    parts = [(number, part * (1.0 - out)) for number, part in parts]
                    parts += [(number, part * out) for number, part in _across(x, rows[near])]
                for number, part in parts:
                    if above * along * part > SPILL:
                        found.append((number, above * along * part))
        if len(set(number for number, _ in found)) < len(found):  # one speaker reached two ways
            summed = {}
            for number, part in found:
                summed[number] = summed.get(number, 0.0) + part
            found = list(summed.items())
        if len(self._shares) < 4096:
            self._shares[key] = found
        return found

    def speaker_at(self, place):
        """The speaker that plays from about there in Atmos's room, if there is one: its aim."""
        near = [aim for number, aim in enumerate(self.aims)
                if self.kinds[number] != "sub" and math.dist(aim, place) < 0.7]
        return min(near, key=lambda aim: math.dist(aim, place), default=None)

    def __getstate__(self):
        state = dict(self.__dict__)
        state["_shares"], state["_heard"], state["_drawn"] = {}, {}, {}
        return state

    def __eq__(self, other):
        return type(other) is type(self) and other.things == self.things and other.lows == self.lows

    def __hash__(self):
        return hash(tuple(self.things))


class Mix(Layout):
    """The original mix's room, for the heat maps (the setting heat_original): what the film has, whatever the
    listener's speakers are. Its channels are those of STANDARD, and all is where the film has it: the ceiling is as
    wide and as deep as the floor, a sound in one of its corners is drawn there, and so are the channels up high."""

    def __init__(self):
        super().__init__(STANDARD)
        self._places = [(*PLACES[name][:2], 0.0) if kind in ("floor", "sub") else aim
                        for name, kind, aim in zip(self.things, self.kinds, self.aims)]

    def _room(self):
        return self._places, ((1.0, 1.0, 1.0),) * 3, 1.0

    def drawn(self, x, y, z):
        return x, y, z


ACROSS = 140.0  # degrees round the listener: two speakers that far apart are each heard on their own side
SPLIT = (0.05, 0.5)  # how much of a sound such two play together: from there on it is heard from both sides


def heard_between(parts):
    """[(place as shown, part of the power)] of a sound these [(place as shown, part)] play.

    In between them, where their loudness puts it, as the panning meant it: each place weighs as much as
    the loudness it gets, not the power. But what two speakers on both sides of the listener play
    together is heard from each side, as the left of the room and the right of it."""
    if len(parts) == 1:
        return [(parts[0][0], 1.0)]
    total = sum(part for _, part in parts)
    parts = [(place, part / total) for place, part in parts]
    ways = [_way(place) for place, _ in parts]
    together, across = 0.0, math.cos(math.radians(ACROSS))
    for one in range(len(parts)):
        for other in range(one):
            if sum(a * b for a, b in zip(ways[one], ways[other])) < across:
                together += 2.0 * math.sqrt(parts[one][1] * parts[other][1])
    split = min(1.0, max(0.0, (together - SPLIT[0]) / (SPLIT[1] - SPLIT[0])))
    split *= split * (3.0 - 2.0 * split)
    found = [(_middle(parts), 1.0 - split)]
    if split > SPILL:
        for side in (-1, 0, 1):
            group = [(place, part) for place, part in parts if _side(place[0]) == side]
            if group:
                found.append((_middle(group), split * sum(part for _, part in group)))
    return [(place, part) for place, part in found if part > SPILL]


def _way(place):
    """Which way it is from the listener, in the room's own proportions (the classic room's, whatever the
    room drawn: the sound is the same)."""
    x, y, z = place[0], place[1] * _DEPTH, place[2] * _CLASSIC_HEIGHT
    far = math.sqrt(x * x + y * y + z * z) or 1.0
    return x / far, y / far, z / far


def _middle(parts):
    """The place between these, each weighing as much as how loud it is there."""
    louds = [math.sqrt(part) for _, part in parts]
    weight = sum(louds) or 1.0
    return tuple(round(sum(place[k] * loud for (place, _), loud in zip(parts, louds)) / weight, 3) for k in range(3))


def _side(x):
    return -1 if x < -0.05 else 1 if x > 0.05 else 0


def _turn(place):
    """Degrees round the listener, clockwise from the front."""
    return math.degrees(math.atan2(place[0], place[1] * _DEPTH)) % 360.0


def _kind(name):
    if name.startswith("S"):
        return "sub"
    if name in ("Ltf", "Rtf", "Ltm", "Rtm", "Ltr", "Rtr"):
        return "top"
    if name.endswith("h") or name in INLINE or name in INNER:
        return "height"
    return "floor"


def _spot(name):
    return {"f": "front", "m": "middle", "r": "rear"}[name[2] if _kind(name) == "top" else name[1]]


def _aim(name):
    kind = _kind(name)
    x, y, z = PLACES[SAID.get(name, name) if kind == "floor" else name]
    if kind == "top":
        return (math.copysign(1.0, x), round(y / OVERHEAD), 1.0)
    if kind == "height":  # at the top of Atmos's room, on its side: those in line too, the room draws them closer
        return (math.copysign(1.0, x), y, 1.0)
    return (x, y, 0.0)


# Today's room, in the order the heat maps know it (SPEAKERS below, the subwoofer last).
STANDARD = ("Lrs", "Ls", "L", "Rrs", "Rs", "R", "C", "Ltr", "Ltf", "Rtr", "Rtf", "Sfr")


def project(x, y, z):
    """Room point -> (panel x, panel y, scale); scale is about 1 at the classic room's centre, less in a
    room drawn smaller (the high one): what is drawn that much smaller.

    Depth is taken at the floor whatever the height, as a shift lens does: what
    is upright stays so, and an object is right above its place on the floor. But from above (_LENS), where
    it is as near as it is high.
    """
    y *= _DEPTH
    z = z * _HEIGHT - _LOOK_Z
    right = x * math.cos(_YAW) - y * math.sin(_YAW)
    ahead = x * math.sin(_YAW) + y * math.cos(_YAW)
    depth = _DISTANCE + ahead * math.cos(_PITCH) + (_LOOK_Z - _LENS * (z + _LOOK_Z)) * math.sin(_PITCH)
    up = ahead * math.sin(_PITCH) + z * math.cos(_PITCH)
    return (
        _CENTRE_X + _FOCAL * right / depth,
        _CENTRE_Y - _FOCAL * up / depth,
        _DISTANCE / depth * _FOCAL / _FOCAL_MADE,
    )


def lifted(x, y, z, cube, grounded=False):
    """Where the middle of a ball or cube is drawn: these cubes stand on the floor.

    So what is at ear height is half a cube above it, and an object in its speaker's cube. In the high
    room, what is at ear height is at the head's height (_BASE); the ceiling's are where they always are.
    A subwoofer (`grounded`) stands on the floor in every room.
    """
    base = cube / _HEIGHT if _BASE is None or grounded else _BASE
    return x, y, base + (1.0 - base) * z


def cube_corner(number, cube, across, ahead, up):
    """A corner, each way being -1 or 1: (x, y) from the cube's middle, in its picture's pixels."""
    return corner_at(in_studio(*SPEAKERS[number]), cube, across, ahead, up)


def corner_at(place, cube, across, ahead, up, grounded=False):
    """The same for a cube at that place of the room shown (PLACES); `grounded`: a subwoofer (lifted())."""
    x, y, z = lifted(*place, cube, grounded)
    middle_x, middle_y, near = project(x, y, z)
    corner_x, corner_y, _ = project(
        x + across * cube, y + ahead * cube / _DEPTH, z + up * cube / _HEIGHT
    )
    return (corner_x - middle_x) / near, (corner_y - middle_y) / near


def _mix(low, high, amount):
    return tuple(int(a + (b - a) * amount) for a, b in zip(low, high))


def alpha(level_db):
    """How opaque an object that loud is, 0 to 1; one that is heard shows at least a little."""
    loud = min(1.0, (level_db - SILENT_DB) / (-12.0 - SILENT_DB))
    return FAINT + (1.0 - FAINT) * loud if loud > 0.0 else 0.0


def heard(level_db):
    """(opacity, red, green, blue), 0 to 1, of a speaker that loud."""
    if level_db <= SILENT_DB:
        return (0.0,) + tuple(c / 255.0 for c in DARK)
    for (low, faint, dull), (high, strong, bright) in zip(LOUDNESS, LOUDNESS[1:]):
        if level_db <= high:
            break
    part = min(1.0, (level_db - low) / (high - low))
    return (faint + (strong - faint) * part,) + tuple(
        (a + (b - a) * part) / 255.0 for a, b in zip(dull, bright)
    )


# The objects' colours from ear height to the ceiling: cool, then warm overhead, unless others are
# chosen (colours.py; the viewer sets them with set_ball_colours).
_BALL_COLOURS = [(64, 196, 255), (255, 170, 48)]


def set_ball_colours(rgbs):
    _BALL_COLOURS[:] = [tuple(int(c) for c in each) for each in rgbs] or [(64, 196, 255), (255, 170, 48)]


def rgb(z):
    """An object's colour at that height."""
    colours, z = _BALL_COLOURS, min(1.0, max(0.0, z))
    if len(colours) == 1:
        return colours[0]
    at = z * (len(colours) - 1)
    k = min(int(at), len(colours) - 2)
    return _mix(colours[k], colours[k + 1], at - k)


def in_studio(x, y, z):
    """Where in the room shown something is that Atmos has there, the speakers up high being on the ceiling, as in
    today's 7.1.4 (STANDARD). In the listener's room: Layout.drawn()."""
    closer = 1.0 - (1.0 - OVERHEAD) * z
    return x * closer, y * closer, z


def _across(x, row):
    """[(speaker, part of the power)] of a sound across a row of [(x, speaker)]."""
    xs = dict(row)
    spread = sorted(xs)
    return [(xs[side], part) for side, part in (_between(x, spread) if len(spread) > 1 else {spread[0]: 1.0}).items()]


def _between(value, stops):
    """{stop: part of the power} for something between two of these, as Atmos pans."""
    value = min(stops[-1], max(stops[0], value))
    for low, high in zip(stops, stops[1:]):
        if value <= high:
            part = math.sin(math.pi / 2 * (value - low) / (high - low)) ** 2
            return {low: 1.0 - part, high: part}


@functools.lru_cache(maxsize=4096)
def shares(x, y, z):
    """[(speaker, part of the power it plays)] of a sound that is there.

    Atmos shares it between floor and ceiling, then front and back, then left and right.
    """
    found = []
    for height, above in _between(z, (0.0, 1.0)).items():
        for row, along in _between(y, (-1.0, 1.0) if height else (-1.0, 0.0, 1.0)).items():
            front = row > 0.0 and not height  # there is a centre speaker there
            for side, across in _between(x, (-1.0, 0.0, 1.0) if front else (-1.0, 1.0)).items():
                if above * along * across > SPILL:
                    found.append((SPEAKERS.index((side, row, height)), above * along * across))
    return found


def speaker(label, place):
    """Where a fixed channel's speaker belongs, from where the engine has it.

    That is on the wall or the ceiling, in the direction it is heard from.
    """
    if label in CORNERS:
        return CORNERS[label]
    x, y, z = place[0], place[1] / CIRCLE, place[2]
    reach = max(abs(x), abs(y), abs(z))
    return (x / reach, y / reach, z / reach) if reach > 0.01 else place


def _heard_from(place):
    """Which way a fixed channel is from the listener, as its decoder has it: a point on a sphere 1 wide each way."""
    x, y, z = place[0], place[1] / CIRCLE, place[2]
    size = math.sqrt(x * x + y * y + z * z)
    return (x / size, y / size, z / size) if size > 0.01 else (0.0, 0.0, 0.0)


def _last(told, when):
    """Of (film time, value...) in order, what holds at that time, or will at first."""
    value = told[0][1] if told else None
    for at, each in told:
        if at > when:
            break
        value = each
    return value


class Scene:
    """The room around now: decoded ahead, so a little of what comes is known."""

    whole = False  # whether an Atmos film's fixed channels are shown as the objects they are (the binaural view)
    _swell = None  # what finds its sounds that grow, once asked: large()

    def __init__(self, channels=None, layout=None, mixed=False):
        self.layout = layout or Layout(STANDARD)  # the speakers shown, and how their sound is shared out
        self.mixed = mixed  # whether the objects are where the film has them (« Placement »), see place()
        self.objects = {}  # index -> {"fixed", "label"}, those there now
        self.paths = collections.defaultdict(Path)
        self._levels = collections.defaultdict(collections.deque)  # (film time, dB)
        self._means = collections.defaultdict(collections.deque)  # the same, not at its loudest but all along (swell.py)
        self._ahead = collections.deque()  # the other events, until their time
        self.known = 0.0  # film time up to which all that happens has been told
        self._first = None  # and from which on
        self.asked = None  # the film time it is begun for: what is told of a hair later holds there too, as in a film that is paused there
        self._early = None  # the film times of the first thing told then, and of the first levels
        self._beds = {}  # index -> label, of those the film says are fixed channels
        self._heard = self._since = None  # film time up to which levels have been told, and had been the time before
        self._times, self._volumes = [], []  # film times, and the dB of each speaker then
        # By object: (film time, the place it is near to or None, whether right there).
        self._stands = collections.defaultdict(collections.deque)
        self._moves = collections.deque()  # the film times at which that changes
        self.settle(channels or {})

    def set_layout(self, layout):
        """Share the sounds out among those speakers from now on: for the heat maps, today's room or the
        listener's as Layout.for_heat() has it."""
        if layout != self.layout:
            self.layout = layout
            self._times, self._volumes = [], []

    @property
    def things(self):
        """How many objects and speakers there may be: the speakers come after the objects."""
        return MAX_OBJECTS + len(self.layout.things)

    def settle(self, channels):
        """These are the fixed channels: {place: the object that has it, None for whichever is there}.

        They are heard from the speakers, and not shown as objects.
        """
        self.channels = channels
        self._taken = {spot: collections.deque() for spot in channels}  # (film time, object or None)
        self._roles = collections.defaultdict(collections.deque)  # by object: (film time, its place)
        self._judged = None  # film time up to which that is known

    def feed(self, events):
        """Take in the engine's events, most of them still ahead of the picture."""
        while events:
            when, kind, index, values = events.popleft()
            self.known = max(self.known, when)
            if self._first is None:
                self._first = when
                if self.asked is not None and self.asked < when <= self.asked + HAIR:
                    self._first, self._early = self.asked, [when, None]
            if index >= MAX_OBJECTS:
                continue
            if self._early:
                when = self._from(when, kind)
            if kind == "level":
                # The loudest since the last ones told, up to the end of the block of that time: a sound that begins
                # or ends does within that. So it is put in the middle: at its end, all would come late.
                if when != self._heard:
                    self._since, self._heard = self._heard, when
                at = when if self._since is None or when - self._since > HELD else min(when, (self._since + when) / 2 + BLOCK)
                self._levels[index].append((at, values[0]))
                self._means[index].append((at, values[-1]))
                continue
            if kind == "xyz":
                self.paths[index].add(when, tuple(values[:3]))
                self._stand(index, when, *values[:3])
            elif kind == "aed":
                azimuth, elevation = math.radians(values[0]), math.radians(values[1])
                flat = values[2] * math.cos(elevation)
                self.paths[index].add(when, (
                    flat * math.sin(azimuth),
                    flat * math.cos(azimuth),
                    values[2] * math.sin(elevation),
                ))
            elif kind == "remove":
                self.paths[index].cut()
                self._stand(index, when)
            elif kind == "meta" and values[0]:
                self._beds[index] = values[1]
            self._ahead.append((when, kind, index, values))

    def _from(self, when, kind):
        """That time, or for the very first ones the moment asked for, a hair before."""
        first, loud = self._early
        if kind != "level":
            return self.asked if when == first else when
        if loud is None:
            loud = self._early[1] = when
        if when != loud or when > first + HAIR:
            self._early = None
            return when
        return self.asked

    def advance(self, now):
        """Bring the room to film time `now`; after a pause, a little earlier is asked about."""
        while self._ahead and self._ahead[0][0] <= now:
            _, kind, index, values = self._ahead.popleft()
            if kind == "remove":
                self.objects.pop(index, None)
                continue
            entry = self.objects.setdefault(index, {"fixed": False, "label": ""})
            if kind == "meta":
                entry["fixed"], entry["label"] = bool(values[0]), values[1]
        self._judge(now - PAST)
        for path in self.paths.values():
            path.forget(now - PAST)
        for past in (*self._stands.values(), *self._taken.values(), *self._roles.values()):
            while len(past) > 1 and past[1][0] < now - PAST:
                past.popleft()
        while self._moves and self._moves[0] < now - PAST:
            self._moves.popleft()
        for levels in (*self._levels.values(), *self._means.values()):
            while levels and (levels[1][0] < now - 1.0 if len(levels) > 1 else levels[0][0] < now - HELD - 1.0):
                levels.popleft()

    def _stand(self, index, when, x=0.0, y=0.0, z=-9.0):
        """Note it when an object gets to one of the channels' places, or leaves it."""
        spot = (math.floor(x + 0.5) + 0.0, math.floor(y + 0.5) + 0.0, math.floor(z + 0.5) + 0.0)
        off = math.dist(spot, (x, y, z)) if spot in SPOTS else 9.0
        stand = (spot if off <= NEAR else None, off <= EXACT)
        stands = self._stands[index]
        if not stands or stands[-1][1] != stand:
            stands.append((when, stand))
            if not self._moves or self._moves[-1] != when:
                self._moves.append(when)

    def _stays(self, index, when, spot, right_there):
        """Whether it is at that place from then on, for long enough as far as is known."""
        stands = self._stands[index]
        here = _last(stands, when)
        return here[0] == spot and here[1] >= right_there and all(
            stand[0] == spot and stand[1] >= right_there
            for at, stand in stands if when < at <= when + STAYS
        )

    def _sounds(self, index, when):
        return any(level_db > SILENT_DB for at, level_db in self._levels[index]
                   if when - STAYS <= at <= when + STAYS)

    def _judge(self, since):
        """Who has which place from then on, up to a little before what is known."""
        if not self.channels or not self.complete():
            return
        if self._judged is None:
            self._judge_at(max(self._first, since))
        until = self.known - STAYS
        while self._judged < until:
            moved = next((at for at in self._moves if at > self._judged), until)
            self._judge_at(min(moved, self._judged + CHECK, until))

    def _judge_at(self, when):
        self._judged = when
        free = {index for index in self._stands if index not in self._beds}
        had = {spot: _last(taken, when) for spot, taken in self._taken.items()}
        has = {}
        for spot, owner in self.channels.items():
            if owner is not None:
                has[spot] = owner if owner in self._stands else None
            elif had[spot] is not None and (
                _last(self._stands[had[spot]], when) == (spot, True)
                or self._stays(had[spot], when, spot, False)
            ):
                has[spot] = had[spot]
            else:
                has[spot] = None
        free -= set(has.values()) | {owner for owner in self.channels.values() if owner is not None}
        there = collections.defaultdict(list)
        for index in sorted(free):
            spot = _last(self._stands[index], when)[0]
            if spot in has and self.channels[spot] is None and self._stays(index, when, spot, True):
                there[spot].append(index)
        for spot, waiting in there.items():
            # Objects not in use are left somewhere, silent: the one heard has the place.
            now = has[spot]
            heard_one = next((index for index in waiting if self._sounds(index, when)), None)
            if now is None:
                has[spot] = waiting[0] if heard_one is None else heard_one
            elif _last(self._stands[now], when) != (spot, True):
                has[spot] = waiting[0] if heard_one is None else heard_one
            elif heard_one is not None and not self._sounds(now, when):
                has[spot] = heard_one
        for spot, index in has.items():
            if index != had[spot] or not self._taken[spot]:
                self._taken[spot].append((when, index))
        roles = {index: spot for spot, index in has.items() if index is not None}
        for index in self._stands:
            role = roles.get(index)
            if not self._roles[index] or self._roles[index][-1][1] != role:
                self._roles[index].append((when, role))

    def weigh(self, now):
        """Share out the film's sounds among the speakers, from a little before `now` on."""
        if self._heard is None:
            return
        past = bisect.bisect_left(self._times, now - WEIGHED) - 1
        if past > 0:
            del self._times[:past], self._volumes[:past]
        when, whens = max(now - PAST, self._times[-1] + MOMENT if self._times else self._first), []
        while when <= self._heard:
            whens.append(when)
            when += MOMENT
        if not whens:
            return
        layout = self.layout
        bass = layout.lows  # each subwoofer all of it, but shared out in the heat maps (for_heat)
        powers = [[0.0] * len(layout.things) for _ in whens]
        # Each object's levels in one go: one by one, each would be looked for from its first on.
        for index in list(self._levels):
            for when, level_db, power in zip(whens, self.levels(index, whens), powers):
                if level_db > SILENT_DB:
                    place = self._source(index, when)
                    if place:
                        for number, part in bass if place is SUBWOOFER else layout.shares(*place):
                            power[number] += part * 10.0 ** (level_db / 10.0)
        for when, power in zip(whens, powers):
            self._times.append(when)
            self._volumes.append([10.0 * math.log10(each) if each > 1e-9 else -100.0 for each in power])

    @property
    def weighed(self):
        """The film time up to which the speakers' volumes are known."""
        if self._times:
            return self._times[-1]
        return self.known if self._heard is None else self._first

    def volumes(self, number, whens):
        """The dB of one speaker at those film times, in order, as weighed: -100 before anything is."""
        found = []
        for when in whens:
            at = bisect.bisect_right(self._times, when) - 1
            found.append(self._volumes[at][number] if at >= 0 else -100.0)
        return found

    def looks(self, until, count):
        """The dB of each speaker at the last so many moments up to that film time."""
        last = bisect.bisect_right(self._times, until)
        return self._volumes[max(0, last - count) : last]

    def _source(self, index, when):
        """Where its sound comes from."""
        place, label = self.paths[index].told(when), self._beds.get(index)
        if label in BASS:
            return SUBWOOFER
        if place is None:
            return None
        if label is not None:  # a channel has its own speaker, if there is one about there
            place = speaker(label, place)
            return self.layout.speaker_at(place) or place
        return tuple(round(each, 2) for each in place)

    def level(self, index, when):
        """dB at that film time: up at once, then falling gently, like a meter.

        Each level holds until the next one. Those are some 1/30 s apart, but
        where an engine that cannot tell them more often decodes in haste, just
        after a seek. The first one only comes at the end of what it stands for.
        """
        return self.levels(index, (when,))[0]

    def levels(self, index, whens):
        """The same at several film times, in order."""
        found = []
        best = held = -100.0
        since = None
        told = self._levels[index]
        if whens and told and told[0][0] < whens[0] - FORGOTTEN:
            # Those long before have fallen far below silence since: not to be gone through each time.
            told = itertools.islice(told, max(0, bisect.bisect_left(told, (whens[0] - FORGOTTEN,)) - 1), None)
        told = iter(told)
        coming = next(told, None)
        for when in whens:
            while coming and coming[0] <= when:
                at, level_db = coming
                if since is not None:
                    over = HELD if at - since <= HELD else STALE
                    best = max(held - FALL * max(0.0, at - since - over), best - FALL * (at - since))
                best, held, since = max(best, level_db), level_db, at
                coming = next(told, None)
            if since is not None:
                over = STALE if coming is None or coming[0] - since > HELD else HELD
                found.append(max(held - FALL * max(0.0, when - since - over), best - FALL * (when - since)))
            else:
                found.append(coming[1] if coming and coming[0] - when < FIRST else best)
        return found

    def place(self, index, when):
        """Where it is shown at that film time, None before anything is known of it: an object where the listener's
        speakers up high are (Layout.drawn()), or, `mixed`, where the film has it. What the speakers play is the
        same either way."""
        if index >= MAX_OBJECTS:
            return self.layout.places[index - MAX_OBJECTS]
        place = self.paths[index].at(when)
        return place and (tuple(place) if self.mixed else self.layout.drawn(*place))

    @property
    def peak(self):
        """The height an object at the ceiling is shown at, the least there is of it (Layout.peak)."""
        return 1.0 if self.mixed else self.layout.peak

    def places(self):
        """{index: place} of the objects there now, as the film says."""
        return {index: self.paths[index].told(self.known) for index, entry in self.objects.items()
                if not entry["fixed"] and self.paths[index].at(self.known) is not None}

    def light(self, index, when):
        """(opacity,) at that film time, or (opacity, red, green, blue) of a speaker."""
        if index >= MAX_OBJECTS:
            if not self._times:
                return heard(SILENT_DB)
            at = max(0, bisect.bisect_right(self._times, when) - 1)
            return heard(self._volumes[at][index - MAX_OBJECTS])
        return self.lights(index, when, LOOK, 1)[0]

    def lights(self, index, start, step, count):
        """The same at so many film times from `start` on."""
        if index >= MAX_OBJECTS:
            return [self.light(index, start + step * k) for k in range(count)]
        around = int(BLINK / step)
        whens = [start + step * k for k in range(-around, count + around)]
        # A channel is only heard from the speakers.
        shown = [None if self._role(index, when) else alpha(level_db)
                 for when, level_db in zip(whens, self.levels(index, whens))]
        lit = None  # the last step at which it is seen
        for k, opacity in enumerate(shown):
            if opacity is None:
                lit = None
            elif opacity:
                if lit is not None and 1 < k - lit <= around + 1:
                    shown[lit + 1:k] = [FAINT] * (k - lit - 1)
                lit = k
        return [(opacity or 0.0,) for opacity in shown[around:around + count]]

    def stirs(self, index, start, step, count):
        """0 to 1, at so many film times from `start` on: whether it is on its way."""
        swings = self.paths[index].swings([start + step * k for k in range(count)])
        return [min(1.0, max(0.0, (swing - STILL) / (MOVING - STILL))) for swing in swings]

    def jumps(self, index, start, end):
        """The film times in between at which it is put elsewhere at once."""
        return self.paths[index].jumps(start, end) if index < MAX_OBJECTS else []

    def visible(self, now):
        """What belongs in the room, be it silent."""
        if not self.complete():
            return set()
        return set(range(MAX_OBJECTS, self.things)) | {
            index for index, entry in self.objects.items()
            if not entry["fixed"] and self.paths[index].at(now) is not None
            and not self._role(index, now)
        }

    def _role(self, index, when):
        """The fixed channel that object is at that film time, if it is not to be shown then."""
        return None if self.whole else self.stands_for(index, when)

    def stands_for(self, index, when):
        """The fixed channel that object is at that film time, shown as one or not (`whole`)."""
        return _last(self._roles[index], when)

    def sources(self, whens):
        """What sounds at each of those film times, in order, whatever plays it: (the channels [(which way the decoder has it
        from the listener, dB)], the objects [(where the film has it, dB)], the bass's dB)."""
        found = [([], [], [-100.0]) for _ in whens]
        for index, entry in sorted(self.objects.items()):
            label, path = self._beds.get(index), self.paths[index]
            for when, level_db, (channels, objects, bass) in zip(whens, self.levels(index, whens), found):
                if label in BASS:
                    bass.append(level_db)
                    continue
                place = path.at(when)
                if place is None:
                    continue
                if entry["fixed"]:
                    channels.append((_heard_from(place), level_db))
                else:
                    objects.append((tuple(place), level_db))
        return [(channels, objects, max(bass)) for channels, objects, bass in found]

    def large(self, when):
        """The sound that is spread over many of its points at that film time (swell.Large), None if there is none."""
        if self._swell is None:
            from swell import Swell
            self._swell = Swell()
        return self._swell.at(self, when)

    def moving(self, index, when):
        """How much that object is on its way at that film time, 0 to 1: 0 if it stays where it is or barely
        drifts (it went less than STILL from where it was within about a second, Path.swings), 1 from MOVING on."""
        if index >= MAX_OBJECTS:
            return 0.0
        swing = self.paths[index].swings([when])[0]
        return min(1.0, max(0.0, (swing - STILL) / (MOVING - STILL)))

    def complete(self, seconds=0.0):
        """Whether all there is has been told: it comes one by one, at the same film time.

        Or that much later: the LFE may come before the others.
        """
        return bool(self.objects) and self.known > self._first + seconds

    def balls(self, now):
        """How many objects sound at that film time, channels left out."""
        return sum(1 for index in self.visible(now)
                   if index < MAX_OBJECTS and self.light(index, now)[0] > 0.0)

    def has_objects(self):
        """Whether there are any, be they channels of an Atmos film."""
        return any(not entry["fixed"] for entry in self.objects.values())

    def more_than_channels(self):
        """Whether the film has objects besides its fixed channels."""
        return sum(not entry["fixed"] for entry in self.objects.values()) > len(self.channels)

    def has_bass(self):
        """Whether the film has a channel for the subwoofer."""
        return any(self._beds.get(index) in BASS for index in self.objects)

    def ways(self):
        """Which way each of the film's fixed channels is from the listener, the bass's left out: for the binaural view."""
        places = (self.paths[index].told(self.known) for index in sorted(self.objects)
                  if self.objects[index]["fixed"] and self._beds.get(index) not in BASS)
        return [_heard_from(place) for place in places if place]

    def has_high(self):
        """Whether the film has anything up high, an object or a channel."""
        places = (self.paths[index].told(self.known) for index in self.objects)
        return any(place and place[2] > HIGH for place in places)

    def written(self):
        """Its channels the way they are written: "5.1" or, with some overhead, "7.1.4"."""
        bass = high = 0
        for index in self.objects:
            place = self.paths[index].told(self.known)
            if self._beds.get(index) in BASS:
                bass += 1
            elif place and place[2] > HIGH:
                high += 1
        around = len(self.objects) - bass - high
        return "%d.%d" % (around, bass) + (".%d" % high if high else "")