# -*- coding: utf-8 -*-
"""UC-34 — Long-term goals pay into the weekend bank.

Acceptance criteria
-------------------
1. ``homeschool.practice.long.goal`` per learner: ``kind`` (``perfect_week``,
   ``strong_week``, ``month_sittings``, ``mastery``), ``threshold``, ``amount`` (> 0),
   ``reward_type_id`` (empty → the family's weekend bank), ``date_from``, ``active``.
   No goal: nothing is ever paid (every learner's default).
2. **Weekend bank:** a reward type of its own, « Temps de jeu — fin de semaine » (English
   « Gaming time — weekend », unit min), created once per family on demand; its balance is
   its own line, apart from « Temps de jeu ».
3. **Perfect week +15:** every sitting of every practice day (``practice_weekdays``) of the
   ISO week done → once for the week. One sitting short → nothing (and nothing is said).
4. **Strong week +10:** at least ``threshold`` (default 12) sittings done in the ISO week →
   once for the week.
5. **Month milestone +30:** at least ``threshold`` (default 40) sittings done in the calendar
   month → once for the month; the threshold is the learner's setting.
6. **Mastery bonus +5:** a unit newly mastered (every item automatic for the learner,
   ``unit._mastered_by``) → once per unit, never twice for the same unit.
7. Checked when a sitting is completed (week / month) and after an answer makes an item
   automatic (mastery); idempotent; the rewards come back in the events (the learner's
   celebration), the achievement kinds too.
8. Per learner: another learner's sittings and goals never count.
"""
from datetime import date, timedelta

from odoo import fields
from odoo.tests import tagged

from .common import PracticeCase

MONDAY = date(2026, 11, 2)  # an ISO week inside one month (2–8 November)


