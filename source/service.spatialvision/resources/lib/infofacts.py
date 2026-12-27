"""« Infos de lecture »: what Kodi tells of the video that plays, of its sound, of what goes out by HDMI and of the box, and how it
is written, over the video (infosheet.py) as on the web page (web.py).

Kodi for these boxes has a label for each, Player.Process(...); another may have only some, or none: what is not told is left
out, nothing is made up. Those of the picture's light are read as the picture's analysis does (picturefacts.py).
"""

import collections
import json
import math
import re

import capture
import picturefacts
import tongues
from picturefacts import _number
from scopes import Words

PROCESS = (
    "amlogic.displaymode", "amlogic.dv.backend", "amlogic.dv.target.max.nits", "amlogic.eoft_gamut", "amlogic.pixformat", "amlogic.video.fps.info", "amlogic.vs10.mode",
    "audio.dialnorm.plain", "audio.live.bit.rate", "audio.object.count", "audio.object.layout", "audio.queue.data.level", "audio.queue.level",
    "video.active.picture", "video.color.range", "video.dovi.bl.present", "video.dovi.dual.track", "video.dovi.el.present", "video.dovi.l1.avg.pq", "video.dovi.l1.max.pq", "video.dovi.l1.min.pq",
    "video.dovi.l1.avg.nits", "video.dovi.l1.max.nits", "video.dovi.l1.min.nits", "video.dovi.l5.auto", "video.dovi.level", "video.dovi.rpu.present", "video.dovi.source.max.pq", "video.dovi.source.min.pq",
    "video.dovi.version.major", "video.dovi.version.minor", "video.hdmi.output", "video.hdr.has.cll", "video.hdr.has.mdcv", "video.live.bit.rate", "video.queue.data.level", "video.queue.level", "video.vpmode",
    "audiobedobjects", "audiobedlayout", "audiodialnorm", "audiodialoguelevel", "audiosourceformat", "videooutputhdrtype", "videolivebitrate", "audiolivebitrate", "videoqueuelevel", "videoqueuedatalevel", "audioqueuelevel", "audioqueuedatalevel", "videodecoder", "deintmethod", "videofps", "videodar", "audiodecoder", "audiochannels", "audiosamplerate", "audiobitspersample",
)
NAMES = tuple("Player.Process(%s)" % name for name in dict.fromkeys(picturefacts.FIXED + PROCESS)) + (
    "System.CPUTemperature", "System.CpuUsage", "System.Memory(used.percent)", "System.ScreenResolution", "Player.CacheLevel", "Player.Time(hh:mm:ss)", "Player.Duration(hh:mm:ss)",
    "VideoPlayer.VideoCodec", "VideoPlayer.HdrType", "VideoPlayer.VideoBitrate", "VideoPlayer.AudioCodec", "VideoPlayer.AudioChannels", "VideoPlayer.AudioLanguage", "VideoPlayer.AudioBitrate", "VideoPlayer.SubtitlesLanguage",
)
VIDEO = {"hevc": "HEVC", "h264": "H.264", "avc1": "H.264", "av1": "AV1", "vp9": "VP9", "vp8": "VP8", "mpeg2video": "MPEG-2", "mpeg1video": "MPEG-1", "mpeg4": "MPEG-4", "vc1": "VC-1", "wvc1": "VC-1", "wmv3": "WMV"}
CHIP = {"h264": "H.264", "h265": "H.265", "vp9": "VP9", "av1": "AV1", "mpeg2": "MPEG-2", "mpeg4": "MPEG-4", "vc1": "VC-1", "avs2": "AVS2"}  # what the chip's decoders are called
SOUND = {  # as Kodi calls them -> as they are written
    "truehd_atmos": "TrueHD Atmos", "truehd": "Dolby TrueHD", "eac3_ddp_atmos": "DD+ Atmos", "eac3_atmos": "DD+ Atmos",
    "eac3": "Dolby Digital Plus", "ac3": "Dolby Digital", "dtshd_ma_x_imax": "DTS:X IMAX", "dtshd_ma_x": "DTS:X", "dtshd_ma": "DTS-HD MA",
    "dtshd_hra": "DTS-HD HRA", "dca": "DTS", "dts": "DTS", "flac": "FLAC", "aac": "AAC", "opus": "Opus", "vorbis": "Vorbis", "mp3": "MP3", "alac": "ALAC",
}
WHOLE = ("truehd", "dtshd_ma", "flac", "alac", "pcm")  # nothing of the sound is lost in those: how fine it is means something
CHANNELS = {1: ("1.0", "FC"), 2: ("2.0", "FL FR"), 3: ("2.1", "FL FR LFE"), 6: ("5.1", "FL FR FC LFE SL SR"), 7: ("6.1", "FL FR FC LFE BC SL SR"), 8: ("7.1", "FL FR FC LFE BL BR SL SR")}
SPACES = {"bt2020": "BT.2020", "bt709": "BT.709", "bt470bg": "BT.601", "smpte170m": "BT.601", "smpte240m": "BT.601"}
CURVES = {"pq": "PQ (ST 2084)", "hlg": "HLG", "sdr": "BT.1886"}
PAST = 60  # seconds of the video's bitrate that are shown
SETTLED = 4.0  # seconds after a start, a jump or a pause in which frames not shown mean nothing
FRESH = 5.0  # seconds a frame that was dropped counts for how smooth it is now
LIVE = capture.LIVE  # x86 (LibreELEC): what CB1 and Kodi tell, not what the Amlogic chip does
WORDS = {
    "picture": 32637, "definition": 32668, "sound": 32669, "rate": 32670, "playback": 32665, "smooth": 32671, "held": 32672, "dropping": 32673,
    "going": 32674, "lost_one": 32679, "lost_many": 32680, "avg": 32681, "average": 32682, "profile_n": 32683, "fps": 32684, "object_one": 32685,
    "object_many": 32686, "bits": 32687, "video": 32688, "output": 32689, "metadata": 32690, "system": 32691, "codec": 32692, "decoder": 32693,
    "hardware": 32694, "software": 32695, "colours": 32481, "track": 32696, "aspect": 32697, "bars": 32698, "none": 32699, "sides": 32700, "active": 32479,
    "detection": 32701, "deinterlacing": 32702, "by_hardware": 32703, "by_software": 32704, "on": 32705, "off": 32706, "on_f": 32707, "off_f": 32708,
    "mode": 32709, "at_hz": 32710, "signal": 32711, "rgb": 32712, "transport": 32713, "tunnel": 32714, "eotf": 32715, "dv_standard": 32716, "vp": 32717,
    "raised": 32718, "module": 32719, "target": 32720, "untold_f": 32721, "untold_many": 32723, "content": 32724, "resolution": 32725, "sound_rate": 32726,
    "channels": 32727, "way": 32728, "direct": 32729, "decoded": 32730, "dialogue": 32731, "dialogue_applied": 32732, "audio": 32616, "subtitles": 32733,
    "min": 32734, "mean": 32735, "max": 32736, "picture_code": 32737, "source": 32738, "source_code": 32739, "mastering": 32478, "layers": 32740,
    "level": 32741, "curve": 32590, "primaries": 32742, "range": 32743, "range_tv": 32744, "range_pc": 32745, "processor": 32746, "memory": 32747,
    "cache": 32748, "video_queue": 32749, "video_data": 32750, "audio_queue": 32751, "audio_data": 32752, "shown": 32753, "per_second": 32754,
    "link": 32967, "link_bits": 32968, "title": 32667, "infos": 32664, "nothing": 32778, "temperature": 32777,
}
CELLS = ("kind", "size", "sound", "rate", "goes")  # which each of the five large ones is, in Text.cells()'s order
OUT = (("DV", "Dolby Vision"), ("DOLBY", "Dolby Vision"), ("HDR10", "HDR10"), ("HLG", "HLG"), ("SDR", "SDR"))  # what goes out, by how Kodi's word for it begins


