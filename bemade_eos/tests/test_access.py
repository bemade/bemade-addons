"""Access.

Acceptance criteria:
- Every employee reads the goals and the rocks, and cannot create, change or delete them;
  « New » and « Delete » are not offered to them.
- A rock's owner updates its status and notes, nothing else, and only on their own rocks.
- The EOS leadership group creates, changes and deletes goals and rocks.
"""

from lxml import etree

from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from .common import EosCase


@tagged("post_install", "-at_install")
class TestEosAccess(EosCase):
    def test_employee_reads_only(self):
        Goal = self.env["eos.goal"].with_user(self.employee)
        Rock = self.env["eos.rock"].with_user(self.employee)
        self.assertIn(self.goal, Goal.search([]))
        self.assertIn(self.rock, Rock.search([]))
        self.assertEqual(self.rock.with_user(self.employee).read(["name"])[0]["name"],
                         "Launch the maintenance plan offer")
        with mute_logger("odoo.addons.base.models.ir_model", "odoo.addons.base.models.ir_rule"):
            with self.assertRaises(AccessError):
                Goal.create({"name": "Self-made goal"})
            with self.assertRaises(AccessError):
                self.goal.with_user(self.employee).write({"status": "missed"})
            with self.assertRaises(AccessError):
                Rock.create({"name": "Self-made rock"})
            with self.assertRaises(AccessError):
                self.rock.with_user(self.employee).write({"status": "off_track"})
            with self.assertRaises(AccessError):
                self.rock.with_user(self.employee).unlink()

    def test_owner_status_and_notes_only(self):
        rock = self.rock.with_user(self.owner)
        rock.write({"status": "off_track", "notes": "<p>Waiting on the price list</p>"})
        self.assertEqual(self.rock.status, "off_track")
        with mute_logger("odoo.addons.base.models.ir_model", "odoo.addons.base.models.ir_rule"):
            with self.assertRaises(AccessError):
                rock.write({"name": "An easier rock"})
            with self.assertRaises(AccessError):
                rock.write({"quarter": "2"})
            with self.assertRaises(AccessError):
                rock.unlink()
            other = self.env["eos.rock"].with_user(self.leader).create(
                {"name": "Someone else's rock", "year": 2026, "quarter": "1", "owner_id": self.leader.id})
            with self.assertRaises(AccessError):
                other.with_user(self.owner).write({"status": "off_track"})
        # the owner logs progress in the chatter
        rock.message_post(body="Half the price list is in")

    def test_leadership_manages(self):
        goal = self.env["eos.goal"].with_user(self.leader).create({"name": "Leader goal", "year": 2026})
        goal.write({"status": "achieved", "measurable": "Done"})
        rock = self.env["eos.rock"].with_user(self.leader).create(
            {"name": "Leader rock", "year": 2026, "quarter": "2", "owner_id": self.owner.id,
             "department_id": self.department.id, "goal_id": goal.id})
        rock.write({"name": "Renamed rock", "owner_id": self.employee.id})
        rock.unlink()
        goal.unlink()

    def _arch(self, user, model, view_type):
        arch = self.env[model].with_user(user).get_views([(False, view_type)])["views"][view_type]["arch"]
        return etree.fromstring(arch)

    def test_no_failing_buttons(self):
        for model, view_types in (("eos.goal", ("list", "form")), ("eos.rock", ("list", "form", "kanban"))):
            for view_type in view_types:
                employee_arch = self._arch(self.employee, model, view_type)
                self.assertEqual(employee_arch.get("create"), "0", (model, view_type))
                leader_arch = self._arch(self.leader, model, view_type)
                self.assertNotEqual(leader_arch.get("create"), "0", (model, view_type))
        self.assertEqual(self._arch(self.employee, "eos.goal", "form").get("edit"), "0")
        # rock owners edit status and notes from the form
        self.assertNotEqual(self._arch(self.owner, "eos.rock", "form").get("edit"), "0")
