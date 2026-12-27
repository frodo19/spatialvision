"""The binaural view (« Vue binaurale »): what headphones give, around the head of who wears them. No room, no speakers: a
sphere around the listener, its half above the ears drawn as a dome of glass, and each sound where it is heard from.

No Kodi import here, and nothing of the room's (scene.py asks this module): the tests and tools/make_dome.py share it.

The sphere's own coordinates: the middle of the ears at 0, x to the right, y ahead, z up, the sphere 1 wide each way.
"""

import math

# « Vue » (the setting binaural_view, in this order): from right behind the listener, or a little from the side; then as the room's
# others (scene.VIEWS): from behind, almost as low as the ears, from right above, and from the side, the front on the right.
VIEWS = ("centre", "side", "front", "top", "profile")
LOOKS = ("aurora", "horizon", "glow")  # « Rendu des canaux » (binaural_look, in this order): what a channel looks like
LOOKS_SHOWN = ("horizon", "glow", "aurora")  # in the order the window and the page show them: the one there is at first, first

PANEL_W, PANEL_H = 640, 400  # scene.py's
DISTANCE = 6.0
FOCAL_MADE = 1450.0  # the sizes in dome.glsl are for it
FOCAL, CENTRE_X, CENTRE_Y = 1345.0, 320.0, 270.0
# yaw, pitch
_CAMERAS = {"centre": (0.0, 0.42), "side": (-0.30, 0.42), "front": (0.0, 0.18), "top": (0.0, math.pi / 2), "profile": (-math.pi / 2, 0.18)}
# Their own focal length, and where the head is in the panel's height: from above, for all the disc to be seen
_FRAMED = {"front": (FOCAL, 285.0), "top": (935.0, 209.0), "profile": (FOCAL, 285.0)}
HEAD_SIZE = 1.16  # of the head: a metre of it, in the sphere's units
HEADS = {"centre": (236, 211, 168, 150), "side": (236, 211, 168, 150), "front": (258, 238, 124, 134), "top": (276, 180, 88, 56),
         "profile": (282, 238, 78, 140)}  # what its pictures show of the panel: left, top, width, height
LOADING = 320.0, 168.0  # where in the panel the loading sign's middle would be, were it not put higher (panel.LOADING_UP)
BALL = 36.0 * FOCAL / FOCAL_MADE  # how wide a ball's picture is where it is as near as the head
OVERHEAD = math.sqrt(0.5)  # how high the ceiling's corners are on the sphere: 45 degrees

# ---- where a sound is heard from: as the engine has it for headphones (its "sphere_coordinates")
FRONT, FRONT_UP, REAR = 30.0, 45.0, 135.0  # degrees from the front: the room's front corners at ear height, on the ceiling; its rear ones
# A film's channels are where its decoder says, each format in its own way (Scene.sources()): at the rear 135 degrees with Dolby's,
# 150 with DTS's; up high 45 degrees, or 30. Those at the sides and at the rear, in degrees, unless told otherwise (turns()):
USUAL = (90.0, 135.0)


def around(x, y, z):
    """Where on the sphere a sound that the film has there in its room is heard from: on a wall or the ceiling, on the sphere;
    halfway to them, halfway to it."""
    reach = max(abs(x), abs(y))
    if reach < 1e-6:
        return 0.0, 0.0, z
    side, ahead, high = abs(x) / reach, y / reach, min(abs(z) / reach, 1.0)
    corner = FRONT + (FRONT_UP - FRONT) * high
    if ahead >= side:
        turn = corner * side
    elif ahead <= -side:
        turn = 180.0 - (180.0 - REAR) * side
    elif ahead >= 0.0:
        turn = 90.0 - (90.0 - corner) * ahead
    else:
        turn = 90.0 - (REAR - 90.0) * ahead
    turn, up = math.radians(math.copysign(turn, x)), z / reach
    size = max(reach, abs(z)) / math.hypot(1.0, up)
    return size * math.sin(turn), size * math.cos(turn), size * up


