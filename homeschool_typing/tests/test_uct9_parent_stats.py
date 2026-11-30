# -*- coding: utf-8 -*-
"""UC-T9 — What the parent sees.

Acceptance criteria
-------------------
1. Per key: presses, right, accuracy over the last 25 presses and overall (%), median
   latency (ms, over the last 40 right presses, pauses over 10 s left out), whether it
   is sure and whether its label has faded (95 % over 40 presses), what was typed
   instead on a miss.
2. Words per minute by ISO week, over the sessions started that week: (right
   characters / 5) ÷ active minutes. A week with no active time has no figure.
3. Minutes per day (the day's active time) for the last days, and the session list
   with the same figures, on a « Typing » tab of the student form with the layout, the
   keys unlocked, the milestone date and the builds; with « Redo the keyboard check ».
4. All of it is backend only (UC-T8 §5): none of these numbers reach the child.
"""
from datetime import timedelta

from odoo.tests import Form

from .common import TypingCase, T0, presses


class TestParentStats(TypingCase):

    def test_key_figures(self):
        prof = self.profile()
        events = presses("f", 30, ms=200) + presses("f", 10, ms=800, right=False) + presses("f", 1, ms=30000)
        prof._record(events)
        f = prof._stat("f")
        self.assertEqual((f.presses, f.correct), (41, 31))
        self.assertAlmostEqual(f.accuracy, 75.6, places=1)
        self.assertEqual(f.accuracy_recent, 60.0, "last 25: 14 right, 10 misses, 1 right")
        self.assertEqual(f.median_latency_ms, 200, "the 30 s pause is not in the median")
        self.assertFalse(f.sure)
        self.assertFalse(f.faded)
        self.assertEqual(f._confusions(), {"x": 10})
        prof._record(presses("f", 40, ms=300))
        f.invalidate_recordset()
        self.assertTrue(f.sure)
        self.assertTrue(f.faded)
        self.assertIn("f", prof._faded_keys())
        self.assertEqual(f.median_latency_ms, 300)

    def test_weekly_wpm(self):
        s1 = self.TSession._start(self.student, now=T0)
        # 50 right characters in 60 s → 10 characters / 5 = 10 words a minute
        s1._word(1, presses("f", 50, ms=1200), now=T0 + timedelta(seconds=65))
        s2 = self.TSession._start(self.student, now=T0 + timedelta(days=1))
        s2._word(1, presses("j", 25, ms=2400) + presses("j", 5, ms=0, right=False),
                 now=T0 + timedelta(days=1, seconds=65))
        s3 = self.TSession._start(self.student, now=T0 + timedelta(days=7))
        s3._word(1, presses("f", 100, ms=600), now=T0 + timedelta(days=7, seconds=65))
        weeks = self.student._typing_weekly_wpm(today=T0.date() + timedelta(days=8), weeks=4)
        by_week = {w["week"]: w["wpm"] for w in weeks}
        self.assertEqual(by_week["2026-W10"], 7.5, "(50 + 25) / 5 = 15 words in 2 minutes")
        self.assertEqual(by_week["2026-W11"], 20.0)
        self.assertIsNone(by_week["2026-W09"])
        self.assertEqual(s1.wpm, 10.0)

    def test_minutes_per_day(self):
        s = self.TSession._start(self.student, now=T0)
        s._word(1, presses("f", 120, ms=1000), now=T0 + timedelta(seconds=130))
        days = self.student._typing_daily_minutes(today=T0.date() + timedelta(days=2), days=5)
        self.assertEqual(len(days), 5)
        self.assertEqual({d["day"]: d["minutes"] for d in days}[T0.date()], 2.0)

    def test_student_tab(self):
        prof = self.profile()
        prof._record(presses("f", 30) + presses("j", 30) + presses(" ", 30))
        mgr = self.manager_user()
        form = Form(self.student.with_user(mgr), view="homeschool.view_student_form")
        self.assertEqual(form.typing_unlocked_display, "f j ␣ d k")
        self.assertEqual(form.typing_layout, "unknown")
        html = self.student.with_user(mgr).typing_report_html
        self.assertIn("2026-W", html)
        self.assertIn("min", html)
