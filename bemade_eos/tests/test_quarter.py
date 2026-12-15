"""Quarters.

Acceptance criteria:
- A rock's year + quarter give its start date and its due date (the quarter's last day),
  for every quarter, and they follow a change of quarter.
- A new rock defaults to the current year and quarter.
- The helpers give the quarter of a date and the quarter that follows (Q4 → Q1 of the
  next year).
"""

from datetime import date

from odoo import fields
from odoo.tests import tagged

from odoo.addons.bemade_eos.models.eos_quarter_mixin import next_quarter, quarter_bounds, quarter_of

from .common import EosCase


@tagged("post_install", "-at_install")
class TestEosQuarter(EosCase):
    def test_quarter_dates(self):
        expected = {
            "1": ("2026-01-01", "2026-03-31"),
            "2": ("2026-04-01", "2026-06-30"),
            "3": ("2026-07-01", "2026-09-30"),
            "4": ("2026-10-01", "2026-12-31"),
        }
        for quarter, (start, end) in expected.items():
            self.rock.write({"quarter": quarter})
            self.assertEqual((str(self.rock.date_start), str(self.rock.date_end)), (start, end), quarter)
        self.assertEqual(quarter_bounds(2028, "1"), (date(2028, 1, 1), date(2028, 3, 31)))

    def test_default_current_quarter(self):
        rock = self.env["eos.rock"].with_user(self.leader).create({"name": "Default quarter"})
        year, quarter = quarter_of(fields.Date.context_today(rock))
        self.assertEqual((rock.year, rock.quarter), (year, quarter))
        self.assertLessEqual(rock.date_start, fields.Date.context_today(rock))
        self.assertGreaterEqual(rock.date_end, fields.Date.context_today(rock))
        self.assertTrue(rock.is_company_rock)
        self.assertEqual(rock.owner_id, self.leader)

    def test_helpers(self):
        self.assertEqual(quarter_of(date(2026, 3, 31)), (2026, "1"))
        self.assertEqual(quarter_of(date(2026, 4, 1)), (2026, "2"))
        self.assertEqual(quarter_of(date(2026, 12, 15)), (2026, "4"))
        self.assertEqual(next_quarter(2026, "2"), (2026, "3"))
        self.assertEqual(next_quarter(2026, "4"), (2027, "1"))
