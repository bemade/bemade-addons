# -*- coding: utf-8 -*-
"""UC-63 — Who manages a learner's practice (task 147).

Acceptance criteria
-------------------
1. A learner has « Tutors who manage practice » (``practice_manager_user_ids``), empty by
   default: no tutor opens or closes a unit until a parent ticks him.
2. Only the learner's resource users (his tutors) can be ticked: anyone else is refused
   (ValidationError), and so is removing a tutor who is still ticked.
3. The setting sits on the learner's form, Practice tab, next to « Unlock units taught ».
4. Per learner: ticking a tutor for one learner gives him nothing on another learner he follows.
"""
from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from .common import TutorManageHttpCase


@tagged("post_install", "-at_install")
class TestPracticeManagers(TutorManageHttpCase):

    def test_default_empty(self):
        partner = self.env["res.partner"].create({"name": "New Learner"})
        student = self.env["homeschool.student"].create({"partner_id": partner.id})
        self.assertFalse(student.practice_manager_user_ids)

    @mute_logger("odoo.models")
    def test_only_resource_users(self):
        with self.assertRaises(ValidationError):
            self.student.practice_manager_user_ids = [fields.Command.link(self.other_teacher.id)]
        with self.assertRaises(ValidationError):
            self.student.practice_manager_user_ids = [fields.Command.link(self.learner.id)]

    @mute_logger("odoo.models")
    def test_cannot_drop_a_ticked_tutor(self):
        with self.assertRaises(ValidationError):
            self.student.resource_user_ids = [fields.Command.unlink(self.teacher.id)]
        # unticked first: fine
        self.student.practice_manager_user_ids = [fields.Command.unlink(self.teacher.id)]
        self.student.resource_user_ids = [fields.Command.unlink(self.teacher.id)]
        self.assertNotIn(self.teacher, self.student.resource_user_ids)

    def test_per_learner(self):
        self.assertIn(self.teacher, self.other_student.resource_user_ids)
        self.assertNotIn(self.teacher, self.other_student.practice_manager_user_ids)

    def test_on_the_student_form(self):
        arch = self.env.ref("homeschool_practice.view_student_form_practice").arch
        self.assertIn('name="practice_manager_user_ids"', arch)
        view = self.env["homeschool.student"].get_view(view_type="form")
        self.assertIn('name="practice_manager_user_ids"', view["arch"])
