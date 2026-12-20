"""Back to the add-on's settings once one of its windows is closed, on the button that opened it.

Kodi closes the settings before it runs a button's window (<close>true</close> in settings.xml): it so
saves first what was changed in them, and the window reads it. They are opened again here, on the tab
and the button where they were; if Kodi does not let that be done, on their first tab.
"""

import os
import xml.etree.ElementTree as ET

import xbmc

# Kodi's settings dialog (GUIDialogSettingsBase.h): the id of its first tab, and of its first row; those
# after have the next ones.
FIRST_TAB, FIRST_ROW = -200, -180
TABS, ROWS = 20, 120  # as many as there may be
SETTINGS_DIALOG = "Window.IsActive(addonsettings)"


def _labels(addon, kind):
    """(the tab's words, the button's words) of the button that runs `kind`, as the settings say them."""
    path = os.path.join(addon.getAddonInfo("path"), "resources", "settings.xml")
    say = addon.getLocalizedString
    wanted = "runscript(%s,%s" % (addon.getAddonInfo("id"), kind)
    for category in ET.parse(path).getroot().iter("category"):
        for setting in category.iter("setting"):
            data = (setting.findtext("data") or "").lower().replace(" ", "")
            if data.startswith(wanted + ",") or data.startswith(wanted + ")"):
                return say(int(category.get("label"))), say(int(setting.get("label")))
    return None, None


def _words(control):
    return xbmc.getInfoLabel("Control.GetLabel(%d)" % control).strip()


def _focus(first, count, words):
    """Put the focus on the control from `first` on that shows those words: True if there is one."""
    if not words:
        return False
    for control in range(first, first + count):
        if _words(control) == words:
            xbmc.executebuiltin("SetFocus(%d)" % control, True)
            return True
    return False


def reopen(addon, kind):
    """The settings again, on the tab and the button of `kind` ("scene", "speakers", "address", ...)."""
    try:
        tab, button = _labels(addon, kind)
    except (OSError, ET.ParseError, ValueError, TypeError):
        tab = button = None
    xbmc.executebuiltin("Addon.OpenSettings(%s)" % addon.getAddonInfo("id"))
    monitor = xbmc.Monitor()
    for _ in range(50):  # up to 5 s for them to be there, with their tabs
        if xbmc.getCondVisibility(SETTINGS_DIALOG) and _words(FIRST_TAB):
            break
        if monitor.waitForAbort(0.1):
            return
    else:
        return
    if not _focus(FIRST_TAB, TABS, tab):  # the tab's rows are made as it gets the focus
        return
    for _ in range(20):
        if _focus(FIRST_ROW, ROWS, button) or monitor.waitForAbort(0.05):
            return
