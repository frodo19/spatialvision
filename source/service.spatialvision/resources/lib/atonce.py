"""Several of Kodi's controls changed at the same moment.

An add-on's call that changes a control waits until Kodi's drawing lets it in: once for each picture its interface draws, for a few
thousandths of a second. Calls made one after the other seldom all get in at the same time: three pictures then take two or three
of Kodi's, and what goes with a film at 24 pictures a second only follows one in two. Here each has a thread of its own, and all
wait at that door together: it opens once for them all.

Those that go on with the video come before all that is not urgent (first(), last()).

These threads end before the controls are taken off their window, as all that call Kodi do (ending.over()).
"""

import os
import queue
import threading

URGENT = 1  # of the 99 there are: before all that is not urgent


def first():
    """Have this thread woken at once, whatever else is done: it has next to nothing to do, but Kodi keeps its door open for
    some thousandths of a second only, and gives its add-ons' threads less than all others."""
    _come("SCHED_RR", URGENT)


def last():
    """Have it wait for its turn again, as all others."""
    _come("SCHED_OTHER", 0)


def _come(how, before):
    try:
        os.sched_setscheduler(threading.get_native_id(), getattr(os, how), os.sched_param(before))
    except (AttributeError, OSError):
        pass


class Together:
    def __init__(self, name, begin=None):
        """`begin`: what each thread does first, if anything."""
        self.threads, self._name, self._begin = [], name, begin
        self._asked, self._done = [], queue.SimpleQueue()

    def __call__(self, calls):
        """Make these calls, [(function, what it is told...)], and come back once all are done. RuntimeError if one could not be."""
        while len(self.threads) < len(calls) - 1:
            self._asked.append(queue.SimpleQueue())
            self.threads.append(threading.Thread(target=self._wait, args=(self._asked[-1],), name=self._name, daemon=True))
            self.threads[-1].start()
        others = calls[1:]
        for asked, call in zip(self._asked, others):
            asked.put(call)
        wrong = self._make(calls[0]) if calls else None
        for _ in others:
            wrong = self._done.get() or wrong
        if wrong:
            raise wrong

    @staticmethod
    def _make(call):
        try:
            call[0](*call[1:])
        except RuntimeError as err:  # the window is gone
            return err

    def _wait(self, asked):
        if self._begin:
            self._begin()
        for call in iter(asked.get, None):
            self._done.put(self._make(call))

    def leave(self):
        """Its threads end, once they have made what they were asked for."""
        for asked in self._asked:
            asked.put(None)