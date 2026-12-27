"""Those who have the add-on already keep it as they see it, when a version begins with other values than the one before.

Kodi keeps a setting nobody touched with default="true", and gives it the first value of the day, whatever it reads there. So that
file is read here, before anything is written to it: what was seen until now, and is not how the add-on begins any more, is a choice
from then on. The file is written at the first start (words.follow()): none there, and nothing else either, is a new installation.
No Kodi here but the add-on given, for the tests on a PC.
"""

import os
import xml.etree.ElementTree as ET

KINDS = {"boolean": ("Bool", lambda text: text == "true"), "integer": ("Int", int), "string": ("String", str)}
OLDEST = {"rounded": "true"}  # what 1.0.0 began with that is another now: for whoever used it without ever choosing anything


def _read(path):
    return ET.parse(path).getroot().iter("setting")


def keep(addon, home, profile):
    """`home`: the add-on's folder, `profile`: the one of its settings. The names of the settings kept."""
    path, kept = os.path.join(profile, "settings.xml"), []
    if os.path.exists(path):
        seen = {each.get("id"): each.text or "" for each in _read(path) if each.get("default") == "true"}
    else:
        seen = OLDEST if os.path.isdir(profile) and os.listdir(profile) else {}
    if not seen:
        return kept
    for each in _read(os.path.join(home, "resources", "settings.xml")):
        name, kind = each.get("id"), KINDS.get(each.get("type"))
        if kind and name in seen and seen[name] != (each.findtext("default") or ""):
            getattr(addon, "setSetting" + kind[0])(name, kind[1](seen[name]))
            kept.append(name)
    return kept
