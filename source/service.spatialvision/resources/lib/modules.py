"""What the remote's shortcut key offers during a film: the sound's views, those of the picture's analysis, then the playback info.

One's own views, made on the web page (views.py), come before them, as one: OWN.
One of them only is over the video at a time. The setting remote_menu has those chosen (menuwindow.py): the key opens a
small menu of them (quickmenu.py), or shows and hides the only one there is.
Nothing is imported here, nor what takes long: the key waits for it.
"""

SOUND = ("scene", "heat")  # in the room, or around the head while Kodi plays for headphones (the setting binaural, viewer.Viewer._headphones())
PICTURE = {"hdr": "heat", "wide": "wide", "tools": None, "board": "heat"}  # -> what they show of the picture (scopes.VIEWS); the last, as chosen
INFOS = ("playback",)  # infos.py
MODULES = SOUND + tuple(PICTURE) + INFOS
LEFT = "tools", "board", *INFOS  # those the key that goes back takes away, before it does anything to the video (remotekey.Above)
WORDS = {"scene": 32615, "heat": 32614, "hdr": 32455, "wide": 32456, "tools": 32607, "board": 32610, "playback": 32667}
SHORT = dict(WORDS, heat=32037, hdr=32037, playback=32665)  # in the menu itself, where « Audio », « HDR » or « Infos » is written over them
SECTIONS = ((32616, SOUND), (32617, tuple(PICTURE)), (32664, INFOS))
# The settings at the side of the video (settingsside.py): set in Kodi's home window while they are there; how the service is told what is to be
# seen beside them.
SIDE_OPEN, SIDE_TOLD = "spatialvision.side", "side-"
OWN, OWN_VIEWS = "own", 32806  # and what is written over them
# What some have to choose from, in the menu itself: (kind, its text), first those of immersive sound, then of the others;
# of the dashboard, the picture beside its tools.
KINDS = {"heat": ((("fog", 32034), ("dots", 32035)), (("sheet", 32040), ("balls", 32042))), "board": ((("heat", 32037), ("wide", 32456)),)}


def beside(module, kind):
    """Those there are to choose from where that one is: ((kind, its text)...), nothing if the module has no such kind."""
    return next((each for each in KINDS.get(module, ()) if kind in dict(each)), ())


def of(text):
    """Those the setting has, in their order: the 3D view if there is none."""
    named = text.split()
    return [name for name in MODULES if name in named] or [MODULES[0]]


def sections(offered):
    """((a section's text, all it may have), ...) of the menu that offers those."""
    return (((OWN_VIEWS, (OWN,)),) if OWN in offered else ()) + SECTIONS


def named(module):
    """The analysis's own way to say it -> the module."""
    return next(name for name, view in PICTURE.items() if view == module)