def ask(names=NAMES):
    """{name: what Kodi says}, all in one go."""
    import xbmc

    request = {"jsonrpc": "2.0", "id": 1, "method": "XBMC.GetInfoLabels", "params": {"labels": list(names)}}
    return json.loads(xbmc.executeJSONRPC(json.dumps(request))).get("result") or {}


def _seconds(text):
    parts = text.split(":")
    return sum(int(part) * 60 ** k for k, part in enumerate(reversed(parts))) if all(part.isdigit() for part in parts) else None


def _part(text):
    """"34%" or "100": 34, 100; None if not told."""
    found = re.match(r"\s*(-?\d+)", text)
    return min(100, max(0, int(found.group(1)))) if found else None  # "-3", as Kodi sometimes has it: 0


def _live(text):
    """Kodi's own live bitrate, as "15.42 Mb/s" or "640.00 Kb/s", in Mb/s; 0 if not told."""
    found = re.match(r"\s*(\d[\d,]*(?:\.\d+)?)\s*([KkMm])b/s", text or "")  # "4,060 Kb/s": the comma is the thousands'
    if not found:
        return 0.0
    return float(found.group(1).replace(",", "")) * (1.0 if found.group(2) in "Mm" else 0.001)


def read(told, sure=True):
    """The facts, from ask()'s: numbers and names the same in every language, those not told left out."""
    label = lambda name: (told.get(name) or "").strip()  # noqa: E731
    # A Kodi without such a label gives its own text back: nothing told
    p = lambda name: "" if label("Player.Process(%s)" % name) == "Player.Process(%s)" % name else label("Player.Process(%s)" % name)  # noqa: E731
    light = picturefacts.read(label)
    dovi = light.get("dovi")
    name, _, also = light["name"].partition(" · ")
    f = {"name": name, "curve": light["curve"], "size": light.get("points"), "dolby": bool(dovi)}

    def put(name, value):
        if value not in (None, "", 0, 0.0):
            f[name] = value

    put("also", also)  # HDR10+, in a video that has it beside Dolby Vision
    # The video, and how it is decoded
    codec = label("VideoPlayer.VideoCodec").lower()
    put("codec", VIDEO.get(codec, codec.upper()))
    put("bits", int(_number(p("video.bit.depth"))))
    decoder = p("videodecoder")
    if decoder.startswith("am-"):
        f["decoder"], f["chip"] = "AML-" + CHIP.get(decoder[3:], decoder[3:].upper()), True
    elif decoder:
        # on x86 Kodi names the way in: ff-hevc-vaapi is the graphics chip, ff-hevc the processor
        f["decoder"], f["chip"] = decoder, bool(re.search(r"vaapi|vdpau|nvdec|cuvid|dxva|d3d11|videotoolbox|mediacodec|vulkan|drm", decoder, re.I))
    space = p("video.color.primaries").lower()
    put("space", SPACES.get(space, "" if space in ("unknown", "unspecified") else space.upper()))
    put("fps", _number(p("videofps")))
    put("deinterlacing", {"hardware": "by_hardware", "none": "", "unknown": ""}.get(p("deintmethod").lower(), "by_software" if p("deintmethod") else ""))
    mode = re.match(r"(\d+)x(\d+)([pi])\D*([\d.]+)", p("amlogic.displaymode")) or re.match(r"(\d+)x(\d+)(i?)\D*([\d.]+)", label("System.ScreenResolution"))
    lines = 2160
    if mode:
        lines = int(mode.group(2))
        f["mode"] = ["%d%s" % (lines, mode.group(3) or "p"), float(mode.group(4))]
    _framed(f, p, dovi, lines)
    # What goes out
    signal = p("amlogic.pixformat") or p("video.hdmi.output")
    depth, form = re.search(r"(\d+)-bit", signal), re.search(r"RGB|YUV ?4\d\d|4:\d:\d", signal)
    if form:
        digits = "".join(re.findall(r"\d", form.group())) if form.group() != "RGB" else ""
        f["signal"] = ["YCbCr " + ":".join(digits) if digits else "RGB", int(depth.group(1)) if depth else 0]
    eotf = p("amlogic.eoft_gamut")
    if eotf.startswith("DV"):
        f["transport"] = "tunnel" if "std" in eotf.lower() else "Dolby Vision LL"
    put("eotf", "dv_standard" if eotf.lower().startswith("dv-std") else re.sub(r"BT\.?2020n?c?", "BT.2020", eotf).replace("DV-LL", "DV LL").replace(" default", ""))
    vs10 = p("amlogic.vs10.mode")
    if vs10:
        f["vs10"] = "" if vs10.lower() in ("bypass", "off", "none", "disabled") else vs10
    put("becomes", _becomes(name, (dovi or {}).get("made"), *((eotf, vs10) + _cb1_out(p)) if sure else ()))
    if p("video.vpmode"):
        f["vp"] = p("video.vpmode").lower() not in ("0", "off", "false", "no", "none", "disabled", "inactive")
    # Its light, as told once for all of it, and picture after picture
    if dovi:
        _dolby(f, p, dovi, light)
    if p("video.hdr.has.mdcv") == "1" or _number(p("video.hdr.max.lum")):
        put("hdr10", [_number(p("video.hdr.min.lum")), _number(p("video.hdr.max.lum"))])
    if f["curve"] != "sdr" and p("video.hdr.has.cll"):
        f["hdr10_cll"] = [_number(p("video.hdr.max.cll")), _number(p("video.hdr.max.fall"))]
    put("primaries", light.get("primaries"))
    _cb1(f)  # what only the CB1 build tells, where Kodi tells nothing
    put("range", {"tv": "range_tv", "limited": "range_tv", "pc": "range_pc", "full": "range_pc"}.get(p("video.color.range").lower()))
    _sound(f, p, label)
    # The box
    temperature = re.match(r"(-?\d+)\s*(°?[CFK])", label("System.CPUTemperature"))
    if temperature:
        f["temperature"] = "%s %s" % temperature.groups()
    put("cores", [round(float(part)) for part in re.findall(r"#\d+:\s*([\d.]+)%", label("System.CpuUsage"))])
    for name, part in (("memory", label("System.Memory(used.percent)")), ("cache", label("Player.CacheLevel")), ("video_queue", p("video.queue.level") or p("videoqueuelevel")), ("video_data", p("video.queue.data.level") or p("videoqueuedatalevel")),
                       ("audio_queue", p("audio.queue.level") or p("audioqueuelevel")), ("audio_data", p("audio.queue.data.level") or p("audioqueuedatalevel"))):
        if _part(part) is not None:
            f[name] = _part(part)
    # From one second to the next
    frames = re.match(r"(\d+) - (\d+) - (\d+)", p("amlogic.video.fps.info"))
    if frames:
        f["frames"] = [int(count) for count in frames.groups()]  # those that came, those shown, those dropped, in a second
    put("rate_told", _number(label("VideoPlayer.VideoBitrate")) / 1e3)
    # The player's live bitrate; where this Kodi has none (LibreELEC x86), the video's own, as it tells it
    put("rate", _number(p("video.live.bit.rate")) / 1e6 or _live(p("videolivebitrate")) or f.get("rate_told", 0))
    put("time", _seconds(label("Player.Time(hh:mm:ss)")))
    put("length", _seconds(label("Player.Duration(hh:mm:ss)")))
    return f


