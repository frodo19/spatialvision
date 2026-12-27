"""Whole pictures measured by the box's own libraries: FFmpeg's, which Kodi plays videos with.

A picture of 960 x 540 points takes Python half a second (analysis.py). FFmpeg's filter « lut3d » takes some 10 ms:
it looks each point up in a cube of numbers made here, between the nearest of them. So the analysis over the video
has six times as many points as Python alone could measure.

Not every box has these libraries, nor has a PC: then Filter() raises Missing, and picturepainter.py reads a smaller
picture and measures it as analysis.py does, with the same results.
"""

import ctypes
import glob
import os

import analysis

NAMES = ("libavfilter.so", "/usr/lib/libavfilter.so.*", "/usr/lib/*/libavfilter.so.*")
THREADS = 3  # a fast core is left to Kodi
BGR = 3  # AV_PIX_FMT_BGR24: blue, green, red, a byte each, as capture.py gives them
FAR = 800.0  # steps told for how far a colour is from the edge of a space, for its strongest channel


class Missing(Exception):
    pass


class _Frame(ctypes.Structure):
    """The first members of FFmpeg's AVFrame, the same in all its versions."""

    _fields_ = [("data", ctypes.c_void_p * 8), ("line", ctypes.c_int * 8), ("more", ctypes.c_void_p),
                ("wide", ctypes.c_int), ("high", ctypes.c_int), ("samples", ctypes.c_int), ("format", ctypes.c_int)]


_LIBRARY = None


def _library():
    global _LIBRARY
    if _LIBRARY is None:
        for name in NAMES:
            for path in sorted(glob.glob(name), reverse=True) if "*" in name else (name,):
                try:
                    _LIBRARY = _told(ctypes.CDLL(path))
                    return _LIBRARY
                except (OSError, AttributeError):  # not there, or not all of it
                    continue
        raise Missing("no libavfilter")
    return _LIBRARY


def _told(library):
    p, i, s = ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p
    # Those of libavutil are found through it, which needs them itself.
    for name, gives, takes in (
            ("avfilter_graph_alloc", p, ()), ("avfilter_graph_free", None, (p,)), ("avfilter_graph_parse2", i, (p, s, p, p)),
            ("avfilter_graph_config", i, (p, p)), ("avfilter_graph_get_filter", p, (p, s)),
            ("av_buffersrc_add_frame_flags", i, (p, p, i)), ("av_buffersink_get_frame", i, (p, p)),
            ("av_frame_alloc", p, ()), ("av_frame_unref", None, (p,)), ("av_opt_set_int", i, (p, s, ctypes.c_int64, i))):
        function = getattr(library, name)
        function.restype, function.argtypes = gives, takes
    return library


def copier():
    """A function that copies some lines: (to, bytes from one line to the next there, from, the same there, bytes of a line, lines)."""
    i, p = ctypes.c_int, ctypes.c_void_p
    try:
        copy = _library().av_image_copy_plane
        copy.restype, copy.argtypes = None, (p, i, p, i, i, i)
        return copy
    except (AttributeError, Missing):
        def copy(to, there, points, here, wide, high):
            for line in range(high):
                ctypes.memmove(to + line * there, points + line * here, wide)

        return copy


def splitter(wide, lines):
    """A function that puts apart what `lines` lines of points have, three numbers each: (from, where the first ones go, the second,
    the third). None where these libraries do not have it: they do it as if these were red, green and blue."""
    i, p = ctypes.c_int, ctypes.c_void_p
    try:
        library = _library()
        kind, get, scale = library.av_get_pix_fmt, library.sws_getContext, library.sws_scale
        kind.argtypes, get.restype, get.argtypes = (ctypes.c_char_p,), p, (i,) * 7 + (p,) * 3
        scale.argtypes = p, p, p, i, i, p, p
        its = get(wide, lines, kind(b"rgb24"), wide, lines, kind(b"gbrp"), 0x10, None, None, None)  # SWS_POINT
    except (AttributeError, Missing):
        return None
    if not its:
        return None
    line, each = (i * 4)(3 * wide), (i * 4)(wide, wide, wide)

    def split(points, first, second, third):
        scale(its, (p * 4)(points), line, 0, lines, (p * 4)(second, third, first), each)

    return split