def crown(x, y, headphones=True):
    """How high up the listener reaches there: the head, the headphones' cups and band if they have them, as tools/make_dome.py has
    them; 0 where there is nothing of them."""
    x, y, high = abs(x) / HEAD_SIZE, y / HEAD_SIZE, 0.0
    for middle, foot, tall, wide, deep in ((0.0, 0.048, 0.088, 0.076, (-0.018, 0.098)), (0.100, -0.004, 0.055, 0.030, (-0.004, 0.046)))[: 1 + headphones]:
        left = 1.0 - ((y - deep[0]) / deep[1]) ** 2 - ((x / wide) ** 2 if not middle else 0.0)
        if left > 0.0 and (not middle or abs(x - middle) < wide):
            high = max(high, foot + tall * math.sqrt(left))
    if headphones and abs(y + 0.006) < 0.017 and x < 0.1145:
        high = max(high, 0.158 * math.sqrt(1.0 - (x / 0.1145) ** 2))
    return HEAD_SIZE * high


def heard(x, y, z, told=USUAL):
    """around(), for a channel or what is heard from in between two: the room's sides and rear corners are where the film's channels
    are (`told`, turns())."""
    x, y, z = around(x, y, z)
    flat, turn = math.hypot(x, y), math.degrees(math.atan2(x, y))
    far = abs(turn)
    if far <= FRONT:
        return x, y, z
    side, rear = told
    if far <= 90.0:
        far = FRONT + (far - FRONT) * (side - FRONT) / (90.0 - FRONT)
    elif far <= REAR:
        far = side + (far - 90.0) * (rear - side) / (REAR - 90.0)
    else:
        far = rear + (far - REAR) * (180.0 - rear) / (180.0 - REAR)
    turn = math.radians(math.copysign(far, turn))
    return flat * math.sin(turn), flat * math.cos(turn), z


def turns(ways):
    """How far round the pair of the sides and that of the rear are, in degrees, of a film whose channels are heard from there
    [(x, y, z on the sphere)]; with none at the rear, its corner is halfway to right behind."""
    round_ = [abs(math.degrees(math.atan2(x, y))) for x, y, z in ways if abs(z) < HIGH]
    side = min((each for each in round_ if 75.0 <= each <= 125.0), key=lambda each: abs(each - 90.0), default=USUAL[0])
    rears = [each for each in round_ if 125.0 < each < 175.0]
    return side, rears[0] if rears else USUAL[1] if side == USUAL[0] else (side + 180.0) / 2.0


# ---- what each ear is given: told by where the sounds are and how loud, not measured
ACROSS = 12.0  # dB a sound right at one ear is quieter at the other
SILENT = -70.0  # scene.py's


def ears(sounds, bass=-100.0):
    """(dB on the left, on the right) of these [(where on the sphere, dB)]: the bass goes to both."""
    left = right = 10.0 ** (bass / 10.0)
    for (x, y, z), level in sounds:
        side = x / max(0.35, math.sqrt(x * x + y * y + z * z))
        power = 10.0 ** (level / 10.0)
        left += power * 10.0 ** (-ACROSS / 10.0 * max(0.0, side))
        right += power * 10.0 ** (-ACROSS / 10.0 * max(0.0, -side))
    return tuple(10.0 * math.log10(max(1e-10, each)) for each in (left, right))


MOST = 16  # channels drawn at once: as many as dome.glsl takes


def sounds(scene, whens):
    """What headphones give at each of those film times: (the channels [(x, y, z on the sphere, dB)], those that are heard, and
    those up high even if they are not: dome.glsl makes room for them; the bass's dB; the dB at the left ear, at the right one)."""
    found = []
    for channels, objects, bass in scene.sources(whens):
        drawn = [(*way, max(level, SILENT)) for way, level in channels]
        drawn = [each for each in drawn if each[3] > SILENT or each[2] >= HIGH]
        drawn = sorted(sorted(drawn, key=lambda each: -each[3])[:MOST])
        heard = [(each[:3], each[3]) for each in drawn if each[3] > SILENT] + [(around(*place), level) for place, level in objects if level > SILENT]
        found.append((drawn, bass, ears(heard, bass)))
    return found