def _cb1_out(p):
    """What goes out, in the words of the CB1 build. Kodi's label of it (videooutputhdrtype) is what the box does, and it comes alone when
    it tells something; the panel's own (DV.SignalIntent, DV.Mode) say what CB1 itself made of the video, and are only the fallback."""
    kodi = p("videooutputhdrtype")
    if kodi:
        return (kodi,)
    try:
        import xbmc
    except ImportError:
        return ()
    told = lambda name: (xbmc.getInfoLabel("Window(playerprocessinfo).Property(DV.%s)" % name) or "").strip()  # noqa: E731
    told = {name: "" if text.startswith("Window(") else text for name, text in ((name, told(name)) for name in ("SignalIntent", "SignalDisplay", "Mode"))}
    sig, mode = (told["SignalIntent"] + " " + told["SignalDisplay"]).lower(), told["Mode"].lower()
    if "tv-led" in sig or "lldv" in sig:
        return ("Dolby Vision",)
    if "dolby" in mode and "native" not in mode and "natív" not in mode:
        return ("Dolby Vision",)
    return tuple(word for word in ("HDR10", "SDR", "HLG") if word.lower() in mode)[:1]


def _becomes(name, made, *out):
    """What the box makes of a video of that kind, "" if it goes out as it is: HDR10+ made Dolby Vision by Kodi, or anything by
    the chip. `out`: Kodi's words for what goes out, the first that says something."""
    if made:
        return "Dolby Vision"
    found = next((kind for word in out for mark, kind in OUT if word.upper().startswith(mark)), "")
    return "" if found == name.rstrip("+") else found  # what HDR10+ adds is sent beside it: to be used or not