def reads(kind):
    """Whether these libraries, Kodi's own, read pictures of that kind, as "bmp"."""
    try:
        library = _library()
        library.avcodec_find_decoder_by_name.restype = ctypes.c_void_p
        return bool(library.avcodec_find_decoder_by_name(kind.encode()))
    except (Missing, AttributeError):
        return False


class _Graph:
    """Pictures `wide` x `high` through `told`, filters of FFmpeg's."""

    def __init__(self, wide, high, told):
        self.wide, self.high, self._ff = wide, high, _library()
        ff = self._ff
        self._graph = ctypes.c_void_p(ff.avfilter_graph_alloc())
        ff.av_opt_set_int(self._graph, b"threads", min(THREADS, max(1, (os.cpu_count() or 2) - 1)), 0)
        whole = "buffer@in=video_size=%dx%d:pix_fmt=bgr24:time_base=1/25:pixel_aspect=1/1,%s,buffersink@out" % (wide, high, told)
        left, right = ctypes.c_void_p(), ctypes.c_void_p()
        if ff.avfilter_graph_parse2(self._graph, whole.encode(), ctypes.byref(left), ctypes.byref(right)) < 0:
            raise Missing("no such filter")
        if ff.avfilter_graph_config(self._graph, None) < 0:
            raise Missing("a filter does not take this")
        self._in, self._out = (ctypes.c_void_p(ff.avfilter_graph_get_filter(self._graph, name)) for name in (b"buffer@in", b"buffersink@out"))
        self._given, self._made = ctypes.c_void_p(ff.av_frame_alloc()), ctypes.c_void_p(ff.av_frame_alloc())

    def _through(self, data, planes):
        """`planes`: [(bytes a line, lines)] of what comes out, one after the other; None: what _end() makes of it."""
        ff, data = self._ff, bytes(data)
        given, made = _Frame.from_address(self._given.value), _Frame.from_address(self._made.value)
        given.data[0], given.line[0] = ctypes.cast(ctypes.c_char_p(data), ctypes.c_void_p).value, 3 * self.wide
        given.wide, given.high, given.format = self.wide, self.high, BGR
        # It copies them: they are Python's.
        if ff.av_buffersrc_add_frame_flags(self._in, self._given, 0) < 0 or ff.av_buffersink_get_frame(self._out, self._made) < 0:
            raise Missing("a filter gave nothing")
        if planes is None:
            try:
                return self._end(made)
            finally:
                ff.av_frame_unref(self._made)
        found = []
        for k, (line, lines) in enumerate(planes):
            step = made.line[k]
            told = ctypes.string_at(made.data[k], step * lines)
            found.append(told if step == line else b"".join(told[at : at + line] for at in range(0, step * lines, step)))
        ff.av_frame_unref(self._made)
        return found[0] if len(found) == 1 else b"".join(found)


class Filter(_Graph):
    """`cube`: (how many numbers a side, its lines as cube() makes them). Called with a picture `wide` x `high`, gives
    back three numbers a point in the same places: the cube's third, second and first; `after`: what else is done to
    them, as filters of FFmpeg's."""

    def __init__(self, wide, high, cube, folder, after=""):
        path = os.path.join(folder, "colours-%d.cube" % os.getpid())
        with open(path, "w") as file:
            file.write("LUT_3D_SIZE %d\n" % cube[0])
            file.writelines(cube[1])
        try:
            super().__init__(wide, high, "lut3d=file=%s:interp=tetrahedral,%sformat=bgr24" % (path, after and after + ","))
        finally:
            os.unlink(path)

    def __call__(self, data):
        return self._through(data, [(3 * self.wide, self.high)])


class Lesser(_Graph):
    """A picture told with half as many bytes: a brightness for each point, then how blue and how red two by two of them
    are. The video has no more colours than that itself. `small`: as halved() instead, one point in two each way."""

    def __init__(self, wide, high, small=False):
        half = (wide + 1) // 2, (high + 1) // 2
        if small:
            super().__init__(wide, high, "scale=%d:%d:flags=neighbor,format=bgr24" % half)
            self._planes = [(3 * half[0], half[1])]
        else:
            super().__init__(wide, high, "scale=in_range=pc:out_range=pc:out_color_matrix=bt601:flags=area+accurate_rnd+full_chroma_inp,format=yuv420p")
            self._planes = [(wide, high), half, half]

    def __call__(self, data):
        return self._through(data, self._planes)


