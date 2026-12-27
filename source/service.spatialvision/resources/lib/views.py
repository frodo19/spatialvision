"""One's own views, made on the web page: which modules, each where. They are kept beside the add-on's settings, so that all
pages have them, and those meant for it are shown over the video as well, chosen in the shortcut's menu.

A view: {"id", "name", "menu": whether the shortcut's menu has it, "modules": [{"id", "kind", ...}], "wide", "tablet",
"tall": where each is, by its id, on such a page, "deep": the rows a narrow one keeps, if any (shell.js)}. Over the video it is as on a wide page in full screen: 24
columns and 16 rows, a little apart. What only a page can have is left out there; the room and the film
in the colours of its light may be together: the video chip draws the latter (layer.py), or Kodi has them both, smaller.
Nothing is imported here that takes long: the key waits for it.
"""

import json
import os
import re

FILE = "views.json"
MOST, MODULES = 12, 24  # views, and modules in one
NAME = 24  # letters
COLUMNS, ROWS, APART = 24, 16, 8  # board.js has the same
SCREEN = 1920, 1080

SOUND = ("scene", "meters", "objects")
PICTURE = ("picture", "wave", "cie", "histogram", "time", "parade", "vector", "facts")
INFOS = ("infos", "cell", "column", "rows")
ELSEWHERE = ("play", "point")  # a page's own: they are for a mouse or a finger
KINDS = SOUND + PICTURE + INFOS + ELSEWHERE

ID = re.compile("[a-z0-9]{1,16}")
MODULE = re.compile("[a-z0-9_-]{1,40}")
# What a module may have besides, each a word or some: what of the sound the 3D view shows, and of the picture its window; which
# of the playback info's cells or columns it is; the rows chosen from them ("section-row", as infos.js names both), and what is
# written over them if one gave them a name.
SHOWS = {"scene": ("scene", "heat"), "picture": ("heat", "wide")}
TITLE = 40  # letters, over one's own rows


def sane(view):
    """That view with all that is known of it, None if it is none."""
    if type(view) is not dict or type(view.get("id")) is not str or not ID.fullmatch(view["id"]):
        return None
    name, modules = view.get("name"), view.get("modules")
    if type(name) is not str or not _line(name) or type(modules) is not list or len(modules) > MODULES:
        return None
    made = {"id": view["id"], "name": _line(name)[:NAME].strip(), "menu": bool(view.get("menu")), "modules": [], "wide": {}, "tablet": {}, "tall": {}}
    for module in modules:
        if type(module) is not dict or module.get("kind") not in KINDS or type(module.get("id")) is not str or not MODULE.fullmatch(module["id"]):
            return None
        kind, one = module["kind"], {"id": module["id"], "kind": module["kind"]}
        if module["id"] in (each["id"] for each in made["modules"]):
            return None
        if kind in SHOWS:
            one["shows"] = module.get("shows") if module.get("shows") in SHOWS[kind] else SHOWS[kind][0]
        for key in ("cell", "column"):
            if kind == key:
                if type(module.get(key)) is not str or not MODULE.fullmatch(module[key]):
                    return None
                one[key] = module[key]
        if kind == "rows":
            rows = module.get("rows")
            if type(rows) is not list or not 0 < len(rows) <= 60 or not all(type(row) is str and MODULE.fullmatch(row) for row in rows):
                return None
            one["rows"] = rows[:]
            if type(module.get("name")) is str and _line(module["name"]):
                one["name"] = _line(module["name"])[:TITLE].strip()
        made["modules"].append(one)
    ids = {each["id"] for each in made["modules"]}
    for form, columns in (("wide", COLUMNS), ("tablet", COLUMNS // 2)):
        for one, place in (view.get(form) or {}).items() if type(view.get(form)) in (dict, type(None)) else ():
            if one in ids and _placed(place, columns):
                made[form][one] = list(place)
    for one, high in (view.get("tall") or {}).items() if type(view.get("tall")) in (dict, type(None)) else ():
        if one in ids and type(high) in (int, float) and 60 < high < 4000:
            made["tall"][one] = round(high)
    if type(view.get("deep")) is int and 0 < view["deep"] < 200:
        made["deep"] = view["deep"]
    return made


def _line(text):
    """A name on one line, without what cannot be written."""
    return " ".join("".join(" " if letter < " " or letter == "\x7f" or "\ud800" <= letter <= "\udfff" else letter for letter in text).split())


def _placed(place, columns):
    return (type(place) in (list, tuple) and len(place) == 4 and all(type(each) is int and each >= 0 for each in place)
            and place[2] > 0 and place[3] > 0 and place[0] + place[2] <= columns and place[1] + place[3] < 200)


def wish(asked):
    """What a page saves, {"views": [all there are, in their order]}: ValueError if anything is not one."""
    if type(asked) is not dict or set(asked) != {"views"} or type(asked["views"]) is not list or len(asked["views"]) > MOST:
        raise ValueError("no views")
    made = [sane(view) for view in asked["views"]]
    if None in made or len({view["id"] for view in made}) < len(made):
        raise ValueError("no such view")
    return made


def load(folder):
    """Those kept there; none if there are none, or if what is there is not that."""
    try:
        with open(os.path.join(folder, FILE), encoding="utf-8") as file:
            return wish(json.load(file))
    except (OSError, ValueError):
        return []


def save(folder, views):
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, FILE)
    with open(path + ".new", "w", encoding="utf-8") as file:
        json.dump({"views": views}, file, ensure_ascii=False, separators=(",", ":"))
    os.replace(path + ".new", path)


def boxes(view):
    """[(module, (left, top, wide, high) in points of a video 1920 x 1080)]: those there is something of over the video, from the
    top left, inside it."""
    across, down = (SCREEN[0] - APART) / COLUMNS, (SCREEN[1] - APART) / ROWS
    found = []
    for module in view["modules"]:
        place = view["wide"].get(module["id"])
        if module["kind"] in ELSEWHERE or not place or place[1] >= ROWS:
            continue
        x, y, wide, high = place
        high = min(high, ROWS - y)
        left, top = round(APART + x * across), round(APART + y * down)
        found.append((module, (left, top, round((x + wide) * across) - left, round((y + high) * down) - top)))
    return sorted(found, key=lambda each: (each[1][1], each[1][0]))


def whole(view):
    """Whether its modules, those included that only a page can have, leave no place empty: then nothing of the video is seen between them."""
    places = [view["wide"][module["id"]] for module in view["modules"] if module["id"] in view["wide"]]
    return len({(column, row) for x, y, wide, high in places for column in range(x, x + wide) for row in range(y, min(ROWS, y + high))}) == COLUMNS * ROWS


def offered(views):
    """Those the shortcut's menu has: with something to show there, and not too much."""
    return [view for view in views if view["menu"] and boxes(view)]