def _framed(f, p, dovi, lines):
    """The shape of the picture without its black bars, and how high those are, in lines of what goes out."""
    try:
        seen = json.loads(p("video.active.picture") or "{}")
        left, top, right, bottom = (float(seen[side]) for side in ("left", "top", "right", "bottom")) if seen.get("valid") else (0, 0, 0, 0)
        wide, high = float(seen.get("width") or 1920), float(seen.get("height") or 1080)
    except (ValueError, TypeError, KeyError):
        left = top = right = bottom = 0
    if right - left > 0 and bottom - top > 0:
        f["aspect"] = (right - left) / (bottom - top)
        up, down, one, other = (round(part * lines / high) for part in (top, high - bottom, left, wide - right))
        f["bars"] = [up, down] if up > 2 or down > 2 else [one, other, "sides"] if one > 2 or other > 2 else []
    elif _number(p("videodar")):
        f["aspect"] = _number(p("videodar"))
    if dovi and dovi.get("active"):  # Dolby Vision's own count, of the video's lines
        f["active"] = dovi["active"]
        up, down = (int(_number(p("video.dovi.l5.%s.offset" % side))) for side in ("top", "bottom"))
        if up or down:
            f["bars"], f["aspect"] = [up, down], dovi["active"][0] / dovi["active"][1]


def _dolby(f, p, dovi, light):
    f["profile"] = " ".join(filter(None, (dovi.get("profile"), dovi.get("layer"))))
    f["made"] = bool(dovi.get("made"))
    if dovi.get("to"):
        f["profile_to"] = dovi["to"]
    version = re.match(r"(V?)CM\s*v?([\d.]+)\s*(\S*)", p("video.dovi.meta.version"))
    if version:
        f["version"], f["version_kind"], f["raised"] = "CM v" + version.group(2), version.group(3), bool(version.group(1))
    f["layers"] = [[name, p("video.dovi.%s.present" % key) == "1"] for name, key in (("BL", "bl"), ("EL", "el"), ("RPU", "rpu"))]
    for name, key in (("level", "video.dovi.level"), ("track", "video.dovi.dual.track"), ("module", "amlogic.dv.backend")):
        if p(key) not in ("", "0"):
            f[name] = p(key)
    if dovi.get("layer"):
        f["layer"] = dovi["layer"]
    if p("video.dovi.version.major") not in ("", "0"):
        f["module_version"] = "%s.%s" % (p("video.dovi.version.major"), p("video.dovi.version.minor") or "0")
    f["target"] = _number(p("amlogic.dv.target.max.nits"))
    if p("video.dovi.l5.auto"):
        f["detection"] = p("video.dovi.l5.auto") == "1"
    codes, nits = ([_number(p("video.dovi.l1.%s.%s" % (which, how))) for which in ("min", "avg", "max")] for how in ("pq", "nits"))
    if codes[2]:
        f["l1"], f["l1_code"] = [picturefacts.from_pq(code / 4095) for code in codes], codes
    elif nits[2]:
        f["l1"] = nits
    if _number(p("video.dovi.source.max.nits")):
        f["origin"] = [_number(p("video.dovi.source.%s.nits" % which)) for which in ("min", "max")]
    if _number(p("video.dovi.source.max.pq")):
        f["origin_code"] = [_number(p("video.dovi.source.%s.pq" % which)) for which in ("min", "max")]
    if p("video.dovi.has.l6") == "1":
        if _number(p("video.dovi.l6.max.lum")):
            f["l6"] = [_number(p("video.dovi.l6.%s.lum" % which)) for which in ("min", "max")]
        f["l6_cll"] = [_number(p("video.dovi.l6.max.%s" % which)) for which in ("cll", "fall")]


def _cb1_dolby(f, told, pair):
    """Dolby Vision, as the CB1 build tells it: the profile and its enhancement layer, the metadata's version and level, the light of the
    frame (L1), the mastering display and the brightest light of the film (L6), and the active picture (L5). What is not told yet."""
    if any(told.get(key) for key in ("BL", "EL", "RPU")):
        f["layers"] = [[key, told.get(key, "").lower() in ("yes", "igen", "true")] for key in ("BL", "EL", "RPU")]
    profile = told.get("Profile", "")[:1]
    if profile.isdigit() and not f.get("profile"):
        layer = "FEL" if "FEL" in told.get("FEL", "").upper() and "MEL" not in told.get("FEL", "").upper() else "MEL" if "MEL" in told.get("FEL", "").upper() else ""
        f["profile"] = (profile + " " + layer).strip() if profile == "7" else profile
    version = re.match(r"CM\s*v?([\d.]+)(?:\s*\(CM\s*([\d.]+)\s*added\))?", told.get("CM", ""))
    if version and not f.get("version"):
        if version.group(2):
            f["version"], f["raised"] = "CM v%s" % (version.group(2) if "." in version.group(2) else version.group(2) + ".0"), True
            f["version_kind"] = ""
            f["version_from"] = version.group(1)
        else:
            f["version"], f["raised"] = "CM v" + version.group(1), False
    if told.get("Level", "").isdigit() and not f.get("level"):
        f["level"] = told["Level"]
    nits, codes = pair(told.get("L1Nits", "").replace("|", "/")), pair(told.get("L1PQ", "").replace("|", "/"))
    if len(nits) == 3 and nits[1] and not f.get("l1"):  # told as the least, the most, the average
        f["l1"] = [nits[0], nits[2], nits[1]]
        if len(codes) == 3:
            f["l1_code"] = [codes[0], codes[2], codes[1]]
    mastering = pair(told.get("Mastering", "").replace("|", "/"))
    if len(mastering) == 2 and mastering[0] and not f.get("l6"):
        f["l6"] = [mastering[1], mastering[0]]
    cll = pair(told.get("CLL", "").replace("|", "/"))
    if len(cll) == 2 and cll[0] and not f.get("l6_cll"):
        f["l6_cll"] = cll
    edges = pair(told.get("L5", "").replace("|", "/"))  # the left, right, top and bottom of what is not black
    if len(edges) == 4 and f.get("size") and not f.get("active"):
        left, right, top, bottom = (int(each) for each in edges)
        wide, high = f["size"][0] - left - right, f["size"][1] - top - bottom
        if wide > 0 and high > 0:
            f["active"] = [wide, high]
            if top > 2 or bottom > 2:
                f["bars"], f["aspect"] = [top, bottom], wide / high


