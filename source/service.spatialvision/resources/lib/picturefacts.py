"""What the video says of itself, as Kodi tells it: HDR10, Dolby Vision or not, how it was mastered, how bright.

Kodi for these boxes has a label for each, Player.Process(video...); another may have only some: what is not
told is left out, and scopes.py and the web page show a dash.

A box may play something else than what the video is: an HDR10+ one made Dolby Vision, Dolby Vision given a newer version
or another profile. What is told is the video's own first, then what the box makes of it.
"""

import collections
import re

import capture
from analysis import from_pq

NAMES = {"pq": "HDR10", "hlg": "HLG", "sdr": "SDR"}
FIXED = (
    "video.hdr.type", "video.source.hdr.type", "video.source.additional.hdr.type", "video.color.transfer.characteristic", "video.bit.depth", "videowidth", "videoheight", "video.hdr.colour.primaries",
    "video.color.primaries", "video.hdr.max.cll", "video.hdr.max.fall", "video.hdr.max.lum", "video.hdr.min.lum",
    "video.source.dovi.profile", "video.dovi.profile", "video.source.dovi.bl.signal.compatibility", "video.dovi.bl.signal.compatibility", "video.source.dovi.el.type", "video.dovi.el.type", "video.dovi.meta.version",
    "video.dovi.has.l5", "video.dovi.l5.left.offset", "video.dovi.l5.right.offset", "video.dovi.l5.top.offset",
    "video.dovi.l5.bottom.offset", "video.dovi.has.l6", "video.dovi.l6.max.cll", "video.dovi.l6.max.fall",
    "video.dovi.l6.max.lum", "video.dovi.l6.min.lum", "video.dovi.source.min.nits", "video.dovi.source.max.nits",
)
# Which second layer Dolby Vision's profile 7 has, by Kodi's words for it: a full one, or one that holds next to nothing.
LAYERS = {"full": "FEL", "fel": "FEL", "minimum": "MEL", "minimal": "MEL", "mel": "MEL"}
EACH_PICTURE, AND_ELSE = (tuple("video.dovi.l1.%s.%s" % (which, how) for which in ("min", "avg", "max")) for how in ("pq", "nits"))
# Seconds before a picture is shown that what Kodi says of it is there: 0.17 to 0.23 at the cuts of films, less what passes
# until it is looked at (picture.EACH).
LEAD = 0.15
APART = 0.09  # seconds between two of them that are told: some films have others for each picture
# How the main layer's light is told, by what else may play it: HDR10 or a Blu-ray, an ordinary display, HLG.
MAIN = {"1": "pq", "2": "sdr", "4": "hlg", "6": "pq"}
# The same as the box's chip found it in the pictures themselves, as "src_fmt = HDR10": no kind it knows while none is shown.
SEEN = "/sys/class/video_poll/primary_src_fmt"
_said = ["", ""]  # the video it last had a word for, and that


def labels(names, label):
    """{name: what Kodi says}; `label` is xbmc.getInfoLabel."""
    told = {name: (label("Player.Process(%s)" % name) or "").strip() for name in names}
    # Kodi without such a label gives the label's own text back.
    return {name: "" if text == "Player.Process(%s)" % name else text for name, text in told.items()}


def _number(text):
    """A number told as "1000", "1,000" or "0.0001", 0 for anything else."""
    try:
        return float(text.replace(",", "").split()[0])
    except (ValueError, IndexError):
        return 0.0


def _space(*told):
    """The colours it was mastered in, by the name the analysis uses, "" if not told."""
    for text in told:
        low = text.lower().replace(" ", "").replace("-", "").replace(".", "")
        for mark, name in (("p3", "P3"), ("smpte432", "P3"), ("smpte431", "P3"), ("2020", "Rec.2020"), ("709", "Rec.709")):
            if mark in low:
                return name
    return ""


def curve(kind, hdr_type=""):
    """The curve of the picture's numbers, by what Kodi calls the kind of HDR: analysis.KINDS."""
    low = (kind + " " + hdr_type).lower()
    if "hlg" in low:
        return "hlg"
    if "dolby" in low or "hdr10" in low or "pq" in low or "hdr" in low.replace("sdr", ""):
        return "pq"
    return "sdr"


def _seen(path):
    """What the chip takes the video for, in capitals, "" if it does not say. Kodi goes by the file, which may not tell: such
    a video, HDR10 to the display, was measured as an ordinary one. What it said of this one stands while it has no word for it,
    as when it begins anew. `path`: the video's, "" if that is not known here."""
    try:
        with open(SEEN) as told:
            kind = told.read().partition("=")[2].strip().upper()
    except (OSError, ValueError):
        return ""
    if any(mark in kind for mark in ("HDR", "HLG", "SDR", "DOVI", "DOLBY")):
        _said[:] = path or _said[0], kind
    return _said[1] if path in ("", _said[0]) else ""


