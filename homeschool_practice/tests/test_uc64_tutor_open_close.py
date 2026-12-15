# -*- coding: utf-8 -*-
"""UC-64 — A managing tutor opens and closes units from the portal (task 147).

Acceptance criteria
-------------------
1. « Ouvrir » (POST ``/my/homeschool/<learner>/practice/unit/<unit>/open``) unlocks a unit
   for the learner: the tutor is recorded as « unlocked by », the first cards are
   introduced, and the tutor lands back on the progress page at the deck.
2. « Fermer » (``…/close``) locks it: it leaves the practice, the progress made (mastery
   rows, their boxes) is kept.
3. Reopening resumes: the same mastery rows, boxes unchanged, and the first unlock date
   (and « unlocked by ») kept.
4. Closing a unit while the learner is in the middle of a round on it: the next answers
   are taken without an error and the round ends normally.
5. A unit set aside « to go over together » is left alone (it has its own button).
"""
from datetime import timedelta

from odoo import fields
from odoo.tests import tagged

from .common import TutorManageHttpCase


@tagged("post_install", "-at_install")
class TestTutorOpenClose(TutorManageHttpCase):

    def masteries(self, unit):
        return self.env["homeschool.practice.mastery"].search(
            [("student_id", "=", self.student.id), ("unit_id", "=", unit.id)])

    def test_open(self):
        self.authenticate("hs_teacher", "hs_teacher")
        res = self.post(self.unit_url(self.huge, "open"), allow_redirects=False)
        self.assertIn(res.status_code, (302, 303))
        self.assertTrue(res.headers["Location"].endswith(
            "/my/homeschool/%d/practice/progress#hs-deck-%d" % (self.student.id, self.sums.id)))
        access = self.access(self.huge)
        self.assertEqual(access.state, "unlocked")
        self.assertEqual(access.unlocked_by, self.teacher)
        self.assertEqual(access.unlocked_on, self.student._practice_today())
        self.assertEqual(len(self.masteries(self.huge)), self.sums.intro_size)

    def test_close_keeps_progress_and_reopen_resumes(self):
        self.authenticate("hs_teacher", "hs_teacher")
        self.post(self.unit_url(self.huge, "open"), allow_redirects=False)
        access = self.access(self.huge)
        first_day = access.unlocked_on - timedelta(days=5)
        access.unlocked_on = first_day
        rows = self.masteries(self.huge)
        rows[:3].write({"box": 3})
        boxes = {r.id: r.box for r in rows}
        res = self.post(self.unit_url(self.huge, "close"), allow_redirects=False)
        self.assertIn(res.status_code, (302, 303))
        access.invalidate_recordset()
        self.assertEqual(access.state, "locked")
        self.assertNotIn(self.huge, self.huge._unlocked_for(self.student))
        self.assertEqual({r.id: r.box for r in self.masteries(self.huge)}, boxes, "progress kept while closed")
        self.post(self.unit_url(self.huge, "open"), allow_redirects=False)
        access.invalidate_recordset()
        self.assertEqual(access.state, "unlocked")
        self.assertEqual(access.unlocked_on, first_day, "first unlock date kept")
        self.assertEqual(access.unlocked_by, self.teacher)
        after = self.masteries(self.huge)
        self.assertLessEqual(rows, after, "the same mastery rows")
        for row in rows:
            self.assertEqual(row.box, boxes[row.id], "boxes unchanged")

    def test_close_mid_round(self):
        self.authenticate("hs_learner", "hs_learner")
        start = self.call("/session/start", deck_id=self.sums.id, unit_ids=[self.small.id])
        item = start["item"]
        self.authenticate("hs_teacher", "hs_teacher")
        self.post(self.unit_url(self.small, "close"), allow_redirects=False)
        self.assertEqual(self.access(self.small).state, "locked")
        self.authenticate("hs_learner", "hs_learner")
        n, out = 0, {}
        while item and n < 30:
            answer = self.env["homeschool.practice.item"].browse(item["item_id"]).answer
            out = self.call("/session/answer", session_id=start["session_id"], item_id=item["item_id"], given=answer,
                            first_touch_ms=900, submit_ms=1300, client_uuid="c%s" % n)
            item = out.get("next")
            n += 1
        self.assertTrue(out.get("done"))
        session = self.env["homeschool.practice.session"].browse(start["session_id"])
        self.assertEqual(session.state, "done")
        self.assertEqual(self.access(self.small).state, "locked", "the round does not reopen it")

    def test_parked_left_alone(self):
        access = self.access(self.small)
        access.write({"state": "parked", "parked_on": fields.Datetime.now(), "parked_how": "button"})
        self.authenticate("hs_teacher", "hs_teacher")
        for action in ("open", "close"):
            res = self.post(self.unit_url(self.small, action), allow_redirects=False)
            self.assertIn(res.status_code, (302, 303))
            access.invalidate_recordset()
            self.assertEqual((access.state, access.parked_how), ("parked", "button"), action)
