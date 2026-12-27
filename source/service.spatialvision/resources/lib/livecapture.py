"""Kodi's own picture of the video, for boxes without Amlogic's chip (LibreELEC on a PC): see capture.LIVE.

Only Kodi itself can take it (xbmc.RenderCapture), so this runs in the service, in a thread. The processes that measure the picture
(capture.Camera) say which sizes they want by touching a file for each, and read what is left for them in the same folder: a header
(capture.Camera._HEAD) and the points, blue, green and red of each. Only what is wanted is taken, and only while a video plays.
"""

import os
import struct
import threading
import time

import xbmc

import capture

AGE = 3.0  # seconds a size is still wanted after its file was touched
IDLE = 0.4  # seconds between two looks while there is nothing to take
WAIT = 100  # milliseconds Kodi may take for a picture
HEAD = capture.Camera._HEAD


class Grabber(threading.Thread):
    def __init__(self, log):
        super().__init__(name="spatialvision-live", daemon=True)
        self._log, self._halt = log, threading.Event()
        self._eyes, self._count, self._failed = {}, 0, 0.0

    def run(self):
        try:
            os.makedirs(capture.LIVE_DIR, exist_ok=True)
            self._clean()
        except OSError as err:
            self._log("picture analysis: no place for Kodi's pictures: %s" % err)
            return
        player = xbmc.Player()
        while not self._halt.is_set():
            try:
                sizes = self._wanted() if player.isPlayingVideo() else []
                if not sizes:
                    self._halt.wait(IDLE)
                    continue
                began = time.monotonic()
                for size in sizes:
                    self._take(size)
                self._halt.wait(max(0.0, 0.02 - (time.monotonic() - began)))
            except Exception as err:  # never ends the add-on's service
                if time.monotonic() - self._failed > 60:
                    self._log("picture analysis: Kodi's picture: %s" % err)
                self._failed = time.monotonic()
                self._halt.wait(1.0)

    def end(self):
        self._halt.set()

    def _clean(self):
        for name in os.listdir(capture.LIVE_DIR):
            try:
                os.remove(os.path.join(capture.LIVE_DIR, name))
            except OSError:
                pass

    @staticmethod
    def _wanted():
        now, sizes = time.time(), []
        for name in os.listdir(capture.LIVE_DIR):
            if name.startswith("want-"):
                try:
                    wide, _, high = name[5:].partition("x")
                    if now - os.stat(os.path.join(capture.LIVE_DIR, name)).st_mtime < AGE:
                        sizes.append((int(wide), int(high)))
                except (OSError, ValueError):
                    pass
        return sizes

    def _take(self, size):
        wide, high = size
        eye = self._eyes.setdefault(size, xbmc.RenderCapture())
        eye.capture(wide, high)
        data = None
        for _ in range(4):
            try:
                data = eye.getImage(WAIT)
            except TypeError:
                data = eye.getImage()
            if data and len(data) >= wide * high * 4:
                break
            data = None
        if not data or (getattr(eye, "getWidth", lambda: wide)(), getattr(eye, "getHeight", lambda: high)()) != (wide, high):
            return
        data = bytes(data)[: wide * high * 4]  # blue, green, red, opaque, as Kodi names it (capture.Camera wants the first three)
        points = bytearray(wide * high * 3)
        for colour in range(3):
            points[colour::3] = data[colour::4]
        self._count += 1
        path = os.path.join(capture.LIVE_DIR, "frame-%dx%d" % (wide, high))
        file = os.open(path, os.O_WRONLY | os.O_CREAT, 0o600)
        try:
            os.pwrite(file, HEAD.pack(b"picture1", wide, high, 0), 0)  # unreadable while the points are written
            os.pwrite(file, points, HEAD.size)
            os.pwrite(file, HEAD.pack(b"picture1", wide, high, self._count), 0)
        finally:
            os.close(file)
