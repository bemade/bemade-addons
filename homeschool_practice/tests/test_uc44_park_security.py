# -*- coding: utf-8 -*-
"""UC-44 — Who may set a unit aside, and who may put it back (task 144).

Acceptance criteria
-------------------
1. ``/session/park`` (the learner): only on HIS session, and only a unit of a card of that
   round. Another learner's session, or a unit outside the round (even one he has
   unlocked), is refused and nothing changes. Idempotent: the same call twice is fine.
2. After parking, the home payload no longer offers the unit in free practice.
3. The tutor's progress page lists the learner's parked units in « À revoir ensemble »,
   each with « Remettre dans la pratique »; parked units are not in the unlocked table.
4. That button (a POST) is for the learner's tutors (resource users) only: the unit
   is unlocked again. A tutor of another learner is refused (the learner is not his: 404,
   as on the page; an access row of another learner: 403); the learner himself gets 403.
   Nothing changes on a refusal.
5. Payloads stay clean (UC-11): no forbidden key.
"""
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from odoo.addons.homeschool_practice.controllers.api import FORBIDDEN_KEYS

from .common import ParkHttpCase


def keys(value):
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from keys(v)
    elif isinstance(value, list):
        for v in value:
            yield from keys(v)


@tagged("post_install", "-at_install")
class TestParkSecurity(ParkHttpCase):

    def reactivate_url(self, student=None):
        return "/my/homeschool/%d/practice/reactivate" % (student or self.student).id

    def park_small(self):
        self.authenticate("hs_learner", "hs_learner")
        start = self.call("/session/start", deck_id=self.sums.id, unit_ids=[self.small.id])
        res = self.call("/session/park", session_id=start["session_id"], unit_id=self.small.id, how="button")
        return start, res

    def test_learner_parks_his_round(self):
        start, res = self.park_small()
        self.assertTrue(res["parked"])
        self.assertFalse(set(keys(res)) & FORBIDDEN_KEYS)
        self.assertFalse(set(keys(start)) & FORBIDDEN_KEYS)
        access = self.access(self.small)
        self.assertEqual((access.state, access.parked_how), ("parked", "button"))
        session = self.env["homeschool.practice.session"].browse(start["session_id"])
        self.assertEqual(session.state, "done")
        # idempotent
        again = self.call("/session/park", session_id=start["session_id"], unit_id=self.small.id, how="button")
        self.assertTrue(again["parked"])
        units = {u["id"] for d in self.call("/home")["decks"] for u in d["units"]}
        self.assertNotIn(self.small.id, units)
        self.assertIn(self.big.id, units)

    @mute_logger("odoo.http")
    def test_not_another_learners_round(self):
        self.authenticate("hs_other", "hs_other")
        other = self.call("/session/start", deck_id=self.sums.id)
        self.authenticate("hs_learner", "hs_learner")
        body = self.raw("/session/park", session_id=other["session_id"], unit_id=self.small.id)
        self.assertIn("error", body)
        self.assertEqual(self.access(self.small, self.other_student).state, "unlocked")
        self.assertEqual(self.access(self.small).state, "unlocked")

    @mute_logger("odoo.http")
    def test_not_a_unit_outside_the_round(self):
        self.authenticate("hs_learner", "hs_learner")
        start = self.call("/session/start", deck_id=self.sums.id, unit_ids=[self.small.id])
        body = self.raw("/session/park", session_id=start["session_id"], unit_id=self.big.id)
        self.assertIn("error", body)
        self.assertEqual(self.access(self.big).state, "unlocked")
        session = self.env["homeschool.practice.session"].browse(start["session_id"])
        self.assertEqual(session.state, "open")

    def test_tutor_sees_and_reactivates(self):
        self.park_small()
        access = self.access(self.small)
        self.authenticate("hs_teacher", "hs_teacher")
        body = self.url_open("/my/homeschool/%d/practice/progress" % self.student.id).text
        self.assertIn('data-hs-parked="%d"' % access.id, body)
        self.assertNotIn('data-hs-unit="%d"' % self.small.id, body, "not in the unlocked table")
        self.assertIn(self.reactivate_url(), body)
        res = self.post(self.reactivate_url(), {"access_id": access.id}, allow_redirects=False)
        self.assertIn(res.status_code, (302, 303))
        self.assertTrue(res.headers["Location"].endswith("/my/homeschool/%d/practice/progress" % self.student.id))
        access.invalidate_recordset()
        self.assertEqual(access.state, "unlocked")
        self.assertTrue(access.unlocked_on)

    @mute_logger("odoo.http")
    def test_refusals(self):
        self.park_small()
        access = self.access(self.small)
        # a tutor of another learner: this learner is not his
        self.authenticate("hs_teacher_b", "hs_teacher_b")
        self.assertEqual(self.post(self.reactivate_url(), {"access_id": access.id}).status_code, 404)
        # ... nor through his own learner's URL
        res = self.post(self.reactivate_url(self.other_student), {"access_id": access.id})
        self.assertEqual(res.status_code, 403)
        # the learner himself
        self.authenticate("hs_learner", "hs_learner")
        self.assertEqual(self.post(self.reactivate_url(), {"access_id": access.id}).status_code, 403)
        access.invalidate_recordset()
        self.assertEqual(access.state, "parked")
