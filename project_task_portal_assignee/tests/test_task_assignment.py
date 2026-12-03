"""Use case 2: an internal user assigns a portal collaborator to a task.

Acceptance criteria:

1. On a project with the option on, an internal user can pick a portal
   collaborator of that project in the task form's Assignees (``Form``: the
   field's domain offers them) and save; the standard ``user_ids`` field
   holds them, no new field.
2. A portal user who is not a collaborator of the task's project is not
   offered, and is refused on save.
3. The refusal is server-side: assigning a portal user who may not be
   assigned is refused on ``create`` and on ``write``.
4. A task without a project never accepts a portal assignee.
5. Internal assignees behave as in core on every project.
6. Unassigning a portal assignee works as in core.
"""

from odoo.exceptions import ValidationError
from odoo.fields import Command
from odoo.tests import Form, tagged
from odoo.tools.misc import mute_logger

from .common import PortalAssigneeCommon


@tagged("post_install", "-at_install")
class TestTaskAssignment(PortalAssigneeCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._allow(cls.project)

    def test_form_assigns_collaborator(self):
        task = self._task(self.project)
        self.assertIn(self.portal_full, self._offered_users(task))
        with Form(task.with_user(self.internal)) as form:
            form.user_ids.add(self.portal_full)
        self.assertEqual(task.user_ids, self.portal_full)

    @mute_logger("odoo.models")
    def test_form_refuses_outsider(self):
        task = self._task(self.project)
        self.assertNotIn(self.portal_outsider, self._offered_users(task))
        form = Form(task.with_user(self.internal))
        form.user_ids.add(self.portal_outsider)
        with self.assertRaises(ValidationError):
            form.save()

    @mute_logger("odoo.models")
    def test_create_and_write_refuse_outsider(self):
        with self.assertRaises(ValidationError):
            self._task(self.project, users=self.portal_outsider)
        task = self._task(self.project)
        with self.assertRaises(ValidationError):
            task.write({"user_ids": [Command.link(self.portal_outsider.id)]})

    @mute_logger("odoo.models")
    def test_private_task_refuses_portal_user(self):
        with self.assertRaises(ValidationError):
            self._task(users=self.portal_full)

    def test_internal_assignees_unaffected(self):
        task = self._task(self.other_project, users=self.internal)
        self.assertEqual(task.user_ids, self.internal)
        private = self._task(users=self.internal)
        self.assertEqual(private.user_ids, self.internal)

    def test_unassign_portal_assignee(self):
        task = self._task(self.project, users=self.portal_full | self.internal)
        task.write({"user_ids": [Command.unlink(self.portal_full.id)]})
        self.assertEqual(task.user_ids, self.internal)