def _version(text):
    """"CM v4.0" for Kodi's "CMv4.0 2-0 1-L8"; "CM v2.9 → v4.0" for its "VCMv4.0 2-0", one the box has raised itself."""
    found = re.match(r"(V?)CM\s*v?(\d+(?:\.\d+)?)", text)
    return ("CM v2.9 → v%s" if found.group(1) else "CM v%s") % found.group(2) if found else text


def _profile(number, main):
    """"8.1", "7": the second number only tells those apart that may differ."""
    number = number.split(".")[0]
    return "" if number in ("", "0") else number + ("." + main if number in ("8", "9", "10") and main not in ("", "0") else "")


CB1 = ("Profile", "CLL", "UsedHDRCLL", "UsedHDRMax", "UsedHDRMin", "UsedHDRStatic", "HDR10Target", "HDR10PlusMaxSCL", "L1PQ", "L1Nits")


def cb1(label):
    """What the CB1 build of LibreELEC says of the video, in the window properties service.cb1.ppi's README lists (DV.*): {name: text}, only
    those told. Kodi there has none of the Player.Process labels read() looks for."""
    told = {name: (label("Window(playerprocessinfo).Property(DV.%s)" % name) or "").strip() for name in CB1}
    return {name: text for name, text in told.items() if text and not text.startswith("Window(")}


def read(label):
    """The facts, for scopes.fact_rows() and the web page: {"curve", "name", "size", "primaries", "mastering",
    "cll", "fall", "dovi", "points": how wide and high it is}, those not told left out."""
    told = labels(FIXED, label)
    own, played = told["video.source.hdr.type"], told["video.hdr.type"]
    also = label("VideoPlayer.HdrType") or ""  # in every Kodi, the video's own
    kind = own if own.upper() not in ("", "SDR") else also or ("" if own else played)
    profile = _profile(told["video.source.dovi.profile"], told["video.source.dovi.bl.signal.compatibility"])
    now = _profile(told["video.dovi.profile"], told["video.dovi.bl.signal.compatibility"])
    made = "dolby" not in (kind + also).lower() and "dolby" in played.lower()  # by the box, from something else
    dolby = not made and ("dolby" in (kind + also).lower() or bool(profile or now))
    facts = {"curve": curve(kind, also)}
    if dolby:
        main = (profile or now).partition(".")[2]
        facts["curve"] = MAIN.get(main) or curve({"arib-std-b67": "hlg"}.get(told["video.color.transfer.characteristic"], "pq"))
    elif facts["curve"] == "sdr" and not made:
        kind = _seen(label("Player.Filenameandpath") or "")
        facts["curve"] = curve(kind)
    facts["name"] = "Dolby Vision" if dolby else "HDR10+" if re.search(r"10[ _]?(\+|plus)", kind + also, re.I) else NAMES[facts["curve"]]
    if dolby and "10+" in told["video.source.additional.hdr.type"]:
        facts["name"] += " · HDR10+"  # the video has both: nothing is made of anything
    wide, high = int(_number(told["videowidth"])), int(_number(told["videoheight"]))
    bits = int(_number(told["video.bit.depth"]))
    size = ["%d × %d" % (wide, high)] if wide and high else []
    facts["size"] = " · ".join(size + (["%d bits" % bits] if bits else []))
    if wide and high:
        facts["points"] = [wide, high]
    space = _space(told["video.hdr.colour.primaries"], "" if facts["curve"] != "sdr" else told["video.color.primaries"])
    low, most = _number(told["video.hdr.min.lum"]), _number(told["video.hdr.max.lum"])
    cll, fall = _number(told["video.hdr.max.cll"]), _number(told["video.hdr.max.fall"])
    mine = cb1(label) if capture.LIVE else {}
    if mine and not (cll or most):  # CB1's own words for it, where they sound right: a peak between 50 and 10000 nits
        cll = _number(mine.get("CLL", mine.get("UsedHDRCLL", "")))
        if 50 <= _number(mine.get("UsedHDRMax", "")) <= 10000:
            low, most = _number(mine.get("UsedHDRMin", "")), _number(mine["UsedHDRMax"])
    if dolby or made:
        dovi = facts["dovi"] = {"profile": profile or now}
        if made:
            dovi["made"] = True
        elif profile and now and now != profile:
            dovi["to"] = now
        # The video's own is told apart only where Kodi makes another of it.
        layer = LAYERS.get(told["video.source.dovi.el.type"].lower()) or LAYERS.get(told["video.dovi.el.type"].lower())
        if layer:
            dovi["layer"] = layer
            # Whether the picture played has it in: made another profile, or HDR10, it is the main layer alone.
            dovi["whole"] = LAYERS.get(told["video.dovi.el.type"].lower()) == "FEL" and "dolby" in played.lower()
        if told["video.dovi.meta.version"]:
            dovi["version"] = _version(told["video.dovi.meta.version"])
        if told["video.dovi.has.l5"] == "1" and wide and high:
            left, right, top, bottom = (int(_number(told["video.dovi.l5.%s.offset" % side])) for side in ("left", "right", "top", "bottom"))
            if 0 < wide - left - right <= wide and 0 < high - top - bottom <= high:
                dovi["active"] = [wide - left - right, high - top - bottom]
        if told["video.dovi.has.l6"] == "1" and _number(told["video.dovi.l6.max.cll"]):  # else HDR10's own, if any
            dovi["l6"] = True
            cll, fall = _number(told["video.dovi.l6.max.cll"]), _number(told["video.dovi.l6.max.fall"])
        if _number(told["video.dovi.source.max.nits"]):
            low, most = _number(told["video.dovi.source.min.nits"]), _number(told["video.dovi.source.max.nits"])
    if mine and dolby:
        if not facts["dovi"]["profile"] and mine.get("Profile", "")[:1].isdigit():
            facts["dovi"]["profile"] = mine["Profile"]
        if _number(mine.get("HDR10Target", "")) > 0:  # told only while the box turns Dolby Vision into HDR10
            facts["converted"] = True  # what Kodi shows is HDR10, not Dolby Vision's own colours
    if space:
        facts["primaries"] = space
    if most:
        facts["mastering"] = [low, most]
    if cll:
        facts["cll"] = cll
    if fall:
        facts["fall"] = fall
    return facts


