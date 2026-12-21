"""Use case: several prices in force for one product and quantity break.

Acceptance criteria
-------------------
1. The one Odoo would buy at (lowest net price after discount, converted to
   the company currency, then sequence, then id: core ``_select_seller``
   order) is raised; the others end the day before the start date and get no
   copy.
2. Afterwards exactly one price is in force for that product and quantity on
   the start date, and Odoo selects it for that vendor.
3. The preview shows the raised price and the ended ones.
"""

from datetime import date

from .common import IncreaseCase

DAY_BEFORE = date(2026, 12, 31)


class TestSeveralPrices(IncreaseCase):
    def test_cheapest_raised_others_ended(self):
        """Criteria 1 and 2."""
        tmpl = self._product("D1")
        first = self._price(tmpl, 100.0, sequence=1)
        cheapest = self._price(tmpl, 90.0, sequence=5)
        third = self._price(tmpl, 95.0, start=date(2026, 9, 1))
        self._run(5.0)
        for price in (first, cheapest, third):
            self.assertEqual(price.date_end, DAY_BEFORE)
        new = self._in_force(tmpl)
        self.assertEqual(len(new), 1)
        self.assertAlmostEqual(new.price, 94.5)
        self.assertEqual(new.sequence, 5)
        seller = tmpl.product_variant_id._select_seller(
            partner_id=self.vendor, quantity=1.0, date=self.start
        )
        self.assertEqual(seller, new)

    def test_cheapest_compared_after_discount_and_currency(self):
        """Criterion 1, on net price and currency."""
        company_currency = self.env.company.currency_id
        eur = self.env.ref("base.EUR")
        eur.active = True
        if company_currency == eur:
            self.skipTest("needs a company currency other than EUR")
        self.env["res.currency.rate"].create(
            {
                "currency_id": eur.id,
                "name": date(2026, 1, 1),
                "rate": 2.0,
                "company_id": self.env.company.id,
            }
        )
        tmpl = self._product("D2")
        tmpl2 = self._product("D3")
        # Net 80 after discount beats a plain 85.
        discounted = self._price(
            tmpl, 100.0, discount=20.0, currency_id=company_currency.id
        )
        self._price(tmpl, 85.0, currency_id=company_currency.id)
        # 150 EUR at 2 EUR per company unit is 75, below 80.
        self._price(tmpl2, 80.0, currency_id=company_currency.id)
        foreign = self._price(tmpl2, 150.0, currency_id=eur.id)
        increase = self._run(10.0)
        raised = increase.line_ids.filtered(lambda line: line.action == "raise")
        self.assertEqual(raised.supplierinfo_id, discounted | foreign)
        new = self._in_force(tmpl)
        self.assertAlmostEqual(new.price, 110.0)
        self.assertEqual(new.discount, 20.0)
        new2 = self._in_force(tmpl2)
        self.assertAlmostEqual(new2.price, 165.0)
        self.assertEqual(new2.currency_id, eur)

    def test_preview_shows_raised_and_ended(self):
        """Criterion 3."""
        tmpl = self._product("D4")
        high = self._price(tmpl, 100.0)
        low = self._price(tmpl, 90.0)
        increase = self._increase(5.0)
        increase.action_preview()
        by_price = {line.supplierinfo_id: line for line in increase.line_ids}
        self.assertEqual(by_price[low].action, "raise")
        self.assertAlmostEqual(by_price[low].new_price, 94.5)
        self.assertEqual(by_price[high].action, "end")
        self.assertEqual(increase.count_raise, 1)
        self.assertEqual(increase.count_end, 1)
        self.assertFalse(high.date_end)
