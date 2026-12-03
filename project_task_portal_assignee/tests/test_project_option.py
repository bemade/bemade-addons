"""Use case 1: a project allows its portal collaborators to be assigned.

Acceptance criteria:

1. Inert by default: with the option off on every project, nothing changes
   in the user interface (the Assignees field offers internal users only).
   Core relies on that domain alone; the module adds the server-side check,
   so newly assigning a portal user where it is not allowed is refused even
   through code. Existing assignments and writes that add no portal user are
   untouched.
2. The option can be turned on only on a project whose visibility includes
   portal users (``invited_users`` or ``portal``); on ``followers`` or
   ``employees`` it is refused.
3. With the option on, only the project's portal collaborators become
   assignable; other portal users stay refused.
"""

from odoo.exceptions import ValidationError
from odoo.tests import Form, tagged
from odoo.tools.misc import mute_logger

from .common import PortalAssigneeCommon


@tagged("post_install", "-at_install")
class TestProjectOption(PortalAssigneeCommon):
    def test_option_off_by_default(self):
        self.assertFalse(self.project.allow_collaborator_assignees)

    def test_off_form_offers_internal_users_only(self):
        task = self._task(self.project)
        Form(task.with_user(self.internal))  # the form view still builds
        offered = self._offered_users(task)
        self.assertNotIn(self.portal_full, offered)
        self.assertIn(self.internal, offered)

    def test_on_form_offers_collaborators(self):
        self._allow(self.project)
        task = self._task(self.project)
        offered = self._offered_users(task)
        self.assertIn(self.portal_full, offered)
        self.assertIn(self.portal_limited, offered)
        self.assertNotIn(self.portal_outsider, offered)
        self.assertIn(self.internal, offered)

    @mute_logger("odoo.models")
    def test_off_refuses_portal_collaborator(self):
        with self.assertRaises(ValidationError):
            self._task(self.project, users=self.portal_full)

    def test_off_leaves_existing_portal_assignment(self):
        task = self._task(self.project)
        # An assignment made before the module (simulated with a raw write).
        self.env.cr.execute(
            "INSERT INTO project_task_user_rel (task_id, user_id) VALUES (%s, %s)",
            (task.id, self.portal_full.id),
        )
        task.invalidate_recordset(["user_ids"])
        task.write({"name": "Renamed", "user_ids": [(4, self.internal.id)]})
        self.assertIn(self.portal_full, task.user_ids)

    @mute_logger("odoo.models")
    def test_option_refused_without_portal_visibility(self):
        for visibility in ("followers", "employees"):
            project = self.env["project.project"].create(
                {"name": visibility, "privacy_visibility": visibility}
            )
            with self.assertRaises(ValidationError):
                project.allow_collaborator_assignees = True

    def test_option_allowed_with_portal_visibility(self):
        for visibility in ("invited_users", "portal"):
            project = self.env["project.project"].create(
                {"name": visibility, "privacy_visibility": visibility}
            )
            project.allow_collaborator_assignees = True
            self.assertTrue(project.allow_collaborator_assignees)

    def test_on_collaborator_assignable(self):
        self._allow(self.project)
        task = self._task(self.project, users=self.portal_full | self.internal)
        self.assertEqual(task.user_ids, self.portal_full | self.internal)

    @mute_logger("odoo.models")
    def test_on_outsider_refused(self):
        self._allow(self.project)
        with self.assertRaises(ValidationError):
            self._task(self.project, users=self.portal_outsider)
