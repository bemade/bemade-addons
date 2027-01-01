# -*- coding: utf-8 -*-
"""Minimum lessons per day per deck (task 181): a parent-set floor per learner and deck.

Acceptance criteria
-------------------
1. **No minimum = as before.** A learner without any minimum row (or with a 0 minimum, or
   a minimum on a deck whose units are all locked or set aside) draws exactly the same day,
   in one-list mode and in sitting mode (the rest of the suite stays green too).
2. **Sitting mode, a daily deck:** 3 sittings × 3 quests, a times-tables minimum of 5 →
   the tables quest asks for 2, 2 then 1 rounds; every other round-carrying quest asks for
   at least 1; each sitting's ``runs`` is the sum of its quests' rounds.
3. **Sitting mode, a non-daily deck:** a minimum of 2 over 3 sittings → that deck has a
   1-round quest in sittings 1 and 2, none in sitting 3; never two quests of the same deck
   in one sitting.
4. **Locked or set-aside deck:** a minimum on a deck with no unlocked unit is ignored
   (no quest for it).
5. **One-list mode:** a tables minimum of 5 with a day range of 3 to 5 sessions → the
   tables quest asks for at least 5 sessions (the daily caps never cut it).
6. **Settings:** one row per learner and deck (unique), a negative minimum is refused; the
   list is on the learner's Practice tab. Per learner: another learner's draw is untouched.
"""
from odoo.exceptions import ValidationError
from odoo.tests import Form, tagged
from odoo.tools.misc import mute_logger

from .common import PracticeCase
from .test_uc33_sittings import NoExtra


