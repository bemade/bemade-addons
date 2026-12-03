"""Use case 4: a portal collaborator assigns and unassigns themselves.

Core context: through project sharing, a portal user edits a task if they
are a collaborator with full access, or a collaborator following the task
(``project_task_rule_portal_project_sharing``). Core never lets a portal user
write ``user_ids`` (``PROJECT_TASK_WRITABLE_FIELDS``) and shows the names
through ``portal_user_names``. The module keeps that, and adds two actions
on the project-sharing form: "Assign me" and "Unassign me".

Acceptance criteria:

1. A portal collaborator who can read the task sees its assignees
   (``portal_user_names``, core).
2. On a project with the option on, one who can edit the task assigns and
   unassigns themselves with the two actions; the buttons show only when
   they apply.
3. They cannot add another user, and cannot remove another assignee: a
   direct write of ``user_ids`` stays refused, as in core.
4. On a project with the option off, "Assign me" is refused.
5. A limited-access collaborator can use the actions on a task they follow,
   and cannot reach a task they don't.
6. The project-sharing form offers both actions.
"""

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tests import Form, tagged
from odoo.tools.misc import mute_logger

from .common import PortalAssigneeCommon


@tagged("post_install", "-at_install")
class TestPortalSelfAssign(PortalAssigneeCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._allow(cls.project)

    def test_sees_assignees(self):
        task = self._task(self.project, users=self.internal)
        names = task.with_user(self.portal_full).portal_user_names
        self.assertIn(self.internal.name, names)

    def test_assign_and_unassign_self(self):
        task = self._task(self.project, users=self.internal)
        as_portal = task.with_user(self.portal_full)
        self.assertTrue(as_portal.portal_can_assign_self)
        self.assertFalse(as_portal.portal_is_assignee)
        as_portal.action_assign_me()
        self.assertEqual(task.user_ids, self.internal | self.portal_full)
        as_portal.invalidate_recordset()
        self.assertTrue(as_portal.portal_is_assignee)
        self.assertFalse(as_portal.portal_can_assign_self)
        as_portal.action_unassign_me()
        self.assertEqual(task.user_ids, self.internal)

    @mute_logger("odoo.models", "odoo.addons.base.models.ir_rule")
    def test_cannot_assign_or_remove_others(self):
        task = self._task(self.project, users=self.internal)
        as_portal = task.with_user(self.portal_full)
        with self.assertRaises(UserError):
            as_portal.write({"user_ids": [Command.link(self.portal_limited.id)]})
        with self.assertRaises(UserError):
            as_portal.write({"user_ids": [Command.unlink(self.internal.id)]})
        self.assertEqual(task.user_ids, self.internal)

    @mute_logger("odoo.models")
    def test_option_off_refuses(self):
        task = self._task(self.other_project)
        self.env["project.collaborator"].create(
            {
                "project_id": self.other_project.id,
                "partner_id": self.portal_full.partner_id.id,
            }
        )
        as_portal = task.with_user(self.portal_full)
        self.assertFalse(as_portal.portal_can_assign_self)
        with self.assertRaises(ValidationError):
            as_portal.action_assign_me()

    @mute_logger("odoo.models", "odoo.addons.base.models.ir_rule")
    def test_limited_access_collaborator(self):
        followed = self._task(self.project)
        followed.message_subscribe(partner_ids=self.portal_limited.partner_id.ids)
        followed.with_user(self.portal_limited).action_assign_me()
        self.assertEqual(followed.user_ids, self.portal_limited)
        unfollowed = self._task(self.project)
        with self.assertRaises(AccessError):
            unfollowed.with_user(self.portal_limited).action_assign_me()

    def test_sharing_form_loads_for_portal(self):
        """The fields the module adds are readable through project sharing
        (core refuses any task field outside its portal-readable list)."""
        task = self._task(self.project, users=self.internal)
        form = Form(
            task.with_user(self.portal_full),
            view="project.project_sharing_project_task_view_form",
        )
        self.assertEqual(form.name, task.name)

    def test_sharing_form_offers_actions(self):
        view = self.env.ref("project.project_sharing_project_task_view_form")
        arch = (
            self.env["project.task"]
            .with_user(self.portal_full)
            .get_views([(view.id, "form")])["views"]["form"]["arch"]
        )
        self.assertIn("action_assign_me", arch)
        self.assertIn("action_unassign_me", arch)
