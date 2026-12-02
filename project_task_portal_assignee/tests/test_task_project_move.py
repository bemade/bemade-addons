"""Use case 3: a task with a portal assignee moves to another project.

Acceptance criteria:

1. Moving the task to a project where its portal assignee could not be
   assigned (option off, or not a collaborator there) is refused with a
   message naming the assignee and the target project (by design: refuse,
   don't silently drop; an internal user reorganising is not a revocation of
   access).
2. Moving it to a project with the option on where the same portal user is a
   collaborator works.
3. Moving a task whose assignees are all internal behaves as in core.
"""

from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from .common import PortalAssigneeCommon


@tagged("post_install", "-at_install")
class TestTaskProjectMove(PortalAssigneeCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._allow(cls.project)
        cls.task = cls.env["project.task"].create(
            {
                "name": "Movable",
                "project_id": cls.project.id,
                "user_ids": [(6, 0, (cls.portal_full | cls.internal).ids)],
            }
        )

    @mute_logger("odoo.models")
    def test_move_refused_option_off(self):
        with self.assertRaises(ValidationError) as caught:
            self.task.project_id = self.other_project
        message = str(caught.exception)
        self.assertIn(self.portal_full.name, message)
        self.assertIn(self.other_project.name, message)

    @mute_logger("odoo.models")
    def test_move_refused_not_collaborator(self):
        self._allow(self.other_project)
        with self.assertRaises(ValidationError):
            self.task.project_id = self.other_project

    def test_move_allowed_when_collaborator(self):
        self._allow(self.other_project)
        self.env["project.collaborator"].create(
            {
                "project_id": self.other_project.id,
                "partner_id": self.portal_full.partner_id.id,
            }
        )
        self.task.project_id = self.other_project
        self.assertEqual(self.task.project_id, self.other_project)
        self.assertIn(self.portal_full, self.task.user_ids)

    def test_move_internal_only_task(self):
        task = self._task(self.project, users=self.internal)
        task.project_id = self.other_project
        self.assertEqual(task.user_ids, self.internal)
