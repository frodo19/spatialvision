"""How what works beside the add-on ends. First, a process that has the chip copy the video's picture (capture.py) ends: never in the middle of a copy.

The chip copies by itself, while the process does something else, and the device does not wait for it when it is closed: it gives
that memory back to the system at once. If the process is killed just then, the chip goes on writing where something else may
be by now. So the process waits for the chip before it leaves (Camera.end()), be it told to leave by the system, as when
Kodi stops or crashes; and whoever has started it only kills it if it does not leave when told to. What it must not be cut short
in, a picture that several threads read, is done to its end first (whole()).
"""

import contextlib
import signal
import subprocess
import sys
import threading
import time

SOON, LONG = 1.0, 3.0  # seconds it has to leave by itself, then once told to
LAST = 10.0  # seconds a thread may take for its last call: Kodi stands still at times


_gentle, _inside, _told = False, 0, False  # whether this is such a process; how many whole() its main thread is in, where it is told; whether it was, meanwhile


def _leave(*_):
    global _told

    signal.signal(signal.SIGTERM, signal.SIG_IGN)  # once is enough: it is on its way
    if _inside:
        _told = True
    else:
        sys.exit(0)


@contextlib.contextmanager
def whole():
    """What is done in here is not cut short: told to leave meanwhile, the process does so right after."""
    global _inside, _told

    if threading.current_thread() is not threading.main_thread():  # no other is told anything
        yield
        return
    _inside += 1
    try:
        yield
    finally:
        _inside -= 1
        if _told and not _inside:
            _told = False
            sys.exit(0)


def gently():
    """In such a process, as it starts: told to leave, it does so as usual, all that is to be done at the end with it."""
    global _gentle

    _gentle = True
    signal.signal(signal.SIGTERM, _leave)


def already():
    """It is at its end: told to leave now, it goes on with that."""
    if _gentle:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)


def dismiss(process):
    """Such a process, whose way in was closed: wait until it is gone."""
    for told, seconds in ((None, SOON), (process.terminate, LONG), (process.kill, None)):
        if told:
            told()
        try:
            process.wait(seconds)
            return
        except subprocess.TimeoutExpired:
            pass


def over(threads):
    """Threads that call Kodi's controls, told to end: wait until they have. Whether they have; only then may the controls be taken off
    the window: Kodi frees each at once, and goes down if a call for it was still waiting to get in."""
    until = time.monotonic() + LAST
    threads = [thread for thread in threads if thread is not threading.current_thread()]
    for thread in threads:
        while thread.is_alive() and time.monotonic() < until:
            thread.join(0.25)
    return not any(thread.is_alive() for thread in threads)
