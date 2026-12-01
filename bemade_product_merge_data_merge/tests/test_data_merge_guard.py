"""Use case: Data Cleaning must not merge products that still have stock.

Acceptance criteria
-------------------
* A Data Cleaning merge of product variants is refused when a variant being
  merged away has stock on hand; the message (French, then English) points to
  « Move stock to another product ». Nothing is merged.
* Same for product templates, and for an open stock move.
* Products with no stock and nothing open still merge through Data Cleaning.
"""
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.bemade_product_merge.tests.common import ProductMergeCommon


@tagged("post_install", "-at_install")
class TestDataMergeGuard(ProductMergeCommon):

    def _group(self, model, master, other):
        res_model = self.env["ir.model"]._get(model)
        merge_model = self.env["data_merge.model"].create({"name": model, "res_model_id": res_model.id})
        return self.env["data_merge.group"].create({
            "model_id": merge_model.id,
            "res_model_id": res_model.id,
            "record_ids": [Command.create({"res_id": master.id, "is_master": True}),
                           Command.create({"res_id": other.id})],
        })

    def test_variant_with_stock_refused(self):
        kept = self._product("Kept Pump", "TST-K-1", self.category_avco_auto)
        dup = self._product("Duplicate Pump", "TST-D-1", self.category_avco_auto)
        self._receive(dup, 1, 54)
        group = self._group("product.product", kept, dup)
        with self.assertRaisesRegex(UserError, "Déplacer le stock vers un autre produit") as err:
            group.merge_records(group.record_ids.ids)
        self.assertIn("Move stock to another product", str(err.exception))
        self.assertTrue(dup.active)

    def test_template_with_open_move_refused(self):
        kept = self._product("Kept Pump", "TST-K-2", self.category_avco_auto)
        dup = self._product("Duplicate Pump", "TST-D-2", self.category_avco_auto)
        move = self.env["stock.move"].create({
            "product_id": dup.id, "product_uom_qty": 1,
            "location_id": self.supplier_location.id, "location_dest_id": self.stock_location.id,
        })
        move._action_confirm()
        group = self._group("product.template", kept.product_tmpl_id, dup.product_tmpl_id)
        with self.assertRaises(UserError):
            group.merge_records(group.record_ids.ids)

    def test_unstocked_products_still_merge(self):
        kept = self._product("Kept Pump", "TST-K-3", self.category_avco_auto)
        dup = self._product("Duplicate Pump", "TST-D-3", self.category_avco_auto)
        group = self._group("product.product", kept, dup)
        group.merge_records(group.record_ids.ids)
        self.assertFalse(dup.active)
