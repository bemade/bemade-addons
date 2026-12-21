"""Use case: a newer price already exists, and running the increase twice.

Acceptance criteria
-------------------
1. When the vendor already has a price for a product and quantity break
   starting on or after the start date, nothing changes for that product and
   break; the preview lists it as left out, with the newer price's date.
2. Confirming a second increase for the same vendor and date raises nothing
   twice: the prices raised by the first are left out as newer.
3. A later increase at a later date raises the prices of the first one.
"""

from datetime import date

from .common import IncreaseCase


class TestNewerAndRerun(IncreaseCase):
    def test_newer_price_leaves_break_alone(self):
        """Criterion 1."""
        tmpl = self._product("N1")
        current = self._price(tmpl, 100.0)
        later = self._price(tmpl, 110.0, start=date(2027, 3, 1))
        tmpl2 = self._product("N2")
        current2 = self._price(tmpl2, 50.0)
        same_day = self._price(tmpl2, 55.0, start=self.start)
        other_break = self._price(tmpl2, 45.0, qty=10.0)
        increase = self._run(5.0)
        self.assertFalse(current.date_end)
        self.assertEqual(later.price, 110.0)
        self.assertFalse(current2.date_end)
        self.assertEqual(same_day.price, 55.0)
        self.assertEqual(other_break.date_end, date(2026, 12, 31))
        line = increase.line_ids.filtered(lambda line: line.supplierinfo_id == current)
        self.assertEqual((line.action, line.reason), ("skip", "newer"))
        self.assertEqual(line.newer_date, date(2027, 3, 1))
        line2 = increase.line_ids.filtered(
            lambda line: line.supplierinfo_id == current2
        )
        self.assertEqual((line2.action, line2.reason), ("skip", "newer"))
        self.assertEqual(line2.newer_date, self.start)

    def test_same_date_twice_raises_once(self):
        """Criterion 2."""
        tmpl = self._product("N3")
        self._price(tmpl, 100.0)
        self._run(5.0)
        second = self._run(5.0)
        self.assertEqual(second.count_raise, 0)
        new = self._in_force(tmpl)
        self.assertEqual(len(new), 1)
        self.assertAlmostEqual(new.price, 105.0)

    def test_later_increase_raises_again(self):
        """Criterion 3."""
        tmpl = self._product("N4")
        self._price(tmpl, 100.0)
        self._run(5.0)
        self._run(5.0, start=date(2027, 7, 1))
        self.assertAlmostEqual(self._in_force(tmpl).price, 105.0)
        new = self._in_force(tmpl, when=date(2027, 7, 1))
        self.assertEqual(len(new), 1)
        self.assertAlmostEqual(new.price, 110.25)
