"""Use case 6: a portal assignee finds their tasks.

Visibility itself stays core: a full-access collaborator sees every task of
the project, a limited-access one the tasks they follow, and assignees follow
their tasks. These criteria guard that and add the "My tasks" filter.

Acceptance criteria:

1. When a portal collaborator is assigned, they become a follower of the task
   and receive the standard "You have been assigned to ..." notification.
2. A limited-access collaborator can read the tasks they are assigned to,
   and not the project's other tasks.
3. The portal task list (/my/tasks) has a "My tasks" filter that shows only
   the tasks they are assigned to.
4. After being unassigned, the task no longer shows under "My tasks".
"""

from odoo.exceptions import AccessError
from odoo.fields import Command
from odoo.tests import HttpCase, tagged
from odoo.tools.misc import mute_logger

from .common import PortalAssigneeCommon


@tagged("post_install", "-at_install")
class TestPortalVisibility(HttpCase, PortalAssigneeCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._allow(cls.project)

    def test_assignment_notifies_and_subscribes(self):
        task = self._task(self.project)
        task.with_user(self.internal).write(
            {"user_ids": [Command.link(self.portal_limited.id)]}
        )
        self.assertIn(self.portal_limited.partner_id, task.message_partner_ids)
        # Core sends it with message_notify: a user_notification, which
        # task.message_ids leaves out.
        notified = self.env["mail.message"].search(
            [
                ("model", "=", "project.task"),
                ("res_id", "=", task.id),
                ("partner_ids", "in", self.portal_limited.partner_id.ids),
                ("subject", "ilike", "You have been assigned"),
            ]
        )
        self.assertTrue(notified)

    @mute_logger("odoo.addons.base.models.ir_rule")
    def test_limited_collaborator_reads_assigned_task(self):
        assigned = self._task(self.project, users=self.portal_limited)
        other = self._task(self.project)
        self.assertEqual(
            assigned.with_user(self.portal_limited).read(["name"])[0]["name"],
            assigned.name,
        )
        with self.assertRaises(AccessError):
            other.with_user(self.portal_limited).read(["name"])

    def test_my_tasks_filter(self):
        mine = self._task(self.project, users=self.portal_full, name="Mine To Do")
        self._task(self.project, users=self.internal, name="Theirs To Do")
        self.authenticate(self.portal_full.login, self.portal_full.login)
        page = self.url_open("/my/tasks?filterby=my").text
        self.assertIn("My Tasks", page)
        self.assertIn("Mine To Do", page)
        self.assertNotIn("Theirs To Do", page)
        # Without the filter, the full-access collaborator sees both.
        page = self.url_open("/my/tasks").text
        self.assertIn("Theirs To Do", page)

        mine.user_ids = [Command.unlink(self.portal_full.id)]
        page = self.url_open("/my/tasks?filterby=my").text
        self.assertNotIn("Mine To Do", page)
