# -*- coding: utf-8 -*-
"""UC-T4 — Minutes at the keyboard (active time, gaps capped).

Acceptance criteria
-------------------
1. A session's active time is the sum, over its key events, of the gap since the
   previous event (as the screen measured it), each gap capped at 60 s, so an idle
   screen does not count. A batch never counts more than the time the server saw pass
   since the previous batch (or the session start): a device clock cannot inflate it.
2. A batch sent twice (same ``seq``, a retry after a network drop) counts once.
3. The day's total is the sum over the sessions the learner started that day, in his
   time zone (Québec by default), whatever their state. It is the separate typing total
   (it does not count toward the practice-time quest).
4. The learner sees only the day's total, in whole minutes, at the end of a session
   (« Aujourd'hui : N min au clavier »): at least 1 as soon as he typed something.
"""
from datetime import timedelta

from .common import TypingCase, T0, later, presses


class TestMinutes(TypingCase):

    def start(self, at=T0):
        return self.TSession._start(self.student, now=at)

    def test_gaps_capped(self):
        s = self.start()
        s._word(1, presses("f", 10, ms=1000), now=later(15))
        self.assertAlmostEqual(s.active_seconds, 10.0)
        s._word(2, presses("j", 1, ms=600000), now=later(15 + 700))
        self.assertAlmostEqual(s.active_seconds, 70.0, msg="a 10-minute gap counts 60 s")

    def test_server_bounds_the_client(self):
        s = self.start()
        s._word(1, presses("f", 10, ms=5000), now=later(20))
        self.assertAlmostEqual(s.active_seconds, 20.0, msg="50 s claimed, 20 s seen by the server")

    def test_retry_counts_once(self):
        s = self.start()
        s._word(1, presses("f", 5, ms=1000), now=later(10))
        s._word(1, presses("f", 5, ms=1000), now=later(12))
        self.assertAlmostEqual(s.active_seconds, 5.0)
        self.assertEqual(s.words, 1)
        self.assertEqual(self.profile()._stat("f").presses, 5)

    def test_day_total_in_local_time(self):
        a = self.start()
        a._word(1, presses("f", 60, ms=1000), now=later(70))
        a._finish(now=later(80))
        b = self.start(at=T0 + timedelta(hours=2))
        b._word(1, presses("j", 30, ms=2000), now=T0 + timedelta(hours=2, seconds=90))
        late = self.start(at=T0 + timedelta(hours=12))  # 22:00 UTC+? → 03:00 UTC next day = 22:00 the same day in Québec
        late._word(1, presses("f", 30, ms=1000), now=T0 + timedelta(hours=12, seconds=40))
        day = self.student._practice_local_date(T0)
        self.assertEqual(self.student._typing_seconds(day), 60 + 60 + 30)
        self.assertEqual(self.student._typing_minutes(day), 2)
        self.assertEqual(self.student._typing_seconds(day + timedelta(days=1)), 0)

    def test_display_minutes(self):
        s = self.start()
        day = self.student._practice_local_date(T0)
        self.assertEqual(self.student._typing_minutes_shown(day), 0)
        s._word(1, presses("f", 10, ms=1000), now=later(12))
        self.assertEqual(self.student._typing_minutes_shown(day), 1, "10 s: « 1 min », never « 0 min » after work")
        self.assertEqual(self.student._practice_minutes(day), 0, "not practice time")

    def test_display_under_a_second(self):
        s = self.start()
        s._word(1, presses("f", 2, ms=300), now=later(1))
        day = self.student._practice_local_date(T0)
        self.assertEqual(self.student._typing_minutes_shown(day), 1, "0.6 s typed: still « 1 min »")