class _Packet(ctypes.Structure):
    """The first members of FFmpeg's AVPacket, the same in all its versions."""

    _fields_ = [("buf", ctypes.c_void_p), ("pts", ctypes.c_int64), ("dts", ctypes.c_int64), ("data", ctypes.c_void_p), ("size", ctypes.c_int)]


class _Coder:
    """Makes JPEGs of pictures `size` (wide, high). `rough`: from 2, the finest, up."""

    VIDEO, KIND, FULL_RANGE = 0, 7, 12  # AVMEDIA_TYPE_VIDEO, AV_CODEC_ID_MJPEG, AV_PIX_FMT_YUVJ420P

    def __init__(self, ff, size, rough):
        self._ff, p, i, s = ff, ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p
        try:
            for name, gives, takes in (
                    ("avcodec_find_encoder_by_name", p, (s,)), ("avcodec_alloc_context3", p, (p,)), ("avcodec_open2", i, (p, p, p)),
                    ("avcodec_parameters_alloc", p, ()), ("avcodec_parameters_to_context", i, (p, p)), ("avcodec_parameters_free", None, (p,)),
                    ("avcodec_send_frame", i, (p, p)), ("avcodec_receive_packet", i, (p, p)), ("av_packet_alloc", p, ()), ("av_packet_unref", None, (p,)),
                    ("av_opt_set", i, (p, s, s, i))):
                function = getattr(ff, name)
                function.restype, function.argtypes = gives, takes
        except AttributeError:
            raise Missing("no libavcodec")
        codec = ff.avcodec_find_encoder_by_name(b"mjpeg")
        if not codec:
            raise Missing("no such encoder")
        self._codec, about = p(ff.avcodec_alloc_context3(codec)), p(ff.avcodec_parameters_alloc())
        # Its size and its kind are told in a structure that is not the same in all versions: just made, what it does
        # not know is -1 (its kind of points), then -99 twice (its profile, its level), and its size comes next.
        told = (i * 32).from_address(about.value)
        try:
            form, level = next(k for k in range(1, 32) if told[k] == -1), next(k for k in range(1, 30) if told[k] == told[k - 1] == -99)
        except StopIteration:
            raise Missing("another kind of libavcodec")
        told[0], told[1], told[form], told[level + 1], told[level + 2] = self.VIDEO, self.KIND, self.FULL_RANGE, *size
        done = ff.avcodec_parameters_to_context(self._codec, about)
        ff.avcodec_parameters_free(ctypes.byref(about))
        # A large one is made in two halves, at the same time.
        for name, value in (("time_base", "1/25"), ("qmin", rough), ("qmax", rough), ("threads", 2 if size[0] > 960 else 1), ("thread_type", "slice")):
            done = min(done, ff.av_opt_set(self._codec, name.encode(), str(value).encode(), 0))
        if done < 0 or ff.avcodec_open2(self._codec, codec, None) < 0:
            raise Missing("the encoder does not take this")
        self._packet = p(ff.av_packet_alloc())

    def __call__(self, frame):
        ff, packet = self._ff, _Packet.from_address(self._packet.value)
        if ff.avcodec_send_frame(self._codec, frame) < 0 or ff.avcodec_receive_packet(self._codec, self._packet) < 0:
            raise Missing("the encoder gave nothing")
        told = ctypes.string_at(packet.data, packet.size)
        ff.av_packet_unref(self._packet)
        return told


class Jpeg(_Graph):
    """A picture made `size` (wide, high), as a JPEG: some thirty times fewer bytes. `rough`: from 2, the finest, up."""

    def __init__(self, wide, high, size, rough):
        super().__init__(wide, high, "scale=%d:%d:in_range=pc:out_range=pc:out_color_matrix=bt601:flags=area+accurate_rnd+full_chroma_inp,format=yuvj420p" % size)
        self._coder = _Coder(self._ff, size, rough)

    def _end(self, made):
        return self._coder(self._made)

    def __call__(self, data):
        return self._through(data, None)


