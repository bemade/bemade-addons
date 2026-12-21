"""Use case: raise a vendor's prices by a percentage from a start date.

Acceptance criteria
-------------------
1. Each price of the vendor in force at the start date ends the day before it,
   and a copy starting on it carries the price raised by the percentage,
   rounded to the Product Price precision.
2. The copy keeps the quantity break, discount, vendor product code and name,
   lead time, currency, company and sequence of the price it replaces. With a
   discount, the list price rises and the discount stays, so the net price
   rises by the same percentage.
3. A price that already had an end date after the start date keeps that end
   date on its raised copy.
4. Every quantity break of a product is raised (one copy per break).
5. A price that ended before the start date, or a price of another vendor, is
   not touched.
6. A zero price is not raised; the preview lists it as left out.
7. A raise that rounding cancels (e.g. 0.10 by 3 %) is not applied; the
   preview lists it as left out.
"""

from datetime import date

from .common import IncreaseCase

DAY_BEFORE = date(2026, 12, 31)


class TestRaise(IncreaseCase):
    def test_price_ends_and_raised_copy_starts(self):
        """Criterion 1."""
        tmpl = self._product("R1")
        tmpl2 = self._product("R2")
        old = self._price(tmpl, 100.0)
        old2 = self._price(tmpl2, 12.37)
        self._run(3.5)
        self.assertEqual(old.date_end, DAY_BEFORE)
        self.assertEqual(old.price, 100.0)
        new = self._in_force(tmpl)
        self.assertEqual(len(new), 1)
        self.assertNotEqual(new, old)
        self.assertEqual(new.date_start, self.start)
        self.assertAlmostEqual(new.price, 103.5)
        # 12.37 x 1.035 = 12.80295, rounded to the Product Price precision.
        self.assertEqual(old2.date_end, DAY_BEFORE)
        self.assertAlmostEqual(self._in_force(tmpl2).price, 12.80)

    def test_copy_keeps_tier_discount_codes_delay_currency_sequence(self):
        """Criterion 2."""
        tmpl = self._product("R3")
        old = self._price(
            tmpl,
            100.0,
            qty=10.0,
            discount=20.0,
            product_code="V-R3",
            product_name="Vendor name R3",
            delay=12,
            currency_id=self.cad.id,
            sequence=7,
            company_id=self.env.company.id,
        )
        self._run(5.0)
        new = self._in_force(tmpl)
        self.assertEqual(len(new), 1)
        self.assertAlmostEqual(new.price, 105.0)
        self.assertEqual(new.min_qty, 10.0)
        self.assertEqual(new.discount, 20.0)
        self.assertEqual(new.product_code, "V-R3")
        self.assertEqual(new.product_name, "Vendor name R3")
        self.assertEqual(new.delay, 12)
        self.assertEqual(new.currency_id, self.cad)
        self.assertEqual(new.sequence, 7)
        self.assertEqual(new.company_id, self.env.company)
        self.assertEqual(new.partner_id, self.vendor)
        self.assertAlmostEqual(new.price_discounted, old.price_discounted * 1.05)

    def test_copy_keeps_later_end_date(self):
        """Criterion 3."""
        tmpl = self._product("R4")
        old = self._price(tmpl, 50.0, end=date(2027, 6, 30))
        self._run(5.0)
        new = self._in_force(tmpl)
        self.assertEqual(old.date_end, DAY_BEFORE)
        self.assertEqual(new.date_start, self.start)
        self.assertEqual(new.date_end, date(2027, 6, 30))

    def test_every_quantity_break_raised(self):
        """Criterion 4."""
        tmpl = self._product("R5")
        self._price(tmpl, 100.0, qty=1.0)
        self._price(tmpl, 90.0, qty=15.0)
        self._price(tmpl, 80.0, qty=30.0)
        self._run(5.0)
        new = self._in_force(tmpl)
        self.assertEqual(new.mapped("min_qty"), [1.0, 15.0, 30.0])
        self.assertEqual(new.mapped("price"), [105.0, 94.5, 84.0])
        self.assertEqual(set(new.mapped("date_start")), {self.start})

    def test_ended_prices_and_other_vendors_untouched(self):
        """Criterion 5."""
        tmpl = self._product("R6")
        ended = self._price(tmpl, 70.0, end=date(2026, 12, 1))
        other = self._price(tmpl, 60.0, partner_id=self.other_vendor.id)
        self._run(5.0)
        self.assertEqual(ended.date_end, date(2026, 12, 1))
        self.assertFalse(self._in_force(tmpl))
        self.assertFalse(other.date_end)
        self.assertEqual(other.price, 60.0)
        self.assertEqual(self._in_force(tmpl, partner=self.other_vendor), other)

    def test_zero_price_left_out(self):
        """Criterion 6."""
        tmpl = self._product("R7")
        zero = self._price(tmpl, 0.0)
        increase = self._run(5.0)
        self.assertFalse(zero.date_end)
        self.assertEqual(self._in_force(tmpl), zero)
        line = increase.line_ids.filtered(lambda line: line.supplierinfo_id == zero)
        self.assertEqual(line.action, "skip")
        self.assertEqual(line.reason, "zero")

    def test_raise_lost_to_rounding_left_out(self):
        """Criterion 7."""
        tmpl = self._product("R8")
        cheap = self._price(tmpl, 0.10)
        increase = self._run(3.0)
        self.assertFalse(cheap.date_end)
        self.assertEqual(self._in_force(tmpl), cheap)
        line = increase.line_ids.filtered(lambda line: line.supplierinfo_id == cheap)
        self.assertEqual(line.action, "skip")
        self.assertEqual(line.reason, "rounding")
