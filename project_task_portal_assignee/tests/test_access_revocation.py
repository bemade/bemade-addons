"""Use case 5: removing a portal user's access always works.

Acceptance criteria (by design, revoking access is never refused):

1. Removing a portal assignee from the project's collaborators succeeds; they
   are unassigned from the project's open tasks and a note naming them is
   posted on each of those tasks.
2. Changing the project's visibility to one without portal users succeeds
   (the option turns off with it), with the same unassignment and notes
   (core also unsubscribes them).
3. Turning the option off succeeds, with the same unassignment and notes.
4. Closed tasks keep their assignees as a record of who did the work.
5. Internal assignees are never touched.
"""

from odoo.tests import tagged

from .common import PortalAssigneeCommon


@tagged("post_install", "-at_install")
class TestAccessRevocation(PortalAssigneeCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._allow(cls.project)
        both = cls.portal_full | cls.internal
        cls.open_a = cls.env["project.task"].create(
            {"name": "Open A", "project_id": cls.project.id, "user_ids": [(6, 0, both.ids)]}
        )
        cls.open_b = cls.env["project.task"].create(
            {"name": "Open B", "project_id": cls.project.id, "user_ids": [(6, 0, both.ids)]}
        )
        cls.done = cls.env["project.task"].create(
            {"name": "Done", "project_id": cls.project.id, "user_ids": [(6, 0, both.ids)]}
        )
        cls.done.state = "1_done"

    def _assert_revoked(self, user):
        for task in self.open_a | self.open_b:
            self.assertNotIn(user, task.user_ids, task.name)
            self.assertIn(self.internal, task.user_ids, task.name)
            note = task.message_ids[:1]
            self.assertIn(user.name, note.body or "", task.name)
        self.assertIn(user, self.done.user_ids)

    def test_collaborator_removed(self):
        collaborator = self.project.collaborator_ids.filtered(
            lambda c: c.partner_id == self.portal_full.partner_id
        )
        collaborator.unlink()
        self._assert_revoked(self.portal_full)

    def test_collaborator_removed_through_project(self):
        collaborator = self.project.collaborator_ids.filtered(
            lambda c: c.partner_id == self.portal_full.partner_id
        )
        self.project.write({"collaborator_ids": [(2, collaborator.id)]})
        self._assert_revoked(self.portal_full)

    def test_visibility_no_longer_portal(self):
        self.project.privacy_visibility = "employees"
        self.assertFalse(self.project.allow_collaborator_assignees)
        self._assert_revoked(self.portal_full)

    def test_option_turned_off(self):
        self.project.allow_collaborator_assignees = False
        self._assert_revoked(self.portal_full)

    def test_other_collaborator_untouched(self):
        task = self._task(self.project, users=self.portal_limited)
        collaborator = self.project.collaborator_ids.filtered(
            lambda c: c.partner_id == self.portal_full.partner_id
        )
        collaborator.unlink()
        self.assertEqual(task.user_ids, self.portal_limited)