class Own:
    """A picture in the video's own numbers (capture.Camera's `own`), as a JPEG: it is made of the same three, so there
    is nothing else to do."""

    def __init__(self, wide, high, rough):
        self._size, ff = (wide, high), _library()
        self._coder, self._frame = _Coder(ff, (wide, high), rough), ctypes.c_void_p(ff.av_frame_alloc())

    def __call__(self, data):
        (wide, high), frame = self._size, _Frame.from_address(self._frame.value)
        at = ctypes.cast(ctypes.c_char_p(data), ctypes.c_void_p).value
        for k, (before, line) in enumerate(((0, wide), (wide * high, wide // 2), (wide * high * 5 // 4, wide // 2))):
            frame.data[k], frame.line[k] = at + before, line
        frame.wide, frame.high, frame.format = wide, high, _Coder.FULL_RANGE
        return self._coder(self._frame)


# ---- the cubes: their first number goes with red, which changes first, then green, then blue. A point's number is
# cut down to a whole one by the filter: half a one is added where the nearest is wanted.


def _lines(size, fixed, told):
    """`told`(red, green, blue) for each of the cube's places, as numbers of the video's own once set right (`fixed`:
    the 9 numbers of analysis.fix(), or None): three numbers from 0 to 255, what is over cut off after."""
    m = fixed or (1, 0, 0, 0, 1, 0, 0, 0, 1)
    codes = [255 * k / (size - 1) for k in range(size)]
    reds = [(m[0] * r, m[3] * r, m[6] * r) for r in codes]
    for b in codes:
        for g in codes:
            x, y, z = m[1] * g + m[2] * b, m[4] * g + m[5] * b, m[7] * g + m[8] * b
            for r0, r1, r2 in reds:
                yield "%.6f %.6f %.6f\n" % tuple(v / 255 for v in told(x + r0, y + r1, z + r2))


def right_cube(tables):
    """Red, green and blue set right: sums only, which two numbers a side tell exactly."""
    return 2, _lines(2, tables.right, lambda r, g, b: (r + 0.5, g + 0.5, b + 0.5))


class _Light:
    """Nits of any number of a channel, those below 0 or over 255 too."""

    EACH = 16  # told for each step

    def __init__(self, tables):
        curve, last = analysis.KINDS[tables.kind][0], 255 * self.EACH
        self._nits = [curve(k / last) for k in range(last + 1)]
        self._last = last

    def __call__(self, code):
        return self._nits[min(self._last, max(0, int(code * self.EACH + 0.5)))]


def light_cube(tables, size=25):
    """A point's brightness on the PQ curve, and its strongest channel."""
    nits, (kr, kg, kb) = _Light(tables), analysis.LUMA if tables.wide else analysis.XYZ_709[3:6]
    shown, to_pq = tables._shown, analysis.to_pq
    return size, _lines(size, tables.right, lambda r, g, b: (
        255 * to_pq(shown(kr * nits(r) + kg * nits(g) + kb * nits(b))) + 0.5, max(r, g, b, 0) + 0.5, 0))


def _both(tables, light):
    """What light_cube() told of a picture, as analysis.made() takes it."""
    return {"curve": light[2::3], "strongest": tables.strongest(light[1::3], light[2::3])}


def reach_cube(tables, size=33, over=None):
    """How far inside Rec.709 a colour is, and inside P3: 128 at the edge, less beyond it. `over`: what makes the
    three numbers of it, else these two."""
    nits, m, n = _Light(tables), analysis.TO_709, analysis.TO_P3

    def told(r, g, b):
        r, g, b = nits(r), nits(g), nits(b)
        most = max(r, g, b, 1e-6)
        r, g, b = r / most, g / most, b / most
        return tuple(128 + FAR * (min(k[0] * r + k[1] * g + k[2] * b, k[3] * r + k[4] * g + k[5] * b, k[6] * r + k[7] * g + k[8] * b)
                                  + analysis.BEYOND) for k in (m, n)) + (0,)

    return size, _lines(size, tables.right, told if over is None else lambda r, g, b: over(r, g, b, told))


def _least(tables):
    """The first number of a channel light enough for its colour to be told."""
    return next(code for code, nits in enumerate(tables.told) if nits > analysis.DARK)


def extended_cube(tables):
    """« Couleurs étendues »: how light a point is, then as reach_cube(), inside for one too dark to tell."""
    nits, (kr, kg, kb), least = _Light(tables), analysis.LUMA, _least(tables)
    near = 255 / 32 / 2  # the filter goes from one place of the cube to the next: half of the way there

    def told(r, g, b, reach):
        grey = 255 * analysis._seen(tables._shown(kr * nits(r) + kg * nits(g) + kb * nits(b))) + 0.5
        return (grey,) + (reach(r, g, b)[:2] if max(r, g, b) > least - near else (255, 255))

    return reach_cube(tables, 33, told)


def extended_steps(tables):
    """Then their sum, as Picture.extended() numbers them."""
    greys = tables.GREYS
    beyond = "if(lt(val,128),%d,0)" % greys
    return "lutrgb=r='min(%d,floor(val*%d/255))':g='%s':b='%s',colorchannelmixer=rr=1:rg=1:rb=1" % (greys - 1, greys, beyond, beyond)


def halved(data, wide, high):
    """Every other point of every other line, three numbers each."""
    line = 3 * wide
    lines = b"".join(data[at : at + line] for at in range(0, high // 2 * 2 * line, 2 * line))
    small = bytearray(3 * (wide // 2) * (high // 2))
    for k in range(3):
        small[k::3] = lines[k::6]
    return bytes(small)


class _Far:
    """How far each point's colour goes, as Picture.beyond(), of pictures `wide` x `high`."""

    def __init__(self, tables, wide, high, folder):
        self._reach = Filter(wide, high, reach_cube(tables), folder)
        self._bright = bytes(3 if code >= _least(tables) else 0 for code in range(256))
        self._beyond = bytes(value < 128 for value in range(256))

    def __call__(self, data, strongest):
        told, number = self._reach(data), lambda points: int.from_bytes(points, "little")
        both = number(told[2::3].translate(self._beyond)) + number(told[1::3].translate(self._beyond))
        return (both & number(strongest.translate(self._bright))).to_bytes(len(strongest), "little")


class Eye:
    """Pictures of WIDE x HIGH, each point worked out for what is shown: as picturepainter.Crew, with the box's libraries."""

    WIDE, HIGH = 960, 540

    def __init__(self, tables, far, folder):
        """`far`: whether « Couleurs étendues » is shown."""
        self.wide, self.high, self.tables = self.WIDE, self.HIGH, tables
        self._light, self._extended = Filter(self.wide, self.high, light_cube(tables), folder), None
        self._all = far
        if far and tables.wide:  # else there is nothing beyond Rec.709
            self._extended = Filter(self.wide, self.high, extended_cube(tables), folder, extended_steps(tables))

    def picture(self, data):
        if self._extended:
            whole = analysis.made(self.wide, self.high, self.tables)
            whole._extended = self._extended(data)[2::3]
            return whole
        whole = analysis.made(self.wide, self.high, self.tables, **_both(self.tables, self._light(data)))
        if self._all:
            whole._extended = whole.curve().translate(self.tables._greys)
        return whole

    def glance(self, picture):
        """About how light it is, from 0 to 1."""
        if picture._curve:
            return analysis.glanced(picture.curve(), 255)
        greys = self.tables.GREYS
        return analysis.glanced(picture._extended, greys, bytes(value % greys for value in range(256)))

    def rest(self, data, picture):
        """What Half needs of it: all of it, if how light it is was not worked out."""
        return halved(data, self.wide, self.high) if picture._curve else data


class Half:
    """All that is measured of a picture, of half as wide and as high a one."""

    def __init__(self, tables, colours, folder):
        size = self.wide, self.high = Eye.WIDE // 2, Eye.HIGH // 2
        self.tables, self._colours, self._folder, self._whole = tables, colours, folder, None
        self._light, self._right = Filter(*size, light_cube(tables), folder), Filter(*size, right_cube(tables), folder)
        self._far = _Far(tables, *size, folder) if colours and tables.wide else None

    def light(self, data):
        """How light each point of a whole one is, and its strongest channel."""
        if not self._whole:
            self._whole = Filter(Eye.WIDE, Eye.HIGH, light_cube(self.tables), self._folder)
        light = _both(self.tables, self._whole(data))
        return light["curve"], light["strongest"]

    def picture(self, half):
        right = self._right(half)
        small = analysis.made(self.wide, self.high, self.tables, r=right[2::3], g=right[1::3], b=right[0::3], **_both(self.tables, self._light(half)))
        if self._colours:
            small._beyond = self._far(half, small.strongest()) if self._far else bytes(small.count)
        return small
