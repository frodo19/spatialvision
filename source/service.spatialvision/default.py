"""Show or hide the room; bind RunAddon(service.spatialvision) to a remote key.

RunScript(service.spatialvision,address) shows the web page's address instead, as the settings do;
RunScript(service.spatialvision,key) lets the key that shows or hides the room be chosen;
RunScript(service.spatialvision,speakers) opens the speaker layout window (resources/lib/layoutwindow.py);
RunScript(service.spatialvision,window), (...,scene) and (...,palette) open the appearance windows (colourwindow.py).
A last ",settings", as the settings' buttons have it, opens the settings again after (backtosettings.py).
"""

import os
import sys

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

ADDON = xbmcaddon.Addon("service.spatialvision")
CLOSE = (9, 10, 13, 92, 7, 100, 101, 103)  # back, menu, stop, OK and a click: any of them closes it


class _Address(xbmcgui.WindowDialog):
    """The address in big letters, and a QR code of it for a phone's camera."""

    def __init__(self, address, picture, words):
        super().__init__()  # drawn on 1280 x 720, whatever the screen
        self.addControl(xbmcgui.ControlImage(0, 0, 1280, 720, os.path.join(
            ADDON.getAddonInfo("path"), "resources", "media", "dim.png")))
        self.addControl(xbmcgui.ControlImage(200, 200, 320, 320, picture))
        # font13 is in every skin; a text box wraps what is long.
        told = xbmcgui.ControlTextBox(580, 222, 500, 100, "font13", "0xFFD0D6DE")
        self.addControl(told)
        told.setText(words[0])
        self.addControl(xbmcgui.ControlLabel(580, 335, 620, 40, "[B]%s[/B]" % address, "font13", "0xFFFFFFFF"))
        self.addControl(xbmcgui.ControlLabel(580, 395, 620, 40, words[1], "font13", "0xFF9AA3AE"))

    def onAction(self, action):
        if action.getId() in CLOSE:
            self.close()

    def onControl(self, control):
        self.close()


def address():
    sys.path.insert(0, os.path.join(ADDON.getAddonInfo("path"), "resources", "lib"))
    import words as said  # the add-on's language (the setting « Language »)

    words = said.sayer(ADDON)
    if not ADDON.getSettingBool("web"):
        xbmcgui.Dialog().ok("Spatial Vision", words(32059))
        return
    here = xbmc.getIPAddress() or "127.0.0.1"
    port = ADDON.getSettingInt("web_port")
    link = "http://%s:%d/" % (here, port)
    import qr

    folder = xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))
    os.makedirs(folder, exist_ok=True)
    # A name for each address: Kodi keeps the pictures it has shown.
    picture = os.path.join(folder, "address-%s-%d.png" % (here.replace(":", "_"), port))
    if not os.path.exists(picture):
        with open(picture, "wb") as file:
            file.write(qr.png(link))
    window = _Address(link.rstrip("/"), picture, (words(32057), words(32058)))
    window.doModal()
    del window


ASKED = sys.argv[1:]
FROM_SETTINGS = ASKED[1:] == ["settings"]  # a settings' button: they are opened again after
if FROM_SETTINGS:
    ASKED = ASKED[:1]
if ASKED in (["key"], ["speakers"], ["window"], ["scene"], ["palette"]) or FROM_SETTINGS:
    sys.path.insert(0, os.path.join(ADDON.getAddonInfo("path"), "resources", "lib"))
try:
    if ASKED == ["address"]:
        address()
    elif ASKED == ["key"]:
        import remotekey

        remotekey.run(ADDON)
    elif ASKED == ["speakers"]:
        import layoutwindow

        layoutwindow.run(ADDON)
    elif ASKED in (["window"], ["scene"], ["palette"]):
        import colourwindow

        colourwindow.run(ADDON, ASKED[0])
    elif not FROM_SETTINGS:
        xbmc.executebuiltin("NotifyAll(service.spatialvision,toggle)")
finally:
    if FROM_SETTINGS:
        import backtosettings

        backtosettings.reopen(ADDON, ASKED[0])
