# -*- coding: utf-8 -*-
"""Task 141 — The next sitting opens by itself on the screen once its gap has passed.

The server already computes a sitting's state on every read; the learner's screen fetched
``/home`` once and kept showing « Plus tard ». ``/home`` now tells the screen how many
seconds until the earliest of today's locked sittings opens, so it can fetch again then
(plus a slow fallback poll, and a fetch when the app comes back to the foreground).

Acceptance criteria
-------------------
1. **The helper:** ``sitting._seconds_until_open()`` is the seconds until a sitting that
   waits only on its gap opens (``available_from`` − now, floored at 0); ``None`` when it
   is done, the first one, its previous one is not done, it has no ``available_from`` or
   it is not today's.
   - sitting 1 done, sitting 2 opens in 5 min → ~300;
   - its time already passed → 0, and its state is open;
   - sitting 1 not done → ``None``;
   - a sitting of another day → ``None``.
2. ``sittings._next_open_in()`` is the smallest of those over the **locked** sittings of
   the set (an open one never counts, so the screen never loops), ``None`` when none waits
   on a time. Per learner: another learner's sittings never change it.
3. ``/home`` carries ``next_open_in`` (int seconds or ``null``): ``null`` at the start of
   the day (sitting 2 waits on sitting 1, not on a time), ~gap × 60 once sitting 1 is done,
   ``null`` with one sitting a day. The payload stays clean (no forbidden key, no
   ``available_from``).
4. **The screen script** fetches again on its own: it reads ``next_open_in`` only to
   schedule a fetch (never draws it), reloads on ``visibilitychange`` and ``pageshow``,
   never during a round, and still has no clock (``setInterval``) nor countdown.
"""
from datetime import timedelta

from odoo import fields
from odoo.tests import tagged

from .common import PracticeCase, PracticeHttpCase


@tagged("post_install", "-at_install")
class TestSecondsUntilOpen(PracticeCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Sitting = cls.env["homeschool.practice.sitting"]
        cls.student.write({"practice_weekdays": "1234567", "practice_sittings_per_day": 3,
                           "practice_sitting_gap_minutes": 60})

    def make_day(self, student=None, day=None):
        student = student or self.student
        day = day or student._practice_today()
        return self.Sitting.create([{"student_id": student.id, "company_id": student.company_id.id,
                                     "day": day, "sequence": n} for n in (1, 2, 3)])

    def finish_first(self, sittings, opens_in):
        now = fields.Datetime.now()
        sittings[0].done_at = now
        sittings[1].available_from = now + opens_in
        sittings.invalidate_recordset(["state"])

    def test_waiting_on_its_gap(self):
        s = self.make_day()
        self.finish_first(s, timedelta(minutes=5))
        self.assertEqual(s[1].state, "locked")
        self.assertAlmostEqual(s[1]._seconds_until_open(), 300, delta=5)
        self.assertAlmostEqual(s._next_open_in(), 300, delta=5)
        self.assertIsInstance(s._next_open_in(), int)

    def test_gap_already_passed(self):
        s = self.make_day()
        self.finish_first(s, -timedelta(seconds=1))
        self.assertEqual(s[1].state, "open")
        self.assertEqual(s[1]._seconds_until_open(), 0)
        # sitting 3 waits on sitting 2 (not on a time) and an open sitting never counts
        self.assertIsNone(s._next_open_in())

    def test_previous_not_done(self):
        s = self.make_day()
        self.assertEqual(s.mapped("state"), ["open", "locked", "locked"])
        for sitting in s:
            self.assertIsNone(sitting._seconds_until_open())
        self.assertIsNone(s._next_open_in())

    def test_other_day(self):
        yesterday = self.student._practice_today() - timedelta(days=1)
        s = self.make_day(day=yesterday)
        self.finish_first(s, timedelta(minutes=5))
        self.assertIsNone(s[1]._seconds_until_open())
        self.assertIsNone(s._next_open_in())

    def test_done_sitting(self):
        s = self.make_day()
        self.finish_first(s, timedelta(minutes=5))
        self.assertIsNone(s[0]._seconds_until_open())

    def test_per_learner(self):
        other = self.Student.create({"partner_id": self.env["res.partner"].create({"name": "Second Learner"}).id,
                                     "practice_weekdays": "1234567", "practice_sittings_per_day": 3})
        mine = self.make_day()
        theirs = self.make_day(student=other)
        self.finish_first(theirs, timedelta(minutes=2))
        self.assertIsNone(mine._next_open_in())
        self.finish_first(mine, timedelta(minutes=10))
        self.assertAlmostEqual(mine._next_open_in(), 600, delta=5)
        self.assertAlmostEqual(theirs._next_open_in(), 120, delta=5)


@tagged("post_install", "-at_install")
class TestHomeNextOpenIn(PracticeHttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.student.write({"practice_sittings_per_day": 3, "practice_quests_per_sitting": 3,
                           "practice_sitting_minutes": 4, "practice_sitting_gap_minutes": 60})
        cls.deck.quest_daily = True

    def clean(self, payload, path="$"):
        from odoo.addons.homeschool_practice.controllers.api import FORBIDDEN_KEYS
        if isinstance(payload, dict):
            for k, v in payload.items():
                self.assertNotIn(k, FORBIDDEN_KEYS | {"available_from", "done_at"}, "%s.%s leaks" % (path, k))
                self.clean(v, "%s.%s" % (path, k))
        elif isinstance(payload, list):
            for i, v in enumerate(payload):
                self.clean(v, "%s[%d]" % (path, i))

    def test_home_next_open_in(self):
        self.authenticate("hs_learner", "hs_learner")
        home = self.call("/home")
        self.clean(home)
        self.assertIn("next_open_in", home)
        self.assertIsNone(home["next_open_in"], "sitting 2 waits on sitting 1, not on a time")
        sittings = self.env["homeschool.practice.sitting"].search(
            [("student_id", "=", self.student.id)], order="sequence")
        now = fields.Datetime.now()
        sittings[0].done_at = now
        sittings[1].available_from = now + timedelta(minutes=60)
        home = self.call("/home")
        self.clean(home)
        self.assertEqual([s["status"] for s in home["sittings"]], ["done", "locked", "locked"])
        self.assertAlmostEqual(home["next_open_in"], 3600, delta=10)
        sittings[1].available_from = now - timedelta(seconds=1)
        home = self.call("/home")
        self.assertEqual(home["sittings"][1]["status"], "open")
        self.assertIsNone(home["next_open_in"])

    def test_one_sitting_a_day(self):
        self.student.practice_sittings_per_day = 1
        self.authenticate("hs_learner", "hs_learner")
        self.assertIsNone(self.call("/home")["next_open_in"])

    def test_script_reloads_without_a_clock(self):
        js = self.url_open("/homeschool_practice/static/src/js/practice.js").text
        self.assertIn("next_open_in", js)
        self.assertIn('"visibilitychange"', js)
        self.assertIn('"pageshow"', js)
        self.assertNotIn("setInterval", js)
        drawn = js[js.index("function sittingCards("):js.index("function picker(")]
        self.assertNotIn("next_open_in", drawn, "the wait is never drawn")
        refresh = js[js.index("function scheduleRefresh("):js.index("function sittingCards(")]
        self.assertIn("state.session", refresh)
        self.assertIn("state.busy", refresh)