class DeckMinimumCase(PracticeCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Minimum = cls.env["homeschool.practice.deck.minimum"]
        cls.deck.write({"subject_id": cls.math.id, "quest_daily": True})
        cls.t7.action_unlock(cls.student)
        cls.rotation = cls.Deck
        for i in range(6):
            deck = cls.Deck.create({"name": "Synthetic deck %s" % i, "subject_id": cls.fle.id, "sequence": 20 + i})
            for u in range(2):
                unit = cls.Unit.create({"deck_id": deck.id, "name": "Unit %s-%s" % (i, u), "sequence": u})
                for k in range(4):
                    cls.PItem.create({"unit_id": unit.id, "key": "syn-%s-%s-%s" % (i, u, k), "step": k,
                                      "prompt": "%s + %s" % (i, k), "answer": str(i + k), "answer_mode": "keypad"})
            deck.unit_ids.sorted("sequence")[:1].action_unlock(cls.student)
            cls.rotation |= deck
        cls.other = cls.rotation[0]

    def sitting_mode(self, student=None):
        (student or self.student).write({
            "practice_sittings_per_day": 3, "practice_sitting_minutes": 0, "practice_quests_per_sitting": 3,
            "practice_sessions_min": 3, "practice_sessions_max": 3})

    def draw(self, student=None, seed=1):
        return self.Quest._draw(student or self.student, rng=NoExtra(seed))

    def snapshot(self, quests):
        return [(q.sitting_id.sequence, q.template_id.id, q.deck_id.id, q.subject_id.id, q.sessions, q.target)
                for q in quests.sorted("sequence")]

    def undraw(self, student=None):
        student = student or self.student
        day = self.Quest._today(student)
        self.Quest.search([("student_id", "=", student.id), ("day", "=", day)]).unlink()
        self.env["homeschool.practice.sitting"].search(
            [("student_id", "=", student.id), ("day", "=", day)]).unlink()

    def set_min(self, deck, minimum, student=None):
        return self.Minimum.create({"student_id": (student or self.student).id, "deck_id": deck.id,
                                    "minimum": minimum})


@tagged("post_install", "-at_install")
class TestNoMinimumUnchanged(DeckMinimumCase):

    def _check_same(self):
        """A 0 minimum on the tables and on a rotation deck: the same day as without any row."""
        before = self.snapshot(self.draw())
        self.undraw()
        self.set_min(self.deck, 0)
        self.set_min(self.other, 0)
        self.assertEqual(self.student._practice_deck_minimums(), {})
        self.assertEqual(before, self.snapshot(self.draw()))

    def test_one_list_unchanged(self):
        self._check_same()

    def test_sittings_unchanged(self):
        self.sitting_mode()
        self._check_same()

    def test_ignored_minimum_unchanged(self):
        """A minimum on a deck with no unlocked unit: the same day as without it."""
        self.sitting_mode()
        parked = self.rotation[2]
        rows = self.env["homeschool.practice.unit.access"].search(
            [("student_id", "=", self.student.id), ("deck_id", "=", parked.id)])
        rows.write({"state": "parked"})
        before = self.snapshot(self.draw())
        self.undraw()
        self.set_min(parked, 4)
        self.assertEqual(self.student._practice_deck_minimums(), {})
        self.assertEqual(before, self.snapshot(self.draw()))


@tagged("post_install", "-at_install")
class TestSittingMinimum(DeckMinimumCase):

    def setUp(self):
        super().setUp()
        self.sitting_mode()

    def test_tables_minimum_spread(self):
        self.set_min(self.deck, 5)
        quests = self.draw()
        sittings = quests.sitting_id.sorted("sequence")
        self.assertEqual(len(sittings), 3)
        tables = []
        for sitting in sittings:
            mine = sitting.quest_ids
            self.assertEqual(len(mine), 3)
            t = mine.filtered(lambda q: q.deck_id == self.deck)
            self.assertEqual(len(t), 1)
            tables.append(t.sessions)
            others = mine - t
            for q in others.filtered(lambda q: q.kind not in ("perfect", "no_hint")):
                self.assertGreaterEqual(q.sessions, 1)
            self.assertEqual(sitting.runs, sum(mine.mapped("sessions")))
        self.assertEqual(tables, [2, 2, 1])

    def test_minimum_back_to_zero(self):
        row = self.set_min(self.deck, 5)
        row.minimum = 0
        quests = self.draw()
        for sitting in quests.sitting_id:
            self.assertEqual(sitting.quest_ids.filtered(lambda q: q.deck_id == self.deck).sessions, 1)

    def test_non_daily_minimum(self):
        self.set_min(self.other, 2)
        quests = self.draw()
        by_sitting = []
        for sitting in quests.sitting_id.sorted("sequence"):
            mine = sitting.quest_ids.filtered(lambda q: q.deck_id)
            self.assertEqual(len(mine.deck_id), len(mine), "never two quests of one deck in a sitting")
            by_sitting.append(mine.filtered(lambda q: q.deck_id == self.other).mapped("sessions"))
        self.assertEqual(by_sitting, [[1], [1], []])

    def test_locked_deck_minimum_ignored(self):
        locked = self.rotation[3]
        self.env["homeschool.practice.unit.access"].search(
            [("student_id", "=", self.student.id), ("deck_id", "=", locked.id)]).write({"state": "locked"})
        self.set_min(locked, 5)
        quests = self.draw()
        self.assertNotIn(locked, quests.deck_id)

    def test_other_learner_untouched(self):
        self.set_min(self.deck, 5)
        other = self.Student.create({"partner_id": self.env["res.partner"].create({"name": "Learner B"}).id,
                                     "practice_weekdays": "1234567"})
        self.t7.action_unlock(other)
        self.sitting_mode(other)
        quests = self.draw(other)
        for sitting in quests.sitting_id:
            tables = sitting.quest_ids.filtered(lambda q: q.deck_id == self.deck and q.kind == "deck_session")
            self.assertEqual(tables.sessions, 1)


@tagged("post_install", "-at_install")
class TestOneListMinimum(DeckMinimumCase):

    def test_tables_minimum_in_one_list(self):
        self.student.write({"practice_sessions_min": 3, "practice_sessions_max": 5})
        self.set_min(self.deck, 5)
        for seed in range(5):
            self.undraw()
            quests = self.draw(seed=seed)
            tables = quests.filtered(lambda q: q.deck_id == self.deck and q.kind == "deck_session")
            self.assertEqual(len(tables), 1)
            self.assertGreaterEqual(tables.sessions, 5)
            self.assertGreaterEqual(tables.target, 5)

    def test_non_daily_minimum_forced_in(self):
        last = self.rotation[-1]
        self.set_min(last, 3)
        quests = self.draw()
        mine = quests.filtered(lambda q: q.deck_id == last)
        self.assertEqual(len(mine), 1)
        self.assertGreaterEqual(mine.sessions, 3)


@tagged("post_install", "-at_install")
class TestMinimumSettings(DeckMinimumCase):

    def test_unique_per_learner_and_deck(self):
        self.set_min(self.deck, 2)
        with self.assertRaises(Exception), mute_logger("odoo.sql_db"):
            with self.env.cr.savepoint():
                self.set_min(self.deck, 3)

    def test_negative_refused(self):
        with self.assertRaises(ValidationError):
            self.set_min(self.deck, -1)

    def test_company_follows_the_learner(self):
        self.assertEqual(self.set_min(self.deck, 1).company_id, self.student.company_id)

    def test_on_the_student_form(self):
        with Form(self.student) as f:
            with f.practice_deck_minimum_ids.new() as line:
                line.deck_id = self.deck
                line.minimum = 5
        self.assertEqual(self.student._practice_deck_minimums(), {self.deck: 5})