@tagged("post_install", "-at_install")
class TestLongGoals(PracticeCase):

    def setUp(self):
        super().setUp()
        self.Sitting = self.env["homeschool.practice.sitting"]
        self.Goal = self.env["homeschool.practice.long.goal"]
        self.Ach = self.env["homeschool.practice.long.goal.achievement"]
        self.student.write({"practice_weekdays": "12345", "practice_sittings_per_day": 3})
        for kind, (threshold, amount) in (("perfect_week", (0, 15)), ("strong_week", (12, 10)),
                                          ("month_sittings", (40, 30)), ("mastery", (0, 5))):
            self.Goal.create({"student_id": self.student.id, "kind": kind, "threshold": threshold, "amount": amount})
        self.weekend = self.env["homeschool.reward.type"]._weekend_type(self.student.company_id)

    def done(self, day, count=3, student=None):
        student = student or self.student
        existing = self.Sitting.search_count([("student_id", "=", student.id), ("day", "=", day)])
        return self.Sitting.create([{"student_id": student.id, "day": day, "sequence": existing + i + 1,
                                     "done_at": fields.Datetime.now()} for i in range(count)])

    def kinds(self):
        return sorted(self.Ach.search([("student_id", "=", self.student.id)]).mapped("kind"))

    def weekend_balance(self):
        return self.student._reward_balance(self.weekend)

    def test_weekend_bank_created_once(self):
        self.assertEqual(self.weekend.with_context(lang="en_US").name, "Gaming time — weekend")
        self.assertEqual(self.weekend.unit, "min")
        self.assertTrue(self.weekend.weekend_bank)
        self.assertEqual(self.env["homeschool.reward.type"]._weekend_type(self.student.company_id), self.weekend)
        self.assertEqual(self.Goal.search([("student_id", "=", self.student.id)]).reward_type_id, self.weekend)

    def test_no_goal_pays_nothing(self):
        self.Goal.search([]).unlink()
        for d in range(5):
            self.done(MONDAY + timedelta(days=d))
        self.assertFalse(self.student._practice_check_long_goals(MONDAY + timedelta(days=4)))
        self.assertEqual(self.weekend_balance(), 0)

    def test_perfect_week(self):
        for d in range(4):
            self.done(MONDAY + timedelta(days=d))
        self.done(MONDAY + timedelta(days=4), count=2)
        friday = MONDAY + timedelta(days=4)
        self.student._practice_check_long_goals(friday)
        self.assertNotIn("perfect_week", self.kinds(), "one sitting short: nothing")
        self.done(friday, count=1)
        events = {}
        self.student._practice_check_long_goals(friday, events)
        self.assertIn("perfect_week", self.kinds())
        self.assertIn("perfect_week", events["long_goals"])
        self.assertIn(15.0, [r["amount"] for r in events["rewards"]])
        # 15 sittings also make a strong week (12): +10
        self.assertEqual(self.weekend_balance(), 25)
        self.student._practice_check_long_goals(friday)
        self.assertEqual(self.weekend_balance(), 25, "once a week")

    def test_strong_week_at_threshold(self):
        for d in range(3):
            self.done(MONDAY + timedelta(days=d))
        self.done(MONDAY + timedelta(days=3), count=2)  # 11
        self.student._practice_check_long_goals(MONDAY + timedelta(days=3))
        self.assertEqual(self.kinds(), [])
        self.done(MONDAY + timedelta(days=3), count=1)  # 12
        self.student._practice_check_long_goals(MONDAY + timedelta(days=3))
        self.assertEqual(self.kinds(), ["strong_week"])
        self.assertEqual(self.weekend_balance(), 10)
        self.done(MONDAY + timedelta(days=4))
        self.student._practice_check_long_goals(MONDAY + timedelta(days=4))
        self.assertEqual(self.kinds(), ["perfect_week", "strong_week"])
        self.assertEqual(self.weekend_balance(), 25)

    def test_month_milestone_threshold_is_the_setting(self):
        self.Goal.search([("kind", "=", "month_sittings")]).threshold = 20
        first = date(2026, 11, 2)
        days = [first + timedelta(days=d) for d in range(0, 21) if (first + timedelta(days=d)).isoweekday() <= 5]
        total = 0
        for day in days:
            self.done(day, count=1)
            total += 1
            self.student._practice_check_long_goals(day)
            if total < 20:
                self.assertNotIn("month_sittings", self.kinds())
        self.assertGreaterEqual(total, 15)
        for day in days[:5]:
            self.done(day, count=1)
        self.student._practice_check_long_goals(days[-1])
        self.assertEqual(self.kinds().count("month_sittings"), 1)
        ledger = self.env["homeschool.reward.ledger"].search([
            ("student_id", "=", self.student.id), ("reward_type_id", "=", self.weekend.id), ("amount", "=", 30)])
        self.assertEqual(len(ledger), 1)

    def test_mastery_bonus_once_per_unit(self):
        self.t7.action_unlock(self.student)
        self.t7._introduce(self.student, 99)
        rows = self.Mastery.search([("student_id", "=", self.student.id), ("unit_id", "=", self.t7.id)])
        rows[1:].write({"state": "automatic"})
        self.assertFalse(self.t7._mastered_by(self.student))
        self.assertFalse(self.student._practice_check_mastery_bonus(self.t7))
        rows[:1].write({"state": "automatic"})
        self.assertTrue(self.t7._mastered_by(self.student))
        events = {}
        self.student._practice_check_mastery_bonus(self.t7, events)
        self.assertEqual(events["long_goals"], ["mastery"])
        self.assertEqual(self.weekend_balance(), 5)
        self.student._practice_check_mastery_bonus(self.t7)
        self.assertEqual(self.weekend_balance(), 5, "once per unit")
        # another unit: its own bonus
        self.t3.action_unlock(self.student)
        self.t3._introduce(self.student, 99)
        self.Mastery.search([("student_id", "=", self.student.id), ("unit_id", "=", self.t3.id)]).write(
            {"state": "automatic"})
        self.student._practice_check_mastery_bonus(self.t3)
        self.assertEqual(self.weekend_balance(), 10)

    def test_mastery_bonus_from_an_answer(self):
        """The answer that makes the last item automatic pays the bonus (the hook)."""
        self.t7.action_unlock(self.student)
        self.t7._introduce(self.student, 99)
        session = self.Session._start(self.student, self.deck, kind="unit", unit=self.t7)
        item = session._current_item()
        rows = self.Mastery.search([("student_id", "=", self.student.id), ("unit_id", "=", self.t7.id)])
        (rows - self.mastery(item)).write({"state": "automatic"})
        events = {"became_automatic": True}
        attempt = self.Attempt.create({"session_id": session.id, "item_id": item.id, "given": item.answer})
        self.mastery(item).write({"state": "automatic"})
        session._after_answer(attempt, events)
        self.assertIn("mastery", events.get("long_goals", []))
        self.assertEqual(self.weekend_balance(), 5)

    def test_completing_a_sitting_checks_the_week(self):
        """Through ``sitting._complete``: the 15th sitting of the week pays the week goals."""
        for d in range(4):
            self.done(MONDAY + timedelta(days=d))
        friday = MONDAY + timedelta(days=4)
        self.done(friday, count=2)
        template = self.env["homeschool.practice.quest.template"].search([("kind", "=", "deck_session")], limit=1)
        last = self.Sitting.create({"student_id": self.student.id, "day": friday, "sequence": 3})
        self.Quest.create({"student_id": self.student.id, "template_id": template.id, "day": friday, "target": 1,
                           "progress": 1, "done": True, "deck_id": self.deck.id, "sitting_id": last.id})
        events = {}
        self.assertTrue(last._complete(events))
        self.assertEqual(sorted(events["long_goals"]), ["perfect_week", "strong_week"])
        self.assertEqual(self.weekend_balance(), 25)

    def test_other_learner_never_counts(self):
        other = self.env["homeschool.student"].create({
            "partner_id": self.env["res.partner"].create({"name": "Second Learner"}).id,
            "practice_weekdays": "12345", "practice_sittings_per_day": 3})
        for d in range(5):
            self.done(MONDAY + timedelta(days=d), student=other)
        self.student._practice_check_long_goals(MONDAY + timedelta(days=4))
        self.assertEqual(self.kinds(), [])
        self.assertFalse(other._practice_check_long_goals(MONDAY + timedelta(days=4)), "no goal of his own")

    def test_progress_counts_for_the_strip(self):
        for d in range(2):
            self.done(MONDAY + timedelta(days=d))
        progress = self.student._practice_long_goal_progress(MONDAY + timedelta(days=1))
        self.assertEqual(progress, {"week": 6, "week_total": 15, "week_goal": 12, "month": 6, "month_goal": 40})