def _cb1(f):
    """What the CB1 build of LibreELEC tells in its window properties (picturefacts.cb1()) and Kodi has no label for: the bit depth, the
    primaries and range, the light of HDR10 (MaxCLL, MaxFALL, the mastering display) and the frames dropped. Only what is not told yet."""
    try:
        import xbmc
    except ImportError:
        return
    told = {}
    for name in ("SourceBits", "SourceColour", "SourceLight", "SourceMastering", "DroppedSkipped",
                 "Profile", "FEL", "Level", "CM", "L1Nits", "L1PQ", "Mastering", "CLL", "L5", "BL", "EL", "RPU", "LinkFormat", "LinkType", "MinimumLinkBits"):
        text = (xbmc.getInfoLabel("Window(playerprocessinfo).Property(DV.%s)" % name) or "").strip()
        if text and not text.startswith("Window(") and text != "N/A":
            told[name] = text
    pair = lambda text: [_number(part.replace("nits", "").replace("%", "")) for part in text.split("/")]  # noqa: E731
    if told.get("SourceBits") and not f.get("bits"):
        f["bits"] = int((re.search(r"\d+", told["SourceBits"]) or re.search(r"0", "0")).group())
    colour = [part.strip() for part in told.get("SourceColour", "").split("·")]
    if colour and colour[0]:
        if not f.get("space"):
            f["space"] = colour[0]
        if not f.get("primaries") and f["curve"] != "sdr":
            f["primaries"] = colour[0]
        word = colour[-1].lower() if len(colour) > 2 else ""
        if word and not f.get("range"):
            f["range"] = "range_tv" if word.startswith(("korl", "limit")) else "range_pc" if word.startswith(("teljes", "full")) else None
            if not f["range"]:
                del f["range"]
    if f["dolby"]:
        _cb1_dolby(f, told, pair)
    if f["curve"] != "sdr":
        light, mastering = pair(told.get("SourceLight", "")), pair(told.get("SourceMastering", ""))
        if len(light) == 2 and light[0] and not f.get("hdr10_cll"):
            f["hdr10_cll"] = light
        if len(mastering) == 2 and mastering[0] and not f.get("hdr10") and f.get("l6") != [mastering[1], mastering[0]]:  # not twice
            f["hdr10"] = [mastering[1], mastering[0]]  # told as the most, then the least
    link = told.get("LinkFormat", "")  # what goes out on the cable: "RGB 4:4:4 · 12-bit"
    form, depth = re.search(r"RGB|YUV ?4\d\d|YCbCr ?4\d\d|4:\d:\d", link), re.search(r"(\d+)-bit", link)
    if form and not f.get("signal"):
        digits = "".join(re.findall(r"\d", form.group())) if form.group() != "RGB" else ""
        f["signal"] = ["YCbCr " + ":".join(digits) if digits else "RGB", int(depth.group(1)) if depth else 0]
    if told.get("LinkType"):
        f["link"] = told["LinkType"]
    bits = re.match(r"(\d+)-bit", told.get("MinimumLinkBits", ""))
    if bits:
        f["link_bits"] = int(bits.group(1))
    dropped = pair(told.get("DroppedSkipped", ""))
    if len(dropped) == 2:
        f["dropped"] = int(dropped[0] + dropped[1])


def _sound(f, p, label):
    codec = label("VideoPlayer.AudioCodec").lower()
    if not codec:
        return
    kind = "pcm" if codec.startswith("pcm") else codec
    f["sound"] = SOUND.get(kind, "PCM" if kind == "pcm" else codec.upper())
    count = int(_number(label("VideoPlayer.AudioChannels")))
    if count in CHANNELS:
        f["speakers"] = CHANNELS[count][0]
    names = p("audiochannels").replace(",", " ").split()
    if names and "RAW" not in names and "UNKNOWN" not in names:
        f["channels"] = " ".join(names)
    elif count in CHANNELS:  # sent on as it is, Kodi does not name them: those of such a sound
        f["channels"] = CHANNELS[count][1]
    objects = int(_number(p("audio.object.count")) or _number(p("audiobedobjects")))
    if objects:
        f["objects"] = objects
        bed = " + ".join(part.strip() for part in (p("audio.object.layout") or p("audiobedlayout")).split("+") if part.strip() and "object" not in part.lower())
        if bed:
            f["bed"] = bed
    if kind.startswith(WHOLE) and _number(p("audiobitspersample")):
        f["sound_bits"] = int(_number(p("audiobitspersample")))
    source = p("audiosourceformat")  # "24-bit / 48 kHz": what the sound is, not the 8 bits of the frames it is sent in
    depth = re.search(r"(\d+)-bit", source)
    if depth:
        f["sound_bits"] = int(depth.group(1))
    hertz = _number(p("audiosamplerate"))
    if hertz:
        f["hertz"] = hertz / 1000
    if p("audiodecoder"):
        f["direct"] = p("audiodecoder").startswith("pt-")
    if _live(p("audiolivebitrate")) or _number(p("audio.live.bit.rate")):
        f["sound_rate"] = _number(p("audio.live.bit.rate")) / 1e6 or _live(p("audiolivebitrate"))
    if _number(label("VideoPlayer.AudioBitrate")):
        f["sound_told"] = _number(label("VideoPlayer.AudioBitrate")) / 1e3
    spoken = re.findall(r"(-?\d+) ?dB", p("audio.dialnorm.plain") or p("audiodialoguelevel") or p("audiodialnorm"))
    if spoken:
        f["dialogue"] = [int(each) for each in spoken[:2]]
    for name, key in (("language", "AudioLanguage"), ("subtitles", "SubtitlesLanguage")):
        if label("VideoPlayer." + key) not in ("", "und"):
            f[name] = label("VideoPlayer." + key)


