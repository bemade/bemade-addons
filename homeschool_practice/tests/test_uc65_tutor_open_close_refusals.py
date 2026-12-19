# -*- coding: utf-8 -*-
"""UC-65 — Who may NOT open or close a unit from the portal (task 147).

Acceptance criteria
-------------------
1. A tutor of the learner who is not ticked as managing his practice: 403 on both routes.
2. The learner himself: 403 (even on his own units).
3. A tutor of another learner only: 404, as on the progress page (the learner is not his).
4. Two learners in one family, a tutor managing only one: 403 on the other.
5. A unit of another family: 404 (never confirm it exists); an unknown unit: 404.
6. A GET is not an action. Nothing changes on any refusal.
"""
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from .common import TutorManageHttpCase


@tagged("post_install", "-at_install")
class TestTutorOpenCloseRefusals(TutorManageHttpCase):

    def states(self):
        rows = self.env["homeschool.practice.unit.access"].search(
            [("student_id", "in", (self.student | self.other_student).ids)])
        return {(r.student_id.id, r.unit_id.id): r.state for r in rows}

    def assert_refused(self, login, url, status):
        before = self.states()
        self.authenticate(login, login)
        self.assertEqual(self.post(url, allow_redirects=False).status_code, status, (login, url))
        self.assertEqual(self.states(), before, "nothing written")

    @mute_logger("odoo.http")
    def test_non_managing_tutor(self):
        self.assert_refused("hs_reader", self.unit_url(self.huge, "open"), 403)
        self.assert_refused("hs_reader", self.unit_url(self.small, "close"), 403)

    @mute_logger("odoo.http")
    def test_learner(self):
        self.assert_refused("hs_learner", self.unit_url(self.huge, "open"), 403)
        self.assert_refused("hs_learner", self.unit_url(self.small, "close"), 403)

    @mute_logger("odoo.http")
    def test_tutor_of_another_learner(self):
        self.assert_refused("hs_teacher_b", self.unit_url(self.huge, "open"), 404)
        self.assert_refused("hs_teacher_b", self.unit_url(self.small, "close"), 404)

    @mute_logger("odoo.http")
    def test_managing_one_child_not_the_other(self):
        self.assert_refused("hs_teacher", self.unit_url(self.big, "open", self.other_student), 403)
        self.assert_refused("hs_teacher", self.unit_url(self.small, "close", self.other_student), 403)

    @mute_logger("odoo.http")
    def test_unit_of_another_family_and_bad_ids(self):
        self.assert_refused("hs_teacher", self.unit_url(self.unit_b, "open"), 404)
        self.assert_refused("hs_teacher", self.unit_url(self.unit_b, "close"), 404)
        self.assertFalse(self.env["homeschool.practice.unit.access"].search([("unit_id", "=", self.unit_b.id)]))
        missing = self.env["homeschool.practice.unit"].search([], order="id desc", limit=1).id + 1000
        self.assert_refused("hs_teacher", "/my/homeschool/%d/practice/unit/%d/open" % (self.student.id, missing), 404)
        self.assert_refused("hs_teacher", "/my/homeschool/%d/practice/unit/%d/open" % (999999, self.huge.id), 404)

    @mute_logger("odoo.http")
    def test_get_is_not_an_action(self):
        before = self.states()
        self.authenticate("hs_teacher", "hs_teacher")
        res = self.url_open(self.unit_url(self.huge, "open"), allow_redirects=False)
        self.assertNotIn(res.status_code, (200, 302, 303))
        self.assertEqual(self.states(), before)
