"""Use case: a merge never leaves a live reference that could bring the source back.

Acceptance criteria
-------------------
* Every stored many2one/many2many to product.product / product.template on a
  regular model is found by the scan.
* Repoint classes are moved to the target: pricelist rules, routes, optional
  products of another product, sale order template lines, storage capacities.
* A reference whose model/field the module does not know blocks the merge and
  is listed (never skipped silently).
* After a merge, the scan of the source returns history only.
* Non-field references (default values) are reported as warnings.
"""
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import ProductMergeCommon


@tagged("post_install", "-at_install")
class TestReferenceScan(ProductMergeCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.source = cls._product("Duplicate Valve", "TST-DUP-2", cls.category_avco_auto, cost=10)
        cls.target = cls._product("Kept Valve", "TST-KEEP-2", cls.category_avco_auto, cost=10)
        cls.Service = cls.env["product.merge.service"]

    def test_scan_finds_every_reference_field(self):
        fields = self.Service._product_reference_fields()
        names = {(f.model_name, f.name) for f in fields}
        for expected in [("stock.move", "product_id"), ("sale.order.line", "product_id"),
                         ("purchase.order.line", "product_id"), ("stock.route", "product_ids"),
                         ("product.pricelist.item", "product_tmpl_id"), ("product.alt.code", "product_id")]:
            self.assertIn(expected, names)
        self.assertFalse([f for f in fields if self.env[f.model_name]._transient])

    def test_repoint_classes(self):
        pricelist = self.env["product.pricelist"].create({"name": "Test List"})
        item_variant = self.env["product.pricelist.item"].create({
            "pricelist_id": pricelist.id, "applied_on": "0_product_variant",
            "product_id": self.source.id, "fixed_price": 5})
        item_template = self.env["product.pricelist.item"].create({
            "pricelist_id": pricelist.id, "applied_on": "1_product",
            "product_tmpl_id": self.source.product_tmpl_id.id, "fixed_price": 6})
        route = self.env["stock.route"].create({
            "name": "Test Route", "product_selectable": True,
            "product_ids": [Command.link(self.source.product_tmpl_id.id)]})
        other = self._product("Panel", "TST-PNL-1", self.category_avco_auto)
        other.product_tmpl_id.optional_product_ids = [Command.link(self.source.product_tmpl_id.id)]
        quote_template = self.env["sale.order.template"].create({
            "name": "Test Template",
            "sale_order_template_line_ids": [Command.create({"product_id": self.source.id})],
        }) if "sale.order.template" in self.env else False

        self._wizard(self.source, self.target, merge=True).action_confirm()

        self.assertEqual(item_variant.product_id, self.target)
        self.assertEqual(item_template.product_tmpl_id, self.target.product_tmpl_id)
        self.assertIn(self.target.product_tmpl_id, route.product_ids)
        self.assertNotIn(self.source.product_tmpl_id, route.product_ids)
        self.assertEqual(other.product_tmpl_id.optional_product_ids, self.target.product_tmpl_id)
        if quote_template:
            self.assertEqual(quote_template.sale_order_template_line_ids.product_id, self.target)

    def test_unclassified_reference_blocks(self):
        self.env["stock.putaway.rule"].create({
            "product_id": self.source.id, "location_in_id": self.stock_location.id,
            "location_out_id": self.shelf_a.id})
        policy = dict(self.Service._product_reference_policy())
        policy.pop("stock.putaway.rule")
        with patch.object(type(self.Service), "_product_reference_policy", lambda self: policy):
            wizard = self._wizard(self.source, self.target, merge=True)
            self.assertTrue(wizard.has_blocking)
            self.assertIn("stock.putaway.rule", wizard.blocking_html)
            with self.assertRaises(UserError):
                wizard.action_confirm()
        self.assertTrue(self.source.active)

    def test_only_history_after_merge(self):
        self._receive(self.source, 2, 10)
        self._create_so(self.source)
        self._create_po(self.source)
        self.env["stock.warehouse.orderpoint"].create({
            "product_id": self.source.id, "location_id": self.stock_location.id,
            "product_min_qty": 1, "product_max_qty": 2})
        self._wizard(self.source, self.target, merge=True).action_confirm()
        scan = self.Service._scan_references(self.source.with_context(active_test=False))
        self.assertTrue(scan)  # the done receipt, quants and inventory moves
        self.assertEqual({r["category"] for r in scan}, {"history"})

    def test_default_value_reported(self):
        self.env["ir.default"].set("sale.order.line", "product_id", self.source.id)
        wizard = self._wizard(self.source, self.target, merge=True)
        self.assertIn("sale.order.line", wizard.warning_html)
