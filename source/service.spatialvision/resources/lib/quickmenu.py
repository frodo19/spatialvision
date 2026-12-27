"""The shortcut's menu: what the remote's key opens over the video, one picture for each view it offers.

The service (viewer.py) says beforehand in a property of Kodi's home window what there is to choose from, and what is shown
now (offer()); default.py, which the key runs, only has to draw it (run()), so that it is there at once. Over a view there is
more than one kind of (modules.KINDS), as over one's own views (views.py), the up key opens a panel with them. What is chosen
goes back to the service as a notification. Down opens the settings over the video in its place (settingsside.py).
A window of our own (skinfile.py), of our own pictures: the same with every skin.
"""

import os

import modules

PROPERTY, OPEN, ON = "spatialvision.menu", "spatialvision.menu.open", "spatialvision.menu.on"
AGAIN, PRESSED = "spatialvision.menu.again", "spatialvision.menu.pressed"  # its key once more; when the key was last pressed
HOME = 10000
CONDITION = "String.Contains(Window(Home).Property(%s),_%%s_)" % ON
# On a video of 1920 x 1080: a view's picture, between two, between those of two sections, and no wider in all; what
# darkens the video from there down, the words under the pictures, how far from them these and those above are; the frame, how
# far around; the tick of the one shown.
TILE, GAP, BETWEEN, MOST = (262, 148), 18, 46, 1816
SHADE, NAME, UNDER, OVER = 470, 994, 34, 40
FAR, TICK, EDGE = 9, 26, 10
NARROW = 215  # the words are smaller under pictures narrower than that: one's own views beside all the others
# The panel over a view: its pictures, between two, around them, under them with their names, from there down to the sections',
# to the sides of the video at least; the mark over the view that says so: how large, how far over it.
SMALL, APART, AROUND, FOOT, LIFT, SIDE = (236, 133), 22, 24, 52, 26, 40
ACROSS = 7  # pictures in one row of it; more are in two
UP_MARK, OFF = (24, 13), 19
SETTINGS, BOTTOM = "settings", 1044  # where the down key goes: how far down the middle of its mark is, below all the pictures
SOFT, DIM, BRIGHT, RULE = "0xFFC9CDD8", "0xFF9AA1B1", "0xFFFFFFFF", "0x24FFFFFF"
OPENS, APPEARS = ("WindowOpen", "effect=fade start=0 end=100 time=160"), ("visible", "effect=fade start=0 end=100 time=120")
IDLE = 10.0  # seconds without a key after which it goes away
LOST = 60.0  # and after which one said to be open is no more
HELD = 0.4  # and between two presses at least: sooner, it is the same one, of a key that repeats itself while it is held


