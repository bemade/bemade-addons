"""Use case: prices with no start date, or that started over a year ago.

Acceptance criteria
-------------------
1. By default they are raised like the others, and the preview marks them
   (undated, old) and counts them.
2. With "Leave out undated prices", a price with no start date is not changed;
   the preview lists it as left out.
3. With "Leave out old prices", a price that started more than a year before
   the start date is not changed; one that started less than a year before is
   raised.
4. When several prices are in force for one product and break and the one Odoo
   buys at is left out by these options, nothing changes for that break.
"""

from datetime import date

from .common import IncreaseCase


class TestUndatedAndOld(IncreaseCase):
    def test_raised_and_marked_by_default(self):
        """Criterion 1."""
        undated_tmpl = self._product("U1")
        old_tmpl = self._product("U2")
        undated = self._price(undated_tmpl, 10.0, start=False)
        old = self._price(old_tmpl, 20.0, start=date(2025, 12, 31))
        increase = self._run(10.0)
        self.assertAlmostEqual(self._in_force(undated_tmpl).price, 11.0)
        self.assertAlmostEqual(self._in_force(old_tmpl).price, 22.0)
        lines = {line.supplierinfo_id: line for line in increase.line_ids}
        self.assertTrue(lines[undated].is_undated)
        self.assertFalse(lines[undated].is_old)
        self.assertTrue(lines[old].is_old)
        self.assertEqual(increase.count_undated, 1)
        self.assertEqual(increase.count_old, 1)

    def test_leave_out_undated(self):
        """Criterion 2."""
        tmpl = self._product("U3")
        undated = self._price(tmpl, 10.0, start=False)
        increase = self._run(10.0, skip_undated=True)
        self.assertFalse(undated.date_end)
        self.assertEqual(self._in_force(tmpl), undated)
        line = increase.line_ids.filtered(lambda line: line.supplierinfo_id == undated)
        self.assertEqual((line.action, line.reason), ("skip", "undated"))

    def test_leave_out_old(self):
        """Criterion 3."""
        old_tmpl = self._product("U4")
        recent_tmpl = self._product("U5")
        old = self._price(old_tmpl, 10.0, start=date(2025, 12, 31))
        self._price(recent_tmpl, 10.0, start=date(2026, 1, 2))
        increase = self._run(10.0, skip_old=True)
        self.assertFalse(old.date_end)
        self.assertAlmostEqual(self._in_force(recent_tmpl).price, 11.0)
        line = increase.line_ids.filtered(lambda line: line.supplierinfo_id == old)
        self.assertEqual((line.action, line.reason), ("skip", "old"))

    def test_left_out_cheapest_keeps_the_break(self):
        """Criterion 4."""
        tmpl = self._product("U6")
        undated = self._price(tmpl, 90.0, start=False)
        dated = self._price(tmpl, 100.0)
        increase = self._run(10.0, skip_undated=True)
        self.assertFalse(undated.date_end)
        self.assertFalse(dated.date_end)
        self.assertEqual(set(increase.line_ids.mapped("action")), {"skip"})
