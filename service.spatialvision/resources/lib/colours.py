"""The colours one may choose: of the objects, by their height, and of the heat map, by how loud.

The settings keep them as words (colourwindow.py writes them):
  ball_colours  "default;9,1" or "custom;9,1": the colours from ear height to the ceiling, 1 to 4
  speaker_colours  "default;5,3,0" or "custom;...": as the speakers light up, quiet to loud, 2 to 4
  heat_colours  0 the VU meter, 1 the weather map, 2 one's own, 3 neon; heat_custom "5,3,1,0", 2 to 4 colours
Each colour is its number in CHOICES, as the windows show them, with a name (string 32340 on).
No Kodi import here: the tests and the web page's server share it.
"""

# Red, orange, amber, yellow, lime, green, emerald, turquoise, cyan, sky blue, blue, indigo, violet,
# magenta, pink, white.
CHOICES = (
    (235, 60, 50), (255, 150, 40), (255, 190, 40), (255, 226, 52), (180, 230, 60), (70, 200, 90),
    (30, 170, 120), (40, 200, 190), (40, 200, 240), (64, 196, 255), (40, 110, 230), (80, 70, 200),
    (150, 90, 230), (220, 70, 200), (255, 120, 170), (240, 244, 250),
)
NAMES = 32340  # the name of CHOICES[0]; those after it follow
BALLS = ((64, 196, 255), (255, 170, 48))  # the objects' own: sky blue at ear height, orange at the ceiling
BALL_FIRST = (9, 1)  # what one's own colours of the objects are at first: about the same
HEAT_FIRST = (5, 3, 1, 0)  # and of the heat map: green, yellow, orange, red
SPEAKER_FIRST = (5, 3, 0)  # and of the speakers as they light up: green, yellow, red
PALETTES = ("green", "weather", "custom", "neon")  # heat_colours, as heat.COLOURS has them but "custom"; 1 at first
SHOWN = ("weather", "neon", "green", "custom")  # in the order the window and the page show them: the first one first


def numbers(text, least, most, first):
    """"9,1" as the settings keep it: so many of CHOICES, else `first`."""
    found = []
    for part in (text or "").split(","):
        try:
            number = int(part)
        except ValueError:
            continue
        if 0 <= number < len(CHOICES):
            found.append(number)
    return tuple(found[:most]) if len(found) >= least else tuple(first)


def written(chosen):
    return ",".join(str(number) for number in chosen)


def blend(rgbs, part):
    """The colour that far along these, 0 to 1, each blended into the next."""
    if len(rgbs) == 1:
        return tuple(rgbs[0])
    at = min(1.0, max(0.0, part)) * (len(rgbs) - 1)
    k = min(int(at), len(rgbs) - 2)
    rest = at - k
    return tuple(a + (b - a) * rest for a, b in zip(rgbs[k], rgbs[k + 1]))


def ball_setting(text):
    """(whether one's own colours are wanted, their numbers) from the setting ball_colours."""
    mode, _, chosen = (text or "").partition(";")
    return mode == "custom", numbers(chosen, 1, 4, BALL_FIRST)


def ball_written(custom, chosen):
    return "%s;%s" % ("custom" if custom else "default", written(chosen))


def ball_rgbs(custom, chosen):
    """The objects' colours from ear height to the ceiling."""
    return [CHOICES[number] for number in chosen] if custom else list(BALLS)


def speaker_setting(text):
    """(whether one's own colours are wanted, their numbers) from the setting speaker_colours."""
    mode, _, chosen = (text or "").partition(";")
    return mode == "custom", numbers(chosen, 2, 4, SPEAKER_FIRST)


def speaker_written(custom, chosen):
    return "%s;%s" % ("custom" if custom else "default", written(chosen))


def loudness(custom, chosen, stops):
    """The speakers' (dB, opacity, colour) stops as they light up (scene.LOUDNESS is `stops`): their own,
    or one's own colours spread over the sounds heard, the silent one as dark as the faintest."""
    if not custom:
        return tuple(stops)
    rgbs = [CHOICES[number] for number in chosen]
    heard = len(stops) - 1
    out = []
    for k, (level, opacity, _) in enumerate(stops):
        part = max(0, k - 1) / float(max(1, heard - 1))
        shade = 0.5 if k <= 1 else 1.0
        out.append((level, opacity, tuple(int(round(c * shade)) for c in blend(rgbs, part))))
    return tuple(out)


def heat_palette(chosen, stops):
    """A heat map's palette of one's own colours: the dB and opacity of `stops` (a palette of heat.COLOURS),
    each with the colour as far along them as it is among the stops; the quietest a little darker, as in
    the palettes made."""
    rgbs = [CHOICES[number] for number in chosen]
    out = []
    for k, (level, opacity, _) in enumerate(stops):
        part = k / float(len(stops) - 1)
        shade = min(1.0, 0.45 + 1.375 * part)
        out.append((level, opacity, tuple(int(round(c * shade)) for c in blend(rgbs, part))))
    return tuple(out)
