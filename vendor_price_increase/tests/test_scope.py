"""Use case: choose which prices the increase applies to.

Acceptance criteria
-------------------
1. Without a category, every price of the vendor in force at the start date is
   in the increase.
2. With categories, only products in those categories or their child
   categories are in it.
3. Only the chosen partner's prices change: prices recorded on one of its
   contacts, or on a company under it, are left alone.
4. Prices copied from a purchase agreement are never in the increase (only when
   the purchase agreement module is installed; skipped otherwise).
5. Prices of another company are not in the increase; prices with no company
   are.
6. Prices of archived products are raised like the others.
"""

from datetime import date

from odoo.fields import Command

from .common import IncreaseCase


class TestScope(IncreaseCase):
    def test_no_category_means_all_prices(self):
        """Criterion 1."""
        tmpl = self._product("S1")
        tmpl2 = self._product("S2", categ=self.other_categ)
        self._price(tmpl, 10.0)
        self._price(tmpl2, 20.0)
        self._run(10.0)
        self.assertAlmostEqual(self._in_force(tmpl).price, 11.0)
        self.assertAlmostEqual(self._in_force(tmpl2).price, 22.0)

    def test_categories_include_children(self):
        """Criterion 2."""
        in_categ = self._product("S3")
        in_child = self._product("S4", categ=self.subcateg)
        outside = self._product("S5", categ=self.other_categ)
        self._price(in_categ, 10.0)
        self._price(in_child, 20.0)
        kept = self._price(outside, 30.0)
        self._run(10.0, categ_ids=[Command.set(self.categ.ids)])
        self.assertAlmostEqual(self._in_force(in_categ).price, 11.0)
        self.assertAlmostEqual(self._in_force(in_child).price, 22.0)
        self.assertFalse(kept.date_end)
        self.assertEqual(self._in_force(outside), kept)

    def test_only_the_exact_partner(self):
        """Criterion 3."""
        contact = self.env["res.partner"].create(
            {"name": "VPI Contact", "parent_id": self.vendor.id}
        )
        subsidiary = self.env["res.partner"].create(
            {"name": "VPI Subsidiary", "is_company": True, "parent_id": self.vendor.id}
        )
        tmpl = self._product("S6")
        on_contact = self._price(tmpl, 10.0, partner_id=contact.id)
        on_subsidiary = self._price(tmpl, 11.0, partner_id=subsidiary.id)
        increase = self._run(10.0)
        self.assertFalse(on_contact.date_end)
        self.assertFalse(on_subsidiary.date_end)
        self.assertFalse(increase.line_ids)

    def test_purchase_agreement_prices_untouched(self):
        """Criterion 4."""
        if "purchase_requisition_line_id" not in self.Info._fields:
            self.skipTest("purchase_requisition is not installed")
        tmpl = self._product("S7")
        requisition = self.env["purchase.requisition"].create(
            {
                "vendor_id": self.vendor.id,
                "line_ids": [
                    Command.create(
                        {
                            "product_id": tmpl.product_variant_id.id,
                            "product_qty": 5.0,
                            "price_unit": 40.0,
                        }
                    )
                ],
            }
        )
        agreement = self._price(
            tmpl,
            40.0,
            purchase_requisition_line_id=requisition.line_ids.id,
        )
        increase = self._run(10.0)
        self.assertFalse(agreement.date_end)
        self.assertEqual(agreement.price, 40.0)
        self.assertFalse(increase.line_ids)

    def test_other_company_prices_untouched(self):
        """Criterion 5."""
        other_company = self.env["res.company"].create({"name": "VPI Other Co"})
        tmpl = self._product("S8")
        tmpl.company_id = False
        elsewhere = self._price(tmpl, 10.0, company_id=other_company.id)
        shared = self._price(tmpl, 20.0, qty=5.0, company_id=False)
        self._run(10.0)
        self.assertFalse(elsewhere.date_end)
        self.assertEqual(shared.date_end, date(2026, 12, 31))
        raised = self._in_force(tmpl).filtered(lambda p: p.min_qty == 5.0)
        self.assertAlmostEqual(raised.price, 22.0)
        self.assertFalse(raised.company_id)

    def test_archived_product_prices_raised(self):
        """Criterion 6."""
        tmpl = self._product("S9")
        self._price(tmpl, 10.0)
        tmpl.active = False
        self._run(10.0)
        self.assertAlmostEqual(self._in_force(tmpl).price, 11.0)
