"""Closing a Field Service task closes its OPEN subtasks only.

Acceptance criteria:
  1. "Mark as done" on an FSM task makes its open subtasks done; a cancelled
     subtask stays cancelled and is not validated (fsm_done stays False).
  2. Writing state done on an FSM task makes its open subtasks done; a
     cancelled subtask stays cancelled.
  3. Cancelling an FSM task cancels its open subtasks; a done subtask stays done.
  4. An open grandchild under an open subtask follows (on state write and on
     "Mark as done"); the subtree of a cancelled subtask is left alone.
  5. Outside Field Service, closing a task leaves its subtasks untouched.
  6. Contacts still propagate to every subtask, closed ones included.
"""

from odoo.tests import tagged

from .test_bemade_fsm_common import BemadeFSMBaseTest


@tagged("-at_install", "post_install")
class TestSubtaskStateCascade(BemadeFSMBaseTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.project = cls.env.ref("industry_fsm.fsm_project")
        cls.plain_project = cls.env["project.project"].create(
            {"name": "Cascade Plain Project"}
        )
        cls.customer = cls._generate_partner(name="Cascade Customer")

    def _task(self, name, parent=None, project=None, state=None):
        vals = {
            "name": name,
            "project_id": (project or self.project).id,
            "partner_id": self.customer.id,
        }
        if parent:
            vals["parent_id"] = parent.id
        task = self.env["project.task"].create(vals)
        if state:
            task.state = state
        return task

    def _family(self, project=None):
        parent = self._task("Visit", project=project)
        open_child = self._task("Open", parent, project)
        cancelled_child = self._task("Cancelled", parent, project, "1_canceled")
        done_child = self._task("Done", parent, project, "1_done")
        return parent, open_child, cancelled_child, done_child

    def test_mark_done_skips_cancelled_subtask(self):
        parent, open_child, cancelled_child, done_child = self._family()
        parent.action_fsm_validate(True)
        self.assertEqual(parent.state, "1_done")
        self.assertEqual(open_child.state, "1_done")
        self.assertTrue(open_child.fsm_done)
        self.assertEqual(cancelled_child.state, "1_canceled")
        self.assertFalse(cancelled_child.fsm_done)
        self.assertEqual(done_child.state, "1_done")

    def test_state_done_skips_cancelled_subtask(self):
        parent, open_child, cancelled_child, done_child = self._family()
        parent.state = "1_done"
        self.assertEqual(open_child.state, "1_done")
        self.assertEqual(cancelled_child.state, "1_canceled")
        self.assertEqual(done_child.state, "1_done")

    def test_cancel_keeps_done_subtask(self):
        parent, open_child, cancelled_child, done_child = self._family()
        parent.state = "1_canceled"
        self.assertEqual(open_child.state, "1_canceled")
        self.assertEqual(cancelled_child.state, "1_canceled")
        self.assertEqual(done_child.state, "1_done")

    def test_open_grandchild_follows_open_child(self):
        parent = self._task("Visit")
        child = self._task("Child", parent)
        grandchild = self._task("Grandchild", child)
        parent.state = "1_canceled"
        self.assertEqual(child.state, "1_canceled")
        self.assertEqual(grandchild.state, "1_canceled")

    def test_mark_done_reaches_open_grandchild_only_through_open_child(self):
        parent = self._task("Visit")
        open_child = self._task("Open child", parent)
        open_grandchild = self._task("Open grandchild", open_child)
        cancelled_child = self._task("Cancelled child", parent)
        hidden_grandchild = self._task("Under cancelled", cancelled_child)
        cancelled_child.state = "1_canceled"
        hidden_grandchild.state = "01_in_progress"  # reopened by hand
        parent.action_fsm_validate(True)
        self.assertEqual(open_grandchild.state, "1_done")
        self.assertTrue(open_grandchild.fsm_done)
        self.assertEqual(cancelled_child.state, "1_canceled")
        self.assertEqual(hidden_grandchild.state, "01_in_progress")
        self.assertFalse(hidden_grandchild.fsm_done)

    def test_no_cascade_outside_field_service(self):
        parent = self._task("Plain parent", project=self.plain_project)
        child = self._task("Plain child", parent, self.plain_project)
        parent.state = "1_done"
        self.assertEqual(child.state, "01_in_progress")
        parent.state = "1_canceled"
        self.assertEqual(child.state, "01_in_progress")

    def test_contacts_still_reach_closed_subtasks(self):
        parent, open_child, cancelled_child, done_child = self._family()
        contact = self._generate_partner("Site Person", "person", self.customer)
        parent.site_contacts = contact
        for child in (open_child, cancelled_child, done_child):
            self.assertEqual(child.site_contacts, contact)
