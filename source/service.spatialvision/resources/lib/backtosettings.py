"""Back to the add-on's settings once one of its windows is closed, on the button that opened it.

Kodi closes the settings before it runs a button's window (<close>true</close> in settings.xml): it so
saves first what was changed in them, and the window reads it. They are opened again here, on the tab
and the button where they were; if Kodi does not let that be done, on their first tab.
"""

import os
import xml.etree.ElementTree as ET

import xbmc
import xbmcgui

# Kodi's settings dialog (GUIDialogSettingsBase.h): the id of its first tab, and of its first row; those
# after have the next ones: a group's title is one, and so is the line between two groups. Kodi does not say what
# is written on them but on the one the remote is on.
FIRST_TAB, FIRST_ROW = -200, -180
TABS, ROWS = 20, 120  # as many as there may be
SETTINGS_DIALOG, SETTINGS_ID = "Window.IsActive(addonsettings)", 10140


def _labels(addon, kind):
    """(the tab's place among them, its words, the button's place in it, its words) of the button that runs `kind`, as
    the settings say them."""
    path = os.path.join(addon.getAddonInfo("path"), "resources", "settings.xml")
    say = addon.getLocalizedString
    wanted = "runscript(%s,%s" % (addon.getAddonInfo("id"), kind)
    for place, category in enumerate(ET.parse(path).getroot().iter("category")):
        row = -1  # no line above the first group
        for group in category.iter("group"):
            row += 1 + (int(group.get("label") or 0) > 0)
            for setting in group.iter("setting"):
                data = (setting.findtext("data") or "").lower().replace(" ", "")
                if data.startswith(wanted + ",") or data.startswith(wanted + ")"):
                    return place, say(int(category.get("label"))), row, say(int(setting.get("label")))
                row += 1
    return 0, None, 0, None


def _on(control):
    """Whether the remote is on that control."""
    return xbmc.getInfoLabel("System.CurrentControlId") == str(control)


def _focus(controls, words):
    """Put the focus on the one of the controls that shows those words, the first tried first: True if there is one."""
    if not words:
        return False
    for control in controls:
        xbmc.executebuiltin("SetFocus(%d)" % control, True)
        if _on(control) and xbmc.getInfoLabel("System.CurrentControl").strip() == words:
            return True
    return False


def _buttons():
    """The rows of the tab chosen that are buttons, for a Kodi that places them another way."""
    dialog = xbmcgui.Window(SETTINGS_ID)
    for control in range(FIRST_ROW, FIRST_ROW + ROWS):
        try:
            if isinstance(dialog.getControl(control), xbmcgui.ControlButton):
                yield control
        except RuntimeError as error:
            if "Non-Existent" in str(error):  # past the last one; the others are of a kind scripts do not have
                return


def reopen(addon, kind):
    """The settings again, on the tab and the button of `kind` ("scene", "speakers", "address", ...)."""
    try:
        place, tab, row, button = _labels(addon, kind)
    except (OSError, ET.ParseError, ValueError, TypeError):
        place, tab, row, button = 0, None, 0, None
    xbmc.executebuiltin("Addon.OpenSettings(%s)" % addon.getAddonInfo("id"))
    monitor = xbmc.Monitor()
    for _ in range(250):  # up to 5 s for them to be there, the remote on their first tab
        if xbmc.getCondVisibility(SETTINGS_DIALOG) and _on(FIRST_TAB):
            break
        if monitor.waitForAbort(0.02):
            return
    else:
        return
    tabs = [FIRST_TAB + k for k in range(TABS)]
    tabs.insert(0, tabs.pop(place))  # where it should be, tried first
    if not _focus(tabs, tab):  # the tab's rows are made as it gets the focus
        return
    for _ in range(3):
        if _focus([FIRST_ROW + row], button) or monitor.waitForAbort(0.05):
            return
    _focus(_buttons(), button)
