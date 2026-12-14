# Copyright 2026 Bemade Inc.
# License LGPL-3 - See https://www.gnu.org/licenses/lgpl-3.0.html
"""Use case: a vendor-price rule never starts from an agreement's price.

ACCEPTANCE CRITERIA
1. A product with a regular vendor price and a lower price copied from a
   confirmed blanket order: a rule based on the vendor price starts from the
   regular price.
2. A product whose only vendor price is an agreement copy: the rule finds no
   vendor price, as for a product with none (the OCA module's $0).
3. Rules on other bases are unchanged by the agreement copy.
"""
from odoo import Command
from odoo.tests import tagged

from odoo.addons.base.tests.common import BaseCommon


@tagged("-at_install", "post_install")
class TestRuleIgnoresAgreements(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendor = cls.env["res.partner"].create({"name": "Agreement Vendor"})
        cls.product = cls.env["product.product"].create(
            {"name": "Agreement Product", "list_price": 500.0}
        )
        cls.pricelist = cls.env["product.pricelist"].create(
            {
                "name": "Vendor price + 50 %",
                "item_ids": [
                    Command.create(
                        {
                            "compute_price": "formula",
                            "base": "supplierinfo",
                            "price_discount": -50,
                            "applied_on": "3_global",
                        }
                    )
                ],
            }
        )

    def _agreement(self, price):
        agreement = self.env["purchase.requisition"].create(
            {
                "requisition_type": "blanket_order",
                "vendor_id": self.vendor.id,
                "currency_id": self.env.company.currency_id.id,
                "line_ids": [
                    Command.create(
                        {
                            "product_id": self.product.id,
                            "product_qty": 100.0,
                            "price_unit": price,
                        }
                    )
                ],
            }
        )
        agreement.action_confirm()
        # Odoo's own copy, the vendor price the rule must not read.
        self.assertTrue(agreement.line_ids.supplier_info_ids)
        return agreement

    def _price(self, pricelist=None):
        return (pricelist or self.pricelist)._get_product_price(self.product, 1.0)

    # 1
    def test_rule_starts_from_the_regular_price(self):
        self.env["product.supplierinfo"].create(
            {
                "partner_id": self.vendor.id,
                "product_tmpl_id": self.product.product_tmpl_id.id,
                "price": 100.0,
            }
        )
        self._agreement(60.0)
        self.assertAlmostEqual(self._price(), 150.0)

    # 2
    def test_agreement_only_gives_no_vendor_price(self):
        self._agreement(60.0)
        self.assertAlmostEqual(self._price(), 0.0)

    # 3
    def test_other_bases_unchanged(self):
        self._agreement(60.0)
        list_pricelist = self.env["product.pricelist"].create(
            {
                "name": "Sale price",
                "item_ids": [
                    Command.create(
                        {
                            "compute_price": "formula",
                            "base": "list_price",
                            "price_discount": 10,
                            "applied_on": "3_global",
                        }
                    )
                ],
            }
        )
        self.assertAlmostEqual(self._price(list_pricelist), 450.0)
