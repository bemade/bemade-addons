"""Rock and goal statuses.

Acceptance criteria:
- A rock is on track or off track at any time; it is marked done or not done only once
  its quarter has started (a future rock cannot be closed).
- A rock with a department is a team rock; without, a company rock.
- A goal lists the rocks that support it (count and smart button).
"""

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from .common import EosCase


@tagged("post_install", "-at_install")
class TestEosStatus(EosCase):
    def test_closed_only_once_started(self):
        today = fields.Date.context_today(self.rock)
        future = self.env["eos.rock"].with_user(self.leader).create({
            "name": "Future rock", "year": today.year + 1, "quarter": "1", "owner_id": self.owner.id})
        future.write({"status": "off_track"})
        future.write({"status": "on_track"})
        for status in ("done", "not_done"):
            with self.assertRaises(ValidationError), mute_logger("odoo.sql_db"):
                future.write({"status": status})
        # the 2026 Q1 rock has started (today is after 2026-01-01 in any test run from 2026 on)
        self.rock.with_user(self.owner).write({"status": "done"})
        self.assertEqual(self.rock.status, "done")
        self.rock.with_user(self.owner).write({"status": "not_done"})
        self.assertEqual(self.rock.status, "not_done")

    def test_company_and_team_rocks(self):
        self.assertTrue(self.rock.is_company_rock)
        self.rock.with_user(self.leader).write({"department_id": self.department.id})
        self.assertFalse(self.rock.is_company_rock)
        Rock = self.env["eos.rock"]
        self.assertIn(self.rock, Rock.search([("is_company_rock", "=", False)]))

    def test_goal_rocks(self):
        self.assertEqual(self.goal.rock_count, 1)
        action = self.goal.with_user(self.employee).action_open_rocks()
        self.assertEqual(self.env["eos.rock"].search(action["domain"]), self.rock)
        self.assertEqual(action["context"]["default_goal_id"], self.goal.id)
        self.assertEqual(self.goal.display_name, "2026 · Grow recurring revenue")
        self.assertEqual(self.rock.display_name, "Launch the maintenance plan offer (Q1 2026)")
