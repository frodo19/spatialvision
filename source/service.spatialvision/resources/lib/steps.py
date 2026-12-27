"""One picture further, or back, as exactly that many as asked for: what Kodi can do of it, and the way to it.

Held, Kodi goes on by a few pictures when asked (PlayerControl(FrameAdvance(n))), exactly, 10 at most at once. It cannot go
back: sought while it is held, it stops at the last picture before that a video can begin with, some seconds earlier. So the way
back is that one, then so many further. How many there are is told by its time, before and after: it is not that of the picture
itself, but as far off everywhere, or nearly. Where the video chip tells which picture there is, and was seen to agree with that,
it has the last word.

Once it went on by a picture, Kodi asks the decoder for more of them for as long as it is held. With a film of two layers
(Dolby Vision's FEL) it has the decoder begin anew after 5 seconds without one, and again and again: no picture ever comes then.
So such a film is calmed (the player's calm()) once all is done, and before it goes on if that was some time ago.

Nothing waits here: tick() is called again and again, and does what is next. What comes meanwhile adds up.
"""

import time

from clock import AWAY, STEPPED

MOST = 10  # pictures at once
SETTLE = 0.3  # seconds without a change after which a time told is where the film is: Kodi renews it five times a second
LATE = 2.0  # seconds after which what was asked for is not to come any more
GOING, WHOLE = 4.0, 1.0  # the same for a place it was sought to, which takes longer; and if the picture is another one
PATIENCE = 4.0  # seconds a pause may take
FURTHER = (0.0, 0.5, 1.5, 4.0, 10.0)  # seconds sought before the picture wanted, one try after the other
TRIES = 3  # that lead nowhere, and it is left there
CALM = 3.0  # seconds after which it is calmed again before it goes on
SHORT = 3  # pictures Kodi's time may be ahead of the one there is, or behind it, now and then after an advance
SUM = 24  # that many together, at most, once it is sought after some of those


def exact(rate):
    """The pictures a second Kodi says, "23.976", as they are: 24000/1001."""
    for whole in (24, 30, 48, 60, 72, 96, 120):
        if abs(rate - whole * 1000 / 1001) < 0.004:
            return whole * 1000 / 1001
    return rate


