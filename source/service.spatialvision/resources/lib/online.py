"""What Kodi downloads from the internet: such a film has one reader only.

Read a second time, it would be downloaded twice: a line may not carry that, and some services close the account it is
asked from. What the add-on needs of it is taken from what Kodi keeps of it in its memory (tap.py, tapfilm.py), or not
at all. Only a few megabytes, its start or its index, may be asked for again (tapmissed.py).

« Double lecture en ligne », off at first, is for those whose drive on the internet is their own: such a drive is then
read as one at home (allow()). What an address of the web or another add-on gives is never read twice.
"""

import functools
import ipaddress
import re
from urllib.parse import unquote

ALWAYS = ("http://", "https://", "plugin://")
SHARED = ("dav://", "davs://", "ftp://", "ftps://", "sftp://")  # a computer at home, or a drive on the internet
AT_HOME = (".local", ".localdomain", ".lan", ".home", ".home.arpa", ".internal")  # how names there end
WITHIN = re.compile(r"(?:https?|plugin|davs?|ftps?|sftp)://[^/]*", re.I)  # in the name of an image, or of a part, of a film
QUOTED = 4  # times such a name may be quoted
MOUNTS = "/proc/mounts"
DRIVES = re.compile(r"rclone|dav|http|ftp|s3|gcs|gdrive|ocamlfuse|cloud", re.I)  # kinds of folder that are a drive on the internet


_TWICE = [False]  # what allow() was told last


def allow(twice):
    """Whether the drives on the internet (SHARED, DRIVES) may be read a second time."""
    if bool(twice) != _TWICE[0]:
        _TWICE[0] = bool(twice)
        online.cache_clear()


def _at_home(host):
    try:
        address = ipaddress.ip_address(host.strip("[]"))
        return address.is_private or address.is_loopback or address.is_link_local
    except ValueError:
        return "." not in host or host.lower().endswith(AT_HOME)


def streamed(path):
    """Whether that very file is what Kodi downloads."""
    path = path if path.lower().startswith(ALWAYS + SHARED) else ""
    if not path or path.lower().startswith(ALWAYS):
        return bool(path)
    host = path.partition("://")[2].partition("/")[0].rpartition("@")[2]
    return not _TWICE[0] and not _at_home(re.sub(r":\d*$", "", host))


def _drive(path):
    """Whether a folder of this machine is one of those drives."""
    if _TWICE[0]:
        return False
    try:
        with open(MOUNTS, encoding="utf-8", errors="replace") as file:
            rows = [line.split(" ") for line in file]
    except OSError:
        return False
    best = "", ""
    for _, place, kind, *_ in (row for row in rows if len(row) > 3):
        place = re.sub(r"\\([0-7]{3})", lambda found: chr(int(found[1], 8)), place).rstrip("/")
        if (path + "/").startswith(place + "/") and len(place) >= len(best[0]):
            best = place, kind
    return bool(DRIVES.search(best[1]))


@functools.lru_cache(16)
def online(path):
    """Whether what Kodi plays comes from the internet in any way: then it is not to be opened a second time."""
    if path.startswith("/"):
        return _drive(path)
    for _ in range(QUOTED):
        if any(streamed(found[0] + "/") for found in WITHIN.finditer(path)):
            return True
        path = unquote(path)
    return False
