"""Use case: only stock managers can move stock between products.

Acceptance criteria
-------------------
* A stock user (not manager) cannot create the wizard.
* A stock manager can.
"""
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from .common import ProductMergeCommon


@tagged("post_install", "-at_install")
class TestAccess(ProductMergeCommon):

    def test_stock_user_refused_manager_allowed(self):
        source = self._product("Wrong Seal", "TST-SRC-20", self.category_avco_auto)
        target = self._product("Right Seal", "TST-TGT-20", self.category_avco_auto)
        user = new_test_user(self.env, "tst_stock_user", groups="stock.group_stock_user",
                             company_id=self.company.id)
        manager = new_test_user(self.env, "tst_stock_manager", groups="stock.group_stock_manager",
                                company_id=self.company.id)
        with self.assertRaises(AccessError):
            self.Wizard.with_user(user).with_context(active_model="product.product", active_id=source.id).create(
                {"target_product_id": target.id})
        wizard = self.Wizard.with_user(manager).with_context(
            active_model="product.product", active_id=source.id).create({"target_product_id": target.id})
        self.assertEqual(wizard.source_product_id, source)