class Steps:
    """`player` is asked: film(), what plays; told(), Kodi's time in seconds; held(), for how many seconds it has been, None if it
    is not; shown(), the time of the picture there is by the chip's own count, or None; and to pause(), seek(seconds),
    advance(pictures), and calm(), which says whether this film needs it."""

    def __init__(self, player, clock=time.monotonic):
        self._player, self._clock = player, clock
        self.busy = False
        self.sought = 0  # how many times it was sought from here
        # What plays; whether the chip's count was seen to go with Kodi's time there, or not to, or alone; whether that time goes.
        self._film, self._sure, self._timed = None, None, False
        self._rest = None  # Kodi's time once all was done: as long as it is that, what was known of where the film is still is
        self._used = self._away = False  # whether this pause had any; whether it is on its way back
        self._last, self._since = None, 0.0  # what is told, and since when
        self._loose, self._calmed = False, None  # whether Kodi goes on asking the decoder; when it was last calmed
        self._tells, self._righted = False, 0  # whether the chip was seen to go as Kodi's time does; how often it was set right by it

    @property
    def how(self):
        """The pause, as clocks are to be told it (clock.py)."""
        return AWAY if self._away else STEPPED if self._used else True

    def add(self, count, rate):
        """So many pictures further, or back if less than 0; `rate`: how many the video has a second, 0 if that is not known, and
        then there is no way back. Whether it will be done."""
        if not rate and count < 0:
            return False
        if not self.busy:
            film = self._player.film()
            if film != self._film:
                self._film, self._sure, self._timed, self._rest, self._tells = film, None, False, None, False
            if self._rest is None or self._player.held() is None or self._player.told() != self._rest:
                self._base, self._goal, self._here = None, 0, 0  # what was told where it began; from there, where to, where it is
            self._doing = self._from = self._landed = None  # what is waited for; before the last advance; after it was sought
            self._asked, self._until, self._last, self.busy = 0.0, None, None, True
        self._rate = exact(rate)
        self._goal += count
        self._back = self._stuck = self._righted = 0
        return True

    def cancel(self):
        """It goes elsewhere, or on: that is all."""
        if self._loose and self._player.held() is not None:
            self._calm()
        self.busy = self._away = self._loose = False
        self._rest = None

    def forget(self):
        """It is not held any more."""
        self._loose = False
        self.cancel()
        self._used = False

    def tick(self):
        if not self.busy:
            return
        try:
            self._go(self._clock())
        except RuntimeError:  # the video ended
            self.forget()

    def _go(self, now):
        player = self._player
        if player.film() != self._film:
            self.forget()
            return
        held, told = player.held(), (player.told(), player.shown())
        if told != self._last:
            self._last, self._since = told, now
        settled = now - max(self._since, self._asked) >= SETTLE
        if self._base is None:
            if held is None:
                if self._until is None:
                    self._until = now + PATIENCE
                    player.pause()
                elif now > self._until:
                    self.cancel()
                return
            if not (settled or held >= SETTLE and self._until is None):
                return
            self._base, self._mark, self._used = told, (told[0], 0), True  # the last: a time, and which picture it was told of
        elif held is None:  # by somebody else
            self.forget()
            return
        if self._doing and not self._done(told, now, settled):
            return
        self._doing = None
        here = self._here = self._where(told)
        if here < self._goal:
            self._advance(min(MOST, self._goal - here), told, now)
        elif here > self._goal:
            self._seek(now)
        elif self._away and not (settled and self._agreed(told)):
            return  # another look, or some more to go
        elif not self._away and self._amiss(told, settled):
            return
        else:
            self._finish(told)

    def _calm(self):
        self._loose = False
        if self._player.calm():
            self._calmed = self._clock()

    def _finish(self, told):
        if self._loose:
            self._calm()
        self.busy = self._away = False
        self._rest = told[0]

    # ---- where it is, in pictures from where it began
    def _where(self, told):
        if not self._rate:
            return self._here
        if self._sure == "only":
            return round((told[1] - self._base[1]) * self._rate)
        return self._mark[1] + round((told[0] - self._mark[0]) * self._rate)

    def _pictures(self, told, before):
        """How many the chip has gone since `before`, None if it cannot tell: not a whole number of them, or no chip."""
        if None in (told[1], before[1]):
            return None
        gone = (told[1] - before[1]) * self._rate
        return round(gone) if abs(gone - round(gone)) < 0.25 else None

    def _agreed(self, told):
        """After it was sought, by the chip: whether it is where it is believed to be. Once it was seen to go as Kodi's time does."""
        if self._sure is None and self._tells:
            self._sure = True
        if self._sure is None and None not in (self._landed, told[1]) and self._landed[1] is not None:
            gone = (told[0] - self._landed[0]) * self._rate
            if gone > 0.5:
                self._sure = abs((told[1] - self._landed[1]) * self._rate - gone) < 0.3
                self._tells = self._sure
        if self._sure is None and None not in (told[1], self._base[1]) and self._target > 0.0 and self._back < len(FURTHER):
            self._seek(self._clock())  # it stopped at the very one: from an earlier one on, it is seen whether they agree
            return False
        return self._sure is not True or self._right(told)

    def _right(self, told):
        real = self._pictures(told, self._base)
        if real is None or abs(real - self._here) > (SUM if self._tells else SHORT) or real == self._here:
            return True
        self._mark = told[0], real
        return False

    def _amiss(self, told, settled):
        """After it went on, by the chip: whether some more are to come, or it is too early to say. Now and then the picture there
        is lags behind Kodi's time, or is one further: then that one counts from here on."""
        if not self._rate or self._sure == "only" or None in (told[1], self._base[1]):
            return False
        if not settled:
            return True
        real = self._pictures(told, self._base)
        if real is None or real == self._here:
            self._tells = self._tells or bool(real) and abs((told[1] - self._base[1]) * self._rate - real) < 0.1
            return False
        if not self._tells or abs(real - self._here) > SHORT:
            return False
        if real < self._here:
            self._righted += 1
            if self._righted > TRIES:  # the film's end, or that chip is not to be trusted
                self._tells = False
                return False
        self._mark, self._here = (told[0], real), real
        self._goal = max(self._goal, real)
        return real < self._goal

    # ---- what is asked for
    def _advance(self, count, told, now):
        self._doing, self._from, self._want, self._asked = "on", told, self._here + count, now
        if self._calmed is None or now - self._calmed > CALM:
            self._calm()
        self._player.advance(count)
        self._loose = True

    def _seek(self, now):
        # A picture earlier than wanted: Kodi's time is a little behind the picture there is, as a rule, never by more than some.
        at = 0.0
        if self._rate and self._back < len(FURTHER):
            at = max(0.0, self._base[0] + (self._goal - 1) / self._rate - FURTHER[self._back])
        else:
            self._goal = self._here  # it does not go there
            return
        self._doing, self._asked, self._before, self._landed = "back", now, self._last, None
        self._target, self._away, self._moved = at, True, False
        self._back += 1
        self.sought += 1
        self._player.seek(at)

    def _done(self, told, now, settled):
        """Whether what was asked for has come, or is not to come any more."""
        late = now - self._asked > LATE
        if self._doing == "back":
            self._moved = self._moved or told != self._before
            # Kodi may first tell the place it was sought to, before it is at the picture it stops at. A disc tells nothing else.
            there = abs(told[0] - self._target) > 0.002 or told[1] != self._before[1] and (
                self._sure == "only" or not self._timed and now - self._since > WHOLE)
            if not (settled if self._moved and there else now - self._asked > GOING):
                return False
            self._landed, self._here = told, self._where(told)
            self._mark = told[0], self._here  # from here on, its time is as far off everywhere
            if self._sure is True:  # at once, not to go too far
                self._right(told)
            if self._target == 0.0 and self._where(told) > self._goal:
                self._goal = self._where(told)  # the film has no picture before
            return True
        if not self._rate:
            if told == self._from and not late or not settled and not late:
                return False
            if told != self._from:
                self._here, self._stuck = self._want, 0
            else:
                self._no_further()
            return True
        if self._where(told) >= self._want:
            self._stuck, self._timed = 0, self._sure != "only"
            return True
        moved = self._pictures(told, self._from)
        if settled and told[0] == self._from[0] and moved and not self._timed and self._sure in (None, "only"):
            self._sure, self._stuck = "only", 0  # a disc, whose time is where it is read: the chip alone tells
            return True
        if settled and told[0] < self._from[0]:
            return True  # it had not come to where it was sought yet
        if not late:
            return False
        if told[0] == self._from[0] and not moved:
            self._no_further()
        return True

    def _no_further(self):
        self._stuck += 1
        if self._stuck >= TRIES:  # the film's end, or a Kodi that does not do it
            self._goal = self._here = self._where(self._last)