def told(scene, whens):
    """The same as the web page is told it: {"c": the channels, "b": the bass, "e": the ears}, for each, and "r", turns(), when
    those are not the usual ones."""
    here = tuple(round(each, 1) for each in turns(scene.ways()))
    rears = {"r": here} if here != USUAL else {}
    return [{"c": [[*(round(v, 4) for v in each[:3]), round(each[3], 1)] for each in channels], "b": round(bass, 1),
             "e": [round(each, 1) for each in both], **rears} for channels, bass, both in sounds(scene, whens)]


# ---- the camera
class Camera:
    """Where it is seen from: `view`, one of VIEWS, or a (yaw, pitch) of one's own."""

    def __init__(self, view="centre"):
        self.view = view if view in _CAMERAS else VIEWS[0]
        self.yaw, self.pitch = _CAMERAS[self.view]
        sy, cy, sp, cp = math.sin(self.yaw), math.cos(self.yaw), math.sin(self.pitch), math.cos(self.pitch)
        self.right = cy, -sy, 0.0
        self.fore = sy * cp, cy * cp, -sp  # it looks a little down
        self.up = sy * sp, cy * sp, cp
        self.eye = tuple(-DISTANCE * each for each in self.fore)
        self.focal, self.centre_y = _FRAMED.get(self.view, (FOCAL, CENTRE_Y))
        self.size = self.focal / FOCAL  # of all that is drawn, next to the other views
        part = min(1.0, max(0.0, (sp - 0.80) / 0.18))
        self.lying = part * part * (3.0 - 2.0 * part)  # dome.glsl's lying()

    def project(self, x, y, z):
        """(panel x, panel y, how near: 1 at the head)."""
        at = x - self.eye[0], y - self.eye[1], z - self.eye[2]
        right, up, depth = (sum(a * b for a, b in zip(at, way)) for way in (self.right, self.up, self.fore))
        return CENTRE_X + self.focal * right / depth, self.centre_y - self.focal * up / depth, DISTANCE / depth

    def beyond(self, x, y, z=0.0):
        """How far beyond the head something is; less than 0: it is before it."""
        return x * self.fore[0] + y * self.fore[1] + z * self.fore[2]

    def slant(self, x, y):
        """How high a small circle that lies on the disc there is seen, where it is 1 wide."""
        return math.sin(self.pitch) - math.cos(self.pitch) * (self.centre_y - self.project(x, y, 0.0)[1]) / self.focal

    def plane(self):
        """9 numbers, row after row: they turn the panel's (x, y, 1) into (a, b, c), a / c and b / c being where on the disc,
        at the height of the ears, that is."""
        across = [each / self.focal for each in self.right]
        down = [-each / self.focal for each in self.up]
        first = [f - CENTRE_X * a - self.centre_y * d for f, a, d in zip(self.fore, across, down)]
        ray = list(zip(across, down, first))  # each of the ray's x, y and z, of (x, y, 1)
        return [self.eye[k] * high - self.eye[2] * flat for k in (0, 1) for flat, high in zip(ray[k], ray[2])] + list(ray[2])

    def edge(self, count=180):
        """The panel's (x, y) all around what is drawn: the disc, with the marks around it, or the light that lies there, and the dome."""
        found, rim = [], MARKS + (LAID - MARKS) * self.lying
        for k in range(count):
            turn = 2.0 * math.pi * k / count
            found.append(self.project(rim * math.sin(turn), rim * math.cos(turn), 0.0)[:2])
            for up in range(0, 95, 5):
                flat = math.cos(math.radians(up))
                found.append(self.project(flat * math.sin(turn), flat * math.cos(turn), math.sin(math.radians(up)))[:2])
        return found

    def bounds(self, radius, low, high):
        """(left, top, right, bottom) in the panel of what stands on a circle that wide, from one height to the other; the
        ceiling's circle with it, and the dome's top."""
        found = [self.project(radius * math.sin(k / 30.0), radius * math.cos(k / 30.0), z)[:2] for k in range(189) for z in (low, high)]
        if high > 0.0:
            found += [(x, y) for x, y in self.edge() if y < self.centre_y]
        xs, ys = zip(*found)
        return min(xs) - 2.0, min(ys) - 2.0, max(xs) + 2.0, max(ys) + 2.0

    def sides(self):
        """The panel's x of the leftmost and the rightmost point of the disc, and of all that is drawn."""
        disc = [self.project(math.sin(k / 30.0), math.cos(k / 30.0), 0.0)[0] for k in range(189)]
        found = [x for x, _ in self.edge()]
        return min(disc), max(disc), min(found), max(found)


