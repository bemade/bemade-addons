# -*- coding: utf-8 -*-
"""UC-41 — « Revoir ensemble »: the learner sets a unit aside to go over it with an adult (task 144).

Acceptance criteria
-------------------
1. **Oui** (the header button, then « Oui, on le revoit ensemble »): the round ends as
   FINISHED (``done``, not ``abandoned``): the deck / subject quests move as for any finished
   round, the XP earned in the round is kept (no penalty) and the session XP is paid. The
   learner's access row of the unit becomes ``parked`` with ``parked_how = button``, the
   moment (``parked_on``) and the session. The WHOLE unit is parked, never a single card.
2. A parked unit leaves the learner's rotation: not in ``_unlocked_for``, not in
   ``_practice_needs``, no card of it in a new unit or review session.
3. A round with no answer yet parks and ends cleanly; no quest moves.
4. **Non** (« Non, je continue ») sends nothing: the round goes on, the unit stays unlocked.
5. Per learner: parking a unit for one learner leaves another learner's access untouched.
"""
from odoo.tests import tagged

from .common import ParkCase


@tagged("post_install", "-at_install")
class TestParkButton(ParkCase):

    def test_yes_parks_the_unit_and_finishes_the_round(self):
        session = self.start_sums()
        self.play(session, stop=2)
        xp_before = self.student.practice_xp
        session._park(self.small, "button")
        self.assertEqual(session.state, "done")
        self.assertTrue(session.ended_at)
        self.assertEqual(self.deck_quest.progress, 1, "a finished round moves the deck quest")
        reasons = self.Xp.search([("student_id", "=", self.student.id)]).mapped("reason")
        self.assertEqual(reasons.count("answer"), 2)
        self.assertIn("session_done", reasons)
        self.assertGreaterEqual(self.student.practice_xp, xp_before, "no penalty")
        access = self.access(self.small)
        self.assertEqual(access.state, "parked")
        self.assertEqual(access.parked_how, "button")
        self.assertEqual(access.parked_session_id, session)
        self.assertTrue(access.parked_on)
        self.assertTrue(access.unlocked_on, "the first unlock date is kept")

    def test_parked_unit_leaves_the_rotation(self):
        self.big.action_unlock(self.student)
        session = self.start_sums()
        self.play(session, stop=1)
        session._park(self.small, "button")
        self.assertFalse(self.small._unlocked_for(self.student))
        self.assertEqual(self.sums.unit_ids._unlocked_for(self.student), self.big)
        self.assertNotIn(self.small, [n[0] for n in self.student._practice_needs(self.Quest._today(self.student))])
        unit_round = self.start_sums(unit=self.small)
        self.assertFalse(unit_round._queue(), "no unit round on a parked unit")
        self.shift_due()
        review = self.Session._start(self.student, self.sums, kind="review")
        items = self.PItem.browse(review._queue())
        self.assertFalse(items.filtered(lambda i: i.unit_id == self.small))

    def test_no_answer_yet(self):
        session = self.start_sums()
        session._park(self.small, "button")
        self.assertEqual(session.state, "done")
        self.assertEqual(session.item_count, 0)
        self.assertFalse(session.perfect)
        self.assertEqual(self.deck_quest.progress, 0)
        self.assertEqual(self.access(self.small).state, "parked")

    def test_no_changes_nothing(self):
        session = self.start_sums()
        self.play(session, stop=3)
        # « Non, je continue »: the screen sends nothing; the round goes on to its end
        self.assertEqual(session.state, "open")
        self.play(session)
        session._finish()
        self.assertEqual(session.state, "done")
        self.assertEqual(self.access(self.small).state, "unlocked")

    def test_per_learner(self):
        sibling = self.env["homeschool.student"].create(
            {"partner_id": self.env["res.partner"].create({"name": "Sibling Learner"}).id})
        self.small.action_unlock(sibling)
        session = self.start_sums()
        session._park(self.small, "button")
        self.assertEqual(self.access(self.small).state, "parked")
        self.assertEqual(self.access(self.small, sibling).state, "unlocked")