class Watch:
    """What only shows with time: the video's bitrate over the last minute, its average, the frames dropped."""

    def __init__(self):
        self.rates = collections.deque(maxlen=PAST + 1)
        self._sums = {"rate": [0.0, 0], "sound_rate": [0.0, 0]}  # those seen so far, how many
        self._count = None  # the frames lost, as the build counts them
        self.lost, self._quiet, self._dropped = 0, None, None  # until when those mean nothing; when the last was
        self._seen = None  # (the video's time, when, whether it was held)

    def add(self, f, held, at):
        """read()'s, a second later: with "rates", "average", "lost" and how it "goes"."""
        time, frames = f.get("time", 0), f.get("frames")
        if self._seen is None or held != self._seen[2] or abs(time - self._seen[0] - (0 if held else at - self._seen[1])) > 2.5:
            self._quiet = at + SETTLED
        self._seen = time, at, held
        if not held:
            if f.get("rate"):
                self.rates.append(round(f["rate"], 2))
            for name, seen in self._sums.items():
                if f.get(name):
                    seen[0] += f[name]
                    seen[1] += 1
            if frames and at > self._quiet and frames[2] and frames[0]:
                self.lost, self._dropped = self.lost + frames[2], at
        found = dict(f, rates=list(self.rates), goes="held" if held else "going")
        if "dropped" in f and not frames:  # told by the build as a count since the video began
            if self._count is not None and f["dropped"] > self._count:
                self._dropped = at
            self._count = f["dropped"]
            found["lost"] = f["dropped"]
            if not held:
                found["goes"] = "dropping" if self._dropped is not None and at - self._dropped < FRESH else "smooth"
        if frames:
            found["lost"] = self.lost
            if not held:
                found["goes"] = "dropping" if self._dropped is not None and at - self._dropped < FRESH else "smooth"
        for name, told, mean in (("rate", "rate_told", "average"), ("sound_rate", "sound_told", "sound_mean")):
            total, many = self._sums[name]
            if f.get(told) or many > 4:  # the file's own word for it first, else what was seen
                found[mean] = f.get(told) or total / many
        return found


def _row(key, name, value="", more="", badge="", **others):
    """`key`: which row it is, the same in every language: a web page keeps by it what was chosen (infos.js, SECTIONS). `value` in
    bright letters, then `more` in soft ones. `others`: "dot" (whether it is on), "bar" (in %), "tags", "three" values in columns,
    "cores"."""
    return dict(others, key=key, name=name, badge=badge, value=value, more=more)


def example():
    """What a video could tell: for the settings' window, where the panel is seen without one (colourwindow.py)."""
    rates = [round(52 + 9 * math.sin(k / 5.0) + 5 * math.sin(k / 1.9), 1) for k in range(PAST + 1)]
    return {
        "name": "Dolby Vision", "curve": "pq", "size": [3840, 2160], "dolby": True, "codec": "HEVC", "bits": 10, "decoder": "AML-H.265", "chip": True, "space": "BT.2020",
        "fps": 23.976, "mode": ["2160p", 23.976], "aspect": 2.39, "bars": [277, 277], "active": [3840, 1606], "signal": ["RGB", 8], "transport": "tunnel",
        "eotf": "dv_standard", "vs10": "Dolby Vision", "profile": "8.1", "version": "CM v4.0", "layers": [["BL", True], ["EL", False], ["RPU", True]], "level": "6",
        "target": 1000.0, "l1": [0.0004, 4.2, 612.0], "l1_code": [16.0, 1050.0, 2890.0], "origin": [0.0001, 1000.0], "origin_code": [7.0, 3079.0],
        "l6": [0.0001, 1000.0], "l6_cll": [1000.0, 210.0], "hdr10": [0.0001, 1000.0], "hdr10_cll": [1000.0, 210.0],
        "sound": "TrueHD Atmos", "speakers": "7.1", "channels": "FL FR FC LFE BL BR SL SR", "objects": 11, "bed": "LFE", "sound_bits": 24, "hertz": 48.0,
        "direct": True, "sound_rate": 4.12, "sound_mean": 4.31, "dialogue": [-27, -27], "language": "eng", "subtitles": "fre",
        "temperature": "46 °C", "cores": [26, 9, 12, 16, 15, 20], "memory": 34, "cache": 100, "video_queue": 99, "video_data": 99, "audio_queue": 99, "audio_data": 83,
        "frames": [24, 24, 0], "rate": rates[-1], "rates": rates, "average": 52.4, "goes": "smooth", "lost": 0, "time": 2538, "length": 7424,
    }


def _to(own, now):
    """What the video has, then what the box makes of it."""
    return "%s → %s" % (own, now) if now else own


