"""Target margin on vendor-price pricelist rules.

Acceptance criteria:

A1. Typing a target margin of 38 % on a vendor-price rule writes a discount of
    -61.29, and the margin reads back 38.00 (kept as typed).
A2. A rule whose discount is -61.29 (as existing rules are) shows a margin of
    38.00, without anyone typing it.
A3. A vendor price of 100 with a 38 % target margin prices the product at
    161.29: the module changes no price formula, only how the discount is typed.
A4. A margin of 100 % or more is refused.
A5. A negative margin (selling under the vendor price) is a positive discount:
    -10 % gives 9.09.
A6. In the rule form, typing the margin updates the discount, and typing the
    discount updates the margin, before saving.
A7. Rules on other bases keep their discount, markup and prices.
"""

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import Form, tagged
from odoo.tools.misc import mute_logger

from odoo.addons.base.tests.common import BaseCommon


@tagged("post_install", "-at_install")
class TestTargetMargin(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendor = cls.env["res.partner"].create({"name": "Vendor"})
        cls.product = cls.env["product.product"].create(
            {
                "name": "Vendor-priced product",
                "list_price": 1000.0,
                "standard_price": 80.0,
                "seller_ids": [
                    Command.create(
                        {"partner_id": cls.vendor.id, "min_qty": 1, "price": 100.0}
                    )
                ],
            }
        )
        cls.pricelist = cls.env["product.pricelist"].create(
            {"name": "Vendor-price pricelist"}
        )

    def _rule(self, **vals):
        return self.env["product.pricelist.item"].create(
            {
                "pricelist_id": self.pricelist.id,
                "applied_on": "3_global",
                "compute_price": "formula",
                "base": "supplierinfo",
                **vals,
            }
        )

    def _price(self):
        return self.pricelist._get_product_price(self.product, 1.0)

    def test_a1_margin_writes_discount(self):
        rule = self._rule(price_target_margin=38.0)
        self.assertAlmostEqual(rule.price_discount, -61.29, places=2)
        self.assertEqual(rule.price_target_margin, 38.0)
        rule.price_target_margin = 38.5
        self.assertAlmostEqual(rule.price_discount, -62.6, places=2)
        self.assertEqual(rule.price_target_margin, 38.5)

    def test_a2_discount_shows_margin(self):
        rule = self._rule(price_discount=-61.29)
        self.assertAlmostEqual(rule.price_target_margin, 38.0, places=2)
        rule.price_discount = -100.0
        self.assertAlmostEqual(rule.price_target_margin, 50.0, places=2)

    def test_a3_price_from_margin(self):
        self._rule(price_target_margin=38.0)
        self.assertAlmostEqual(self._price(), 161.29, places=2)

    def test_a4_margin_of_100_or_more_refused(self):
        rule = self._rule(price_target_margin=38.0)
        for margin in (100.0, 120.0):
            with self.subTest(margin=margin), mute_logger("odoo.sql_db"):
                with self.assertRaises(ValidationError):
                    rule.price_target_margin = margin
        self.assertEqual(rule.price_target_margin, 38.0)

    def test_a4_form_warns_as_soon_as_typed(self):
        """The rule dialog warns at once, before the pricelist is saved."""
        rule = self.env["product.pricelist.item"].new(
            {"base": "supplierinfo", "price_target_margin": 100.0}
        )
        result = rule._onchange_price_target_margin()
        self.assertIn("100", result["warning"]["message"])
        rule.price_target_margin = 38.0
        self.assertFalse(rule._onchange_price_target_margin())

    def test_a5_negative_margin_is_a_discount(self):
        rule = self._rule(price_target_margin=-10.0)
        self.assertAlmostEqual(rule.price_discount, 9.09, places=2)
        self.assertAlmostEqual(self._price(), 90.91, places=2)
        # -50 % gives a discount of 33.33, which reads back as -49.99: the
        # margin is kept as typed.
        rule.price_target_margin = -50.0
        self.assertAlmostEqual(rule.price_discount, 33.33, places=2)
        self.assertEqual(rule.price_target_margin, -50.0)

    def test_a5_discount_of_100_or_more_shows_no_margin(self):
        rule = self._rule(price_discount=100.0)
        self.assertEqual(rule.price_target_margin, 0.0)

    def test_a6_form_keeps_both_fields_in_sync(self):
        items = self.env["product.pricelist.item"].with_context(
            default_pricelist_id=self.pricelist.id
        )
        with Form(items) as form:
            form.compute_price = "formula"
            form.base = "supplierinfo"
            form.price_target_margin = 38.0
            self.assertAlmostEqual(form.price_discount, -61.29, places=2)
            form.price_discount = -100.0
            self.assertAlmostEqual(form.price_target_margin, 50.0, places=2)
            form.price_target_margin = 38.0
        rule = form.record
        self.assertEqual(rule.price_target_margin, 38.0)
        self.assertAlmostEqual(rule.price_discount, -61.29, places=2)

    def test_a7_other_bases_unchanged(self):
        cases = [
            # base, values written, expected price
            ("list_price", {"price_discount": 10.0}, 900.0),
            ("standard_price", {"price_markup": 25.0}, 100.0),
        ]
        for base, vals, expected in cases:
            with self.subTest(base=base):
                rule = self._rule(base=base, **vals)
                self.assertAlmostEqual(self._price(), expected, places=2)
                rule.unlink()
