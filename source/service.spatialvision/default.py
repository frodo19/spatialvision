"""Over a video, open the shortcut's menu, or show or hide its only view: bind RunAddon(service.spatialvision) to a remote key.
Without a video, open the settings.

RunScript(service.spatialvision,settings) opens them on one large page (resources/lib/settingspage.py), and
RunScript(service.spatialvision,side) on a panel at the side of the video (settingsside.py).
RunScript(service.spatialvision,address) shows the web page's address instead, as the settings do;
RunScript(service.spatialvision,key) lets the key that shows or hides the room be chosen;
RunScript(service.spatialvision,menu) lets what that key offers be chosen (resources/lib/menuwindow.py);
RunScript(service.spatialvision,speakers) opens the speaker layout window (resources/lib/layoutwindow.py);
RunScript(service.spatialvision,window), (...,scene), (...,palette) and (...,binaural) open the appearance windows
(colourwindow.py).
RunScript(service.spatialvision,picture) shows or hides the picture's analysis (resources/lib/picture.py), for a remote
key of its own; (...,picturelook) opens its window (picturewindow.py).
A last ",settings", as the settings' buttons have it, opens the settings again after (backtosettings.py).
"""

import os
import sys

# Kodi's scripts share one Python, where one at work lets another wait 5 ms, at each call to Kodi: a window has
# hundreds of them. While one of ours is open they give way ten times as soon.
USUAL, SOON = 0.005, 0.0005
sys.setswitchinterval(SOON)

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
    import skinfile

    folder = xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))
    os.makedirs(folder, exist_ok=True)
    # A name for each address: Kodi keeps the pictures it has shown.
    picture = os.path.join(folder, "address-%s-%d.png" % (here.replace(":", "_"), port))
    if not os.path.exists(picture):
        with open(picture, "wb") as file:
            file.write(qr.png(link))
    window = _Address(link.rstrip("/"), picture, (words(32057), words(32058)))
    window.doModal()
    skinfile.keep(window)


ASKED = sys.argv[1:]
FROM_SETTINGS = ASKED[1:] == ["settings"]  # a settings' button: they are opened again after
if FROM_SETTINGS:
    ASKED = ASKED[:1]
if ASKED in ([], ["settings"], ["side"], ["key"], ["menu"], ["speakers"], ["window"], ["scene"], ["palette"], ["binaural"], ["picture"], ["picturelook"]) or FROM_SETTINGS:
    sys.path.insert(0, os.path.join(ADDON.getAddonInfo("path"), "resources", "lib"))
try:
    if ASKED == ["address"]:
        address()
    elif ASKED == ["settings"] or not ASKED and not xbmc.getCondVisibility("Player.HasVideo"):
        import settingspage

        settingspage.run(ADDON)
    elif ASKED == ["side"]:
        import settingsside

        settingsside.run(ADDON)
    elif ASKED == ["key"]:
        import remotekey

        remotekey.run(ADDON)
    elif ASKED == ["menu"]:
        import menuwindow

        menuwindow.run(ADDON)
    elif ASKED == ["picturelook"]:
        import picturewindow

        picturewindow.run(ADDON)
    elif ASKED == ["picture"]:
        import quickmenu

        if not quickmenu.away():  # over the shortcut's menu, it only closes that
            xbmc.executebuiltin("NotifyAll(service.spatialvision,picture)")
    elif ASKED == ["speakers"]:
        import layoutwindow

        layoutwindow.run(ADDON)
    elif ASKED in (["window"], ["scene"], ["palette"], ["binaural"]):
        import colourwindow

        colourwindow.run(ADDON, ASKED[0])
    elif not FROM_SETTINGS:
        import quickmenu

        chosen = quickmenu.run(os.path.join(ADDON.getAddonInfo("path"), "resources", "media"))
        if not chosen:
            xbmc.executebuiltin("NotifyAll(service.spatialvision,toggle)")
        elif chosen is not True:  # its settings
            import settingsside

            settingsside.run(ADDON, settingsside.tab_of(chosen, ADDON.getSettingBool("binaural")))
finally:
    try:
        if FROM_SETTINGS:
            import backtosettings

            backtosettings.reopen(ADDON, ASKED[0])
    finally:
        sys.setswitchinterval(USUAL)
        if "skinfile" in sys.modules:
            sys.modules["skinfile"].leave()  # the window closed is freed only now