class Text:
    """Those facts written in the language `say` speaks (words.sayer())."""

    def __init__(self, say, language="en"):
        self._say, self.language, self.words = say, language, Words({}, language)

    def __call__(self, name, *values):
        text = self._say(WORDS[name])
        return text % values if values else text

    def count(self, one, many, number):
        return self(one if number == 1 or number == 0 and self.language == "fr" or self.language == "hu" else many, number)

    def number(self, value, digits=0):
        """With no more digits than it needs."""
        text = self.words.number(round(value, digits), digits)
        return re.sub(r"[.,]0+$|([.,]\d*?)0+$", r"\1", text) if digits else text

    def nits(self, value):
        return self.words.nits(value)

    def rate(self, value):
        """A bitrate in Mb/s, as finely as it is worth: (how much, of what)."""
        return (self.words.number(value, 1 if value >= 10 else 2), "Mb/s") if value >= 1 else (self.words.number(value * 1000), "kb/s")

    def decibels(self, value):
        return "%s\u00a0dB" % str(value).replace("-", "−")

    def percent(self, value):
        return self.words.percent(value / 100).replace(",0", "").replace(".0", "")

    def bits(self, value):
        return self("bits", value)

    def pair(self, two):
        """MaxCLL and MaxFALL."""
        return ("%s · %s" % tuple(self.number(each) for each in two), "") if any(two) else ("", self("untold_many"))

    def time(self, seconds):
        return "%d:%02d:%02d" % (seconds // 3600, seconds // 60 % 60, seconds % 60)

    # ---- what several places have
    def kind(self, f):
        """What there is to know of the picture's kind, in a line."""
        if f["dolby"]:
            return " · ".join(filter(None, (self.profile(f), self.version(f))))
        return " · ".join(filter(None, (f.get("space"), self.bits(f["bits"]) if f.get("bits") else "")))

    def profile(self, f):
        return self("profile_n", _to(f["profile"], f.get("profile_to"))) if f.get("profile") else ""

    def version(self, f):
        """Of Dolby Vision's metadata: 4.0 may be what the box has made of 2.9."""
        return _to("CM v2.9", f["version"][3:]) if f.get("raised") else f.get("version", "")

    def size(self, f):
        return "%d × %d" % tuple(f["size"]) if f.get("size") else ""

    def aspect(self, f):
        return self.words.number(f["aspect"], 2) + ":1" if f.get("aspect") else ""

    def pace(self, f):
        return self("fps", self.number(f["fps"], 3)) if f.get("fps") else ""

    def objects(self, f):
        return self.count("object_one", "object_many", f["objects"]) if f.get("objects") else ""

    def mode(self, f):
        return self("at_hz", f["mode"][0], self.number(f["mode"][1], 3)) if f.get("mode") else ""

    def signal(self, f):
        if not f.get("signal"):
            return ""
        form, depth = f["signal"]
        return " ".join(filter(None, (self("rgb") if form == "RGB" else form, self.bits(depth) if depth else "")))

    def named(self, text):
        """One of our words, or a name that is the same everywhere."""
        return self(text) if text in WORDS else text

    def fineness(self, f):
        return self.bits(f["sound_bits"]) if f.get("sound_bits") else "", "%s kHz" % self.number(f["hertz"], 1) if f.get("hertz") else ""

    def switch(self, name, on, words="on", other="off", **more):
        return _row(name, self(name), self(words) if on else self(other), dot=bool(on), **more)

    def video_rows(self, f):
        rows = []
        if f.get("bars") is not None:
            bars = f["bars"]
            rows.append(_row("bars", self("bars"), "%s | %s" % tuple(self.number(each) for each in bars[:2]) if bars else self("none"), self("sides") if len(bars) > 2 else ""))
        if f.get("active"):
            rows.append(_row("active", self("active"), "%d × %d" % tuple(f["active"]), badge="L5"))
        if "detection" in f:
            rows.append(_row("detection", self("detection"), self("on_f") if f["detection"] else "", "" if f["detection"] else self("off_f")))
        if f.get("deinterlacing"):
            rows.append(_row("deinterlacing", self("deinterlacing"), self(f["deinterlacing"])))
        return rows

    def dolby_rows(self, f):
        """What the box does of Dolby Vision, and of the others."""
        rows = []
        if "vs10" in f:
            rows.append(_row("vs10", "VS10", f["vs10"] or self("off"), dot=bool(f["vs10"])))
        if "vp" in f:
            rows.append(self.switch("vp", f["vp"]))
        return rows

    def queues(self, f, *names):
        return [_row(name, self(name), self.percent(f[name]), bar=f[name]) for name in names if name in f]

    # ---- over the video
    def cells(self, f):
        """The five large ones: [name, value, unit, under]."""
        rate, unit = self.rate(f["rate"]) if f.get("rate") else ("–", "")
        goes = f.get("goes", "going")
        mean, of = self.rate(f["average"]) if f.get("average") else ("", unit)
        return [
            [self("picture"), f["name"], "", self.kind(f)],
            [self("definition"), self.size(f), "", " · ".join(filter(None, (self.pace(f), self.aspect(f))))],
            [self("sound"), f.get("sound", "–"), "", " · ".join(filter(None, (f.get("speakers"), self.objects(f) or " ".join(filter(None, self.fineness(f))))))],
            [self("rate"), rate, unit, self("average", mean if of == unit else "%s %s" % (mean, of)) if mean else ""],
            [self("playback"), self(goes), "", self.count("lost_one", "lost_many", f["lost"]) if "lost" in f else ""],
        ]

    def columns(self, f):
        """The five below: [(which it is, by its icon, name, rows)]."""
        video = [_row("codec", self("codec"), f["codec"], self.bits(f["bits"]) if f.get("bits") else "")] if f.get("codec") else []
        if f.get("decoder"):
            video.append(_row("decoder", self("decoder"), f["decoder"], self("hardware" if f["chip"] else "software")))
        for name, value in (("colours", f.get("space")), ("track", f.get("track")), ("aspect", self.aspect(f))):
            if value:
                video.append(_row(name, self(name), value))
        output = [_row(name, self(name), value) for name, value in (
            ("mode", self.mode(f)), ("signal", self.signal(f)), ("transport", self.named(f.get("transport", ""))), ("eotf", self.named(f.get("eotf", "")))) if value]
        if f.get("link"):
            output.append(_row("link", self("link"), f["link"]))
        if f.get("link_bits"):
            output.append(_row("link_bits", self("link_bits"), self.bits(f["link_bits"])))
        output += self.dolby_rows(f)
        if f["dolby"]:
            if "raised" in f:
                output.append(self.switch("raised", f["raised"]))
            if f.get("module"):
                output.append(_row("module", self("module"), f["module"], f.get("module_version", "")))
            if f["target"]:
                output.append(_row("target", self("target"), self.number(f["target"]) + self.words.many))
            elif not LIVE:  # x86 has no row for what is not told
                output.append(_row("target", self("target"), "", self("untold_f")))
        # The load on one line, the cores' bars on the one under it, across the whole width
        box = ([_row("processor", self("processor"), self.percent(round(sum(f["cores"]) / len(f["cores"])))), _row("processor", "", cores=f["cores"], alone=True)] if LIVE
               else [_row("processor", self("processor"), self.percent(round(sum(f["cores"]) / len(f["cores"]))), cores=f["cores"])]) if f.get("cores") else []
        if f.get("temperature"):
            box.append(_row("temperature", self("temperature"), f["temperature"]))
        box += self.queues(f, "memory", "cache", "video_queue", "video_data", "audio_queue", "audio_data")
        if f.get("frames"):
            box.append(_row("shown", self("shown"), "%d / %d" % (f["frames"][1], f["frames"][0]), self("per_second")))  # those lost: cells()
        return [("video", self("video"), video + self.video_rows(f)), ("output", self("output"), output), ("sound", self("sound"), self.sound_rows(f)),
                ("light", self("metadata"), self.light_rows(f)), ("box", self("system"), box)]

    def sound_rows(self, f):
        rows = []
        if f.get("objects"):
            rows.append(_row("content", self("content"), self.objects(f), "+ " + f["bed"] if f.get("bed") else ""))
        bits, hertz = self.fineness(f)
        if bits or hertz:
            rows.append(_row("resolution", self("resolution"), bits or hertz, hertz if bits else ""))
        if f.get("sound_rate"):
            mean = f.get("sound_mean")
            unit = self.rate(max(f["sound_rate"], mean or 0))[1]  # of both
            value, mean = (self.words.number(each if unit == "Mb/s" else each * 1000, 2 if unit == "Mb/s" else 0) if each else "" for each in (f["sound_rate"], mean))
            rows.append(_row("rate", self("sound_rate"), "%s %s" % (value, unit), self("avg", mean) if mean else ""))
        if f.get("channels"):
            rows.append(_row("channels", self("channels"), f["channels"]))
        if "direct" in f:
            rows.append(_row("way", self("way"), self("direct" if f["direct"] else "decoded")))
        for name, value in zip(("dialogue", "dialogue_applied"), f.get("dialogue", ())):
            rows.append(_row(name, self(name), self.decibels(value)))
        for name, key in (("audio", "language"), ("subtitles", "subtitles")):
            if f.get(key):
                rows.append(_row(name, self(name), tongues.name(f[key], self.language)))
        return rows

    def light_rows(self, f):
        two = lambda pair, how: [how(pair[0]), "", how(pair[1])]  # noqa: E731
        rows = []
        if f.get("l1"):
            rows.append(_row("l1", self("picture"), badge="L1", three=[self.nits(each) for each in f["l1"]]))
        if f.get("l1_code"):
            rows.append(_row("l1_code", self("picture_code"), three=["%d" % each for each in f["l1_code"]]))
        if f.get("origin"):
            rows.append(_row("source", self("source"), three=two(f["origin"], self.nits)))
        if f.get("origin_code"):
            rows.append(_row("source_code", self("source_code"), three=two(f["origin_code"], lambda code: "%d" % code)))
        for name, badge in (("l6", "L6"), ("hdr10", "HDR10")):
            if f.get(name):
                rows.append(_row(name, self("mastering"), badge=badge, three=two(f[name], self.nits)))
        for name, badge in (("l6_cll", "L6"), ("hdr10_cll", "HDR10")):
            if f.get(name):
                rows.append(_row(name, "MaxCLL · MaxFALL", *self.pair(f[name]), badge=badge))
        if f["dolby"]:
            rows.append(_row("layers", self("layers") + (" · " + self("level", f["level"]) if f.get("level") else ""), tags=f["layers"]))
        else:
            rows += self.curve_rows(f)
        return rows

    def curve_rows(self, f):
        rows = [_row("curve", self("curve"), CURVES[f["curve"]])]
        if f.get("primaries") and f["curve"] != "sdr":
            rows.append(_row("primaries", self("primaries"), f["primaries"]))
        if f.get("range"):
            rows.append(_row("range", self("range"), self(f["range"])))
        return rows

    # ---- on the web page
    def page(self, f):
        """The same for infos.js, which lays it out as infosheet.py does: whole, or what was chosen of it, known by CELLS, the
        columns' icons and the rows' keys."""
        told = {"goes": f.get("goes", "going"), "cells": [cell + [key] for key, cell in zip(CELLS, self.cells(f))], "becomes": f.get("becomes", ""), "also": f.get("also", ""), "columns": self.columns(f),
                "heads": [self(name) for name in ("min", "mean", "max")], "rates": f.get("rates", []), "past": PAST, "mean": round(f.get("average", 0), 2)}
        if "time" in f and f.get("length"):
            told["time"], told["length"], told["part"] = self.time(f["time"]), self.time(f["length"]), round(min(1, f["time"] / f["length"]), 4)
        return told
