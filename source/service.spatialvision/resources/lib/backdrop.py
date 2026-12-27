"""What one of one's own views stands on over the video once its modules take all of it: as with « Tableau de bord », nothing of the
video is seen between them, nor around.

It is made before them all: Kodi draws what comes later over what was there. It is there with the first of them, and goes with the last.
"""

import os

import xbmcgui

FULLSCREEN_VIDEO = 12005
AWAY = -400, -400, 1, 1


class Backdrop:
    """In four parts, around the picture where the video chip draws that: it is under all that Kodi draws. Else the first is all of it."""

    def __init__(self, media):
        self._window = xbmcgui.Window(FULLSCREEN_VIDEO)
        k = (self._window.getHeight() or 1080) / 1080.0  # skins lay their windows out at 1080 or 720 lines
        self._wide, self._high, self._told, self._lost = round(1920 * k), round(1080 * k), (0, None), False
        self._parts = [xbmcgui.ControlImage(*AWAY, os.path.join(media, "white.png"), 0, "0xFF000000") for _ in range(4)]
        self._window.addControls(self._parts)

    def show(self, opacity, hole=None):
        """As opaque as that, in %: 0 for nothing. `hole`: (left, top, wide, high) in the window's points, None for none."""
        if self._told == (opacity, hole) or self._lost:
            return
        self._told, wide, high = (opacity, hole), self._wide, self._high
        places = [(0, 0, wide, high)] if opacity else []
        if opacity and hole:
            left, top = max(0, hole[0]), max(0, hole[1])
            right, foot = min(wide, hole[0] + hole[2]), min(high, hole[1] + hole[3])
            places = [(0, 0, wide, top), (0, foot, wide, high - foot), (0, top, left, foot - top), (right, top, wide - right, foot - top)]
        try:
            for part, place in zip(self._parts, places + [AWAY] * 4):
                x, y, across, down = place if min(place[2:]) > 0 else AWAY
                if opacity:  # for Kodi, nothing at all is no colour to go by: all of it would be white
                    part.setColorDiffuse("0x%02X000000" % round(2.55 * opacity))
                part.setWidth(across), part.setHeight(down), part.setPosition(x, y)
        except RuntimeError:
            self._lost = True  # the skin was reloaded and took them with it: another would be over the modules

    def close(self):
        try:
            self._window.removeControls(self._parts)
        except RuntimeError:
            pass