def places(offered):
    """{view: the left of its picture}, [(a section's text, where it starts)], where the lines between them are;
    how wide and high the pictures are, and from where down."""
    sections = [(text, [name for name in names if name in offered]) for text, names in modules.sections(offered)]
    sections = [(text, names) for text, names in sections if names]
    count = len(offered)
    apart = (count - len(sections)) * GAP + (len(sections) - 1) * (2 * BETWEEN + 1)
    each = min(TILE[0], (MOST - apart) // count)
    high = round(each * TILE[1] / TILE[0])
    x, tiles, titles, lines = (1920 - count * each - apart) / 2, {}, [], []
    for text, names in sections:
        if titles:
            lines.append(x - GAP + BETWEEN)
            x += 2 * BETWEEN + 1 - GAP
        titles.append((text, x))
        for name in names:
            tiles[name] = x
            x += each + GAP
    return tiles, titles, lines, (each, high), NAME - UNDER - high


def under(x, wide):
    """The words under a view's picture: from where, how wide they may be at most, their font."""
    more = GAP / 2 - 2 if wide >= NARROW else GAP
    return x - more, wide + 2 * more, "font12" if wide >= NARROW else "font10"


def frame(accent):
    """The colour of the frame: that of what is chosen everywhere (colours.ACCENTS), a little lighter over a dark ground."""
    return "0xFF%02X%02X%02X" % tuple(round(value + (255 - value) * 0.18) for value in accent)


def across(count):
    """How many of the pictures of a panel are in a row."""
    return count if count <= ACROSS else (count + 1) // 2


def panel(x, wide, top, count):
    """Where the panel over a view is, whose picture is so wide, `count` kinds in it: its (left, top, wide, high), the (left, top)
    of each picture."""
    row = across(count)
    over = row * SMALL[0] + (row - 1) * APART + 2 * AROUND
    left = max(SIDE, min(1920 - SIDE - over, x + wide / 2 - over / 2))
    high = AROUND + (SMALL[1] + FOOT) * (1 if row == count else 2)
    up = top - OVER - LIFT - high
    return (left, up, over, high), [(left + AROUND + k % row * (SMALL[0] + APART), up + AROUND + k // row * (SMALL[1] + FOOT)) for k in range(count)]


def _ground(file, count):
    """The panel's own picture for so many, its corners as round whatever its size; `file`: that for two."""
    row = across(count)
    return file if count == 2 else file.replace("menu_panel", "menu_panel_%d%s" % (row, "" if row == count else "x2"))


def picture_of(name, around=False, square=False, kind=""):
    """The file of a view's picture, or of the "frame" of the one the remote is on; `around`: the sound's are around the head;
    `square`: its corners are not round; `kind`: which of them, where there are some (modules.KINDS), else the first."""
    if name in modules.KINDS:
        name += "_" + (kind or modules.KINDS[name][0][0][0])
        name += "_binaural" if around and name.startswith("heat") else ""
    elif around and name == "scene":
        name = "binaural"
    return "menu_%s%s" % (name, ".png" if not square else "_square.png" if name in ("frame", "panel") else "_square.jpg")


def offer(offered=(), now="", focus="", say=None, accent=(255, 255, 255), around=False, square=False, kinds=(), own=()):
    """From the service: what the key will find, nothing if it has no menu to open. `around`: whether the binaural view is on;
    `square`: the corners of the pictures (the setting menu_square); `kinds`: {view: the kind of it chosen last}; `own`: ((one's own
    view, its name, its picture's file or ""), ...), if modules.OWN is offered, `kinds` having the one chosen last."""
    import xbmcgui

    home = xbmcgui.Window(HOME)
    if not offered:
        home.clearProperty(PROPERTY)
        return
    kinds, own = {name: kind for name, kind in dict(kinds).items() if name in offered}, own if modules.OWN in offered else ()
    own = {one: "%s|%s" % (file or picture_of("panel", square=square), name.replace("[", "(").replace("]", ")"))  # [B] means something to Kodi
           for one, name, file in own}
    first = own.get(kinds.get(modules.OWN), next(iter(own.values()), ""))
    if len(own) < 2:
        kinds.pop(modules.OWN, None)  # nothing to choose from: it is there with its own name
    else:
        first = "%s|%s" % (first.partition("|")[0], say(modules.OWN_VIEWS))
    lines = [now, focus if focus in offered else offered[0], " ".join((frame(accent), picture_of("frame", square=square), picture_of("panel", square=square))),
             " ".join("%s-%s" % each for each in kinds.items())]
    lines += ["%s|%s" % (name, first if name == modules.OWN else "%s|%s" % (picture_of(name, around, square, kinds.get(name, "")), say(modules.SHORT[name])))
              for name in offered]
    lines += ["%s-%s|%s|%s" % (name, each, picture_of(name, around, square, each), say(text))
              for name, kind in kinds.items() for each, text in modules.beside(name, kind)]
    lines += ["%s-%s|%s" % (modules.OWN, *each) for each in own.items() if modules.OWN in kinds]
    lines += ["%d|%s" % (text, say(text).upper()) for text, _ in modules.sections(offered)]
    home.setProperty(PROPERTY, "\n".join(lines))


def window(media, told):
    """The menu, made from what offer() said, not shown yet."""
    import time

    import skinfile
    import xbmcgui

    lines = told.split("\n")
    (now, focus, colour, last), rest = lines[:4], [line.split("|", 2) for line in lines[4:]]  # a name may have one too
    colour, around, ground = colour.split()  # the frame's, and its file; the panel's
    views = {line[0]: line[1:] for line in rest if len(line) == 3}  # and "view-kind", those over it
    last = {each.partition("-")[0]: each for each in last.split()}  # the kind of each chosen last
    kinds = {name: [each for each in views if each.startswith(name + "-")] for name in last}
    titles = {int(line[0]): line[1] for line in rest if len(line) == 2}

    class Menu(skinfile.Window):
        def __init__(self):
            super().__init__()  # drawn on 1280 x 720, whatever the screen
            self.offered, self.focus, self.chosen, self.touched = [name for name in views if "-" not in name], focus, None, time.monotonic()
            self.inside = None  # which of the kinds the remote is on, once the panel is open
            self.home, made = xbmcgui.Window(HOME), []
            part = 1 / 1.5

            def image(file, x, y, wide, high, colour="0xFFFFFFFF"):
                made.append(skinfile.Image(round(x * part), round(y * part), round(wide * part), round(high * part),
                                           os.path.join(media, file), colorDiffuse=colour))
                return made[-1]

            def label(text, x, middle, wide, colour, align, font="font12"):
                made.append(skinfile.Label(round(x * part), round((middle - 24) * part), round(wide * part), 32, text, font=font,
                                           textColor=colour, alignment=align))
                return made[-1]

            image("menu_shade.png", 0, SHADE, 1920, 1080 - SHADE)
            tiles, sections, rules, (wide, high), top = places(self.offered)
            for text, x in sections:
                label(titles[text], x + 4, top - OVER, 500, DIM, 0x4, "font10")
            for line in rules:
                image("white.png", line, top, 1.5, NAME + 14 - top, RULE)
            for name, x in tiles.items():
                file, words = views[name]
                image(file, x, top, wide, high)
                image(around, x - FAR, top - FAR, wide + 2 * FAR, high + 2 * FAR, colour).setVisibleCondition(CONDITION % (name + "_tile"))
                if name == now:
                    image("menu_tick.png", x + wide - TICK - EDGE, top + EDGE, TICK, TICK)
                for hue, condition in ((SOFT, "!" + CONDITION % name), (BRIGHT, CONDITION % name)):
                    left, most, font = under(x, wide)
                    label(words, left, NAME, most, hue, 0x6, font).setVisibleCondition(condition)
            image("menu_down.png", 960 - UP_MARK[0] / 2, BOTTOM - UP_MARK[1] / 2, *UP_MARK)
            closed = len(made)  # so far
            for name in kinds:
                (left, up, over, tall), corners = panel(tiles[name], wide, top, len(kinds[name]))
                opened = CONDITION % (name + "_open")
                image(_ground(ground, len(corners)), left, up, over, tall).setVisibleCondition(opened)
                for each, (x, first) in zip(kinds[name], corners):
                    file, words = views[each]
                    image(file, x, first, *SMALL).setVisibleCondition(opened)
                    image(around, x - FAR, first - FAR, SMALL[0] + 2 * FAR, SMALL[1] + 2 * FAR, colour).setVisibleCondition(CONDITION % _mark(each))
                    if each == last[name]:
                        image("menu_tick.png", x + SMALL[0] - TICK - EDGE, first + EDGE, TICK, TICK).setVisibleCondition(opened)
                    for hue, condition in ((SOFT, opened + " + !" + CONDITION % _mark(each)), (BRIGHT, CONDITION % _mark(each))):
                        label(words, x - APART / 2 + 2, first + SMALL[1] + 27, SMALL[0] + APART - 4, hue, 0x6).setVisibleCondition(condition)
                middle = tiles[name] + (wide - EDGE - UP_MARK[0] / 2 if name == modules.OWN else wide / 2)  # its section's words are over it
                image("menu_up.png", middle - UP_MARK[0] / 2, top - OFF - UP_MARK[1], *UP_MARK).setVisibleCondition(CONDITION % (name + "_tile"))
            for k, control in enumerate(made):
                control.setAnimations([OPENS] if k < closed else [OPENS, APPEARS])
            self.addControls(made)
            self.point()

        def point(self):
            """What is seen by where the remote is: CONDITION with the view; with it and "_tile", or "_open" once its panel is;
            with the kind there."""
            self.home.setProperty(ON, "_%s_%s_" % (self.focus, "open_" + _mark(self.inside) if self.inside else "tile"))

        def onAction(self, action):
            code, self.touched = action.getId(), time.monotonic()
            if code in BACK:
                self.close()
            elif code in (LEFT, RIGHT):
                among = kinds[self.focus] if self.inside else self.offered
                found = among[(among.index(self.inside or self.focus) + (1 if code == RIGHT else -1)) % len(among)]
                self.focus, self.inside = (self.focus, found) if self.inside else (found, None)
                self.point()
            elif code == UP and not self.inside and self.focus in kinds:
                self.inside = last[self.focus]
                self.point()
            elif code in (UP, DOWN) and self.inside:  # to its other row if there is one there, else out by the bottom
                among = kinds[self.focus]
                at, row = among.index(self.inside), across(len(among))
                if code == DOWN:
                    self.inside = among[min(at + row, len(among) - 1)] if at < row < len(among) else None
                elif at >= row:
                    self.inside = among[at - row]
                self.point()
            elif code in (SELECT, DOWN):
                self.chosen = self.inside or self.focus if code == SELECT else SETTINGS
                self.close()

        def onControl(self, control):
            pass

    return Menu()


def _mark(kind):
    """"heat-fog" as the property ON has it."""
    return kind.replace("-", "")


LEFT, RIGHT, UP, DOWN, SELECT = 1, 2, 3, 4, 7
BACK = (9, 10, 13, 92)


def away():
    """A key of ours was pressed: whether the menu was there, or about to be. It goes then."""
    import time

    import xbmcgui

    home = xbmcgui.Window(HOME)
    try:
        there = time.monotonic() - float(home.getProperty(OPEN)) < LOST
    except ValueError:
        return False
    if there:
        home.setProperty(AGAIN, "yes")
    return there


def run(media):
    """The key was pressed: the menu if there is one to open (True), or away with it if it is there. What is over the video, "-" for
    nothing, if it is the settings that are to come now."""
    import time

    import xbmc
    import xbmcgui

    home = xbmcgui.Window(HOME)
    told = home.getProperty(PROPERTY)
    if not told:
        return False
    now, last = time.monotonic(), home.getProperty(PRESSED)
    home.setProperty(PRESSED, "%.2f" % now)
    if last and 0 <= now - float(last) < HELD or away():
        return True
    home.clearProperty(AGAIN)
    home.setProperty(OPEN, "%.1f" % now)
    from _thread import start_new_thread

    import skinfile

    menu, over = window(media, told), []

    def watch():
        """Away with it once its key is pressed again, once nobody touches it, or as the video it is over stops."""
        playing, turn = xbmc.getCondVisibility("Player.HasVideo"), 0
        while not over:
            time.sleep(0.08)
            turn += 1
            if not over and (home.getProperty(AGAIN) or time.monotonic() - menu.touched > IDLE
                             or turn % 3 == 0 and playing and not xbmc.getCondVisibility("Player.HasVideo")):
                menu.close()
                return

    try:
        start_new_thread(watch, ())
        menu.doModal()
        if menu.chosen and menu.chosen != SETTINGS:
            xbmc.executebuiltin("NotifyAll(service.spatialvision,show-%s)" % menu.chosen)
    finally:
        over.append(True)
        home.clearProperty(OPEN)
        home.clearProperty(ON)
        home.clearProperty(AGAIN)
        skinfile.keep(menu)
    return told.partition("\n")[0] or "-" if menu.chosen == SETTINGS else True