def leaves_time(facts, rate):
    """Whether the box has time for more of each picture than usual (capture.colours_of()): not where it may have a second layer to
    decode beside the main one, nor with more pictures a second than a film has; `rate`: Kodi's word for how many."""
    dovi = facts.get("dovi", {})
    return not ("layer" in dovi or dovi.get("profile", "").startswith("7")) and 0 < _number(rate.replace(",", ".")) < 25.5


def of_now(label):
    """What Dolby Vision says of the picture Kodi is at, its level 1: [its minimum, average and peak in nits], or None."""
    told = [_number(text) for text in labels(EACH_PICTURE, label).values()]
    if told[2]:
        return [from_pq(code / 4095) for code in told]
    told = [_number(text) for text in labels(AND_ELSE, label).values()]  # rounded
    return told if told[2] else None


class Stated:
    """The same for the picture that is shown: Kodi is a little ahead of it (LEAD)."""

    def __init__(self):
        self._waiting, self._last, self._now = collections.deque(), None, None  # (when it is shown, what is said of it)

    def look(self, told, at, held):
        """`told`: of_now(), now and then; `held`: whether the video is paused."""
        if told != self._last:
            self._last = told
            if held or self._now is None:  # another picture looked for, or the first
                self._waiting.clear()
                self._now = told
            elif self._waiting and at + LEAD - self._waiting[-1][0] < APART:
                self._waiting[-1] = self._waiting[-1][0], told
            else:
                self._waiting.append((at + LEAD, told))

    def within(self, facts, at, held):
        """read()'s, with what is said of the picture shown at that moment."""
        while self._waiting and self._waiting[0][0] <= at and not held:
            self._now = self._waiting.popleft()[1]
        return dict(facts, dovi=dict(facts["dovi"], l1=self._now)) if self._now else facts


# Videos whose decoder keeps no copy that could be tried; and those that have one, should Kodi not tell what decodes them.
WITHOUT = ("av1", "av01", "avs2", "avs3")
WITH = capture.TOLD + ("h264", "avc", "mpeg1", "mpeg2", "vc1", "vc-1", "wvc1", "wmv3")


def why_not(facts, codec, decoder=""):
    """Why this video cannot be measured: "codec" (no copy of it is kept: `decoder`, as Kodi calls it, is not the chip's, or
    not one that can be asked), "profile" (Dolby Vision 5: its colours are told in a way of its own), or ""."""
    codec, decoder = codec.lower(), decoder.lower()
    if capture.LIVE:  # Kodi's own picture: any decoder gives it, but not Dolby Vision's own colours (unless the box turns it into HDR10)
        return "profile" if facts.get("dovi") and not facts["dovi"].get("made") and not facts.get("converted") else ""
    if codec and (codec.startswith(WITHOUT) or not (decoder.startswith("am") if decoder else codec.startswith(WITH))):
        return "codec"
    if facts.get("dovi", {}).get("profile", "").split(".")[0] == "5":
        return "profile"
    return ""