MARKS = 1.07  # how far out the marks of the directions go
LAID = 1.22  # and the light of the channels, seen from above
_BOXES = {}


def box(view):
    """(left, top, width, height) in the panel of all that may be drawn, a ball on the sphere's edge and the listener included."""
    if view not in _BOXES:
        camera = Camera(view)
        found, half = camera.edge(), 0.62 * BALL * camera.size * DISTANCE / (DISTANCE - 1.0)
        half += (1.0 - half) * camera.lying  # from above, the light goes farther out than any ball
        x, y, wide, high = HEADS[camera.view]
        left, top = max(0.0, min(x for x, _ in found) - half), max(0.0, min(y for _, y in found) - half)
        right = min(PANEL_W, max(x for x, _ in found) + half)
        foot = min(PANEL_H, max(y + high, max(y for _, y in found) + half))
        _BOXES[view] = left, top, right - left, foot - top
    return _BOXES[view]


# ---- for dome.glsl
HIGH, TOP = 0.3, 0.9  # from these heights on a channel is one of those up high; is right above the listener
LOFT = math.radians(45.0)  # how high up the circle of those up high is, unless the film has them elsewhere: loft()
TABLE = 1440  # directions there are in its table


def strong(level):
    """0 to 1: how loud that is."""
    return min(1.0, max(0.0, (level + 60.0) / 54.0))


def light(stops, level):
    """(opacity, red, green, blue), 0 to 1, of what is that loud: `stops`: colours.loudness()'s."""
    if level <= SILENT:
        return (0.0, *(c / 255.0 for c in stops[0][2]))
    for (low, faint, dull), (high, strong_, bright) in zip(stops, stops[1:]):
        if level <= high:
            break
    part = min(1.0, (level - low) / (high - low))
    return (faint + (strong_ - faint) * part, *((a + (b - a) * part) / 255.0 for a, b in zip(dull, bright)))


def tone(stops, level):
    """The colour, 0 to 1, of a channel up high that loud: `stops`: colours.heights()'s."""
    if level <= stops[0][0]:
        return tuple(c / 255.0 for c in stops[0][1])
    for (low, dull), (high, bright) in zip(stops, stops[1:]):
        if level <= high:
            break
    part = min(1.0, (level - low) / (high - low))
    return tuple((a + (b - a) * part) / 255.0 for a, b in zip(dull, bright))


def loft(sounds):
    """How high up the circle of a film's channels up high is, in radians: theirs, 45 degrees with most formats, or 30."""
    found = [math.asin(z) for _, _, z, _ in sounds if HIGH <= z <= TOP]
    return sum(found) / len(found) if found else LOFT


def ways(sounds, look):
    """Of each of these channels, 4 numbers one after the other: where on the sphere, and how far round that is, in radians;
    of the glow, its middle on the glass, a little above the disc, and how narrow it is."""
    found = []
    for x, y, z, level in sounds:
        if look == "glow":
            size, up = math.sqrt(x * x + y * y + z * z) or 1.0, math.radians(9.0)
            if z / size < HIGH:
                flat = math.hypot(x, y) or 1.0
                x, y, z, size = x / flat * math.cos(up), y / flat * math.cos(up), math.sin(up), 1.0
            found += [x / size, y / size, z / size, math.radians(8.0 + 14.0 * strong(level)) ** -2]
        else:
            found += [x, y, z, math.atan2(x, y)]
    return found


def sway(when):
    """How far on each of the waves in the curtains is at that film time."""
    return [(speed * when) % (2.0 * math.pi) for speed in (1.7, -1.1, 0.7, -0.8, 1.3)]
