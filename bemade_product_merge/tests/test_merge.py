"""Use case: merge a duplicate product into the product that is kept.

Acceptance criteria
-------------------
* Merge is refused, with the documents listed, while the source has an open
  delivery or a confirmed purchase line not fully received.
* Draft quotation and RFQ lines move to the target; their price and
  description are kept.
* Vendor prices are copied to the target when it has none from that vendor;
  an existing vendor price on the target is left alone.
* Reordering rules and putaway rules move when the target has none for that
  location, otherwise the source's rule is deleted.
* The source's internal reference and its alternate part numbers become
  alternate part numbers of the target (description = source name).
* The source variant is archived, and its template when it was the only
  variant; a done stock move stays on the source.
* All the stock is moved: merge ignores a partial quantity, including through the
  dialog where the quantity column is read-only (#5609 review).
* An archived source (Data Cleaning leftover) can be merged: its stock and
  putaway rule follow the merge rules.
"""
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from .common import ProductMergeCommon


@tagged("post_install", "-at_install")
class TestMerge(ProductMergeCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.source = cls._product("Duplicate Gasket", "TST-DUP-1", cls.category_avco_auto, cost=10)
        cls.target = cls._product("Kept Gasket", "TST-KEEP-1", cls.category_avco_auto, cost=20)

    def setUp(self):
        super().setUp()
        self.env.invalidate_all()

    def test_blocked_by_open_delivery(self):
        self._receive(self.source, 2, 10)
        delivery = self.env["stock.move"].create({
            "product_id": self.source.id, "product_uom_qty": 1,
            "location_id": self.stock_location.id,
            "location_dest_id": self.customer_location.id,
        })
        delivery._action_confirm()
        wizard = self._wizard(self.source, self.target, merge=True)
        self.assertTrue(wizard.has_blocking)
        self.assertIn("stock.move", wizard.blocking_html)
        with self.assertRaises(UserError):
            wizard.action_confirm()
        self.assertTrue(self.source.active)
        self.assertEqual(self._qty(self.source), 2)

    def test_blocked_by_unreceived_purchase(self):
        order = self._create_po(self.source, qty=3, confirm=True)
        wizard = self._wizard(self.source, self.target, merge=True)
        self.assertTrue(wizard.has_blocking)
        self.assertIn(order.name, wizard.blocking_html)
        with self.assertRaises(UserError):
            wizard.action_confirm()

    def test_blocked_by_undelivered_sale(self):
        self._receive(self.source, 2, 10)
        order = self._create_so(self.source, qty=1, confirm=True)
        wizard = self._wizard(self.source, self.target, merge=True)
        self.assertIn(order.name, wizard.blocking_html)

    def test_repoints_draft_quote_and_rfq(self):
        quote = self._create_so(self.source, qty=2)
        rfq = self._create_po(self.source, qty=5)
        self._wizard(self.source, self.target, merge=True).action_confirm()
        self.assertEqual(quote.order_line.product_id, self.target)
        self.assertEqual(quote.order_line.price_unit, 42.0)
        self.assertEqual(quote.order_line.name, "Custom line text")
        self.assertEqual(quote.order_line.product_uom_qty, 2)
        self.assertEqual(rfq.order_line.product_id, self.target)
        self.assertEqual(rfq.order_line.price_unit, 7.0)
        self.assertEqual(rfq.order_line.name, "Custom RFQ text")

    def test_vendor_prices(self):
        other_vendor = self.env["res.partner"].create({"name": "Second Test Vendor"})
        Supplierinfo = self.env["product.supplierinfo"]
        Supplierinfo.create({"partner_id": self.vendor.id, "product_tmpl_id": self.source.product_tmpl_id.id,
                             "price": 9.0, "product_code": "VND-A"})
        Supplierinfo.create({"partner_id": other_vendor.id, "product_tmpl_id": self.source.product_tmpl_id.id,
                             "price": 8.0, "product_code": "VND-B"})
        Supplierinfo.create({"partner_id": other_vendor.id, "product_tmpl_id": self.target.product_tmpl_id.id,
                             "price": 11.0, "product_code": "VND-C"})
        self._wizard(self.source, self.target, merge=True).action_confirm()
        target_lines = self.target.product_tmpl_id.seller_ids
        self.assertEqual(len(target_lines), 2)
        copied = target_lines.filtered(lambda s: s.partner_id == self.vendor)
        self.assertEqual((copied.price, copied.product_code), (9.0, "VND-A"))
        kept = target_lines.filtered(lambda s: s.partner_id == other_vendor)
        self.assertEqual((kept.price, kept.product_code), (11.0, "VND-C"))

    def test_reordering_rules(self):
        Orderpoint = self.env["stock.warehouse.orderpoint"]
        rule_moved = Orderpoint.create({"product_id": self.source.id, "location_id": self.shelf_a.id,
                                        "product_min_qty": 1, "product_max_qty": 5})
        rule_dropped = Orderpoint.create({"product_id": self.source.id, "location_id": self.shelf_b.id,
                                          "product_min_qty": 2, "product_max_qty": 6})
        rule_target = Orderpoint.create({"product_id": self.target.id, "location_id": self.shelf_b.id,
                                         "product_min_qty": 3, "product_max_qty": 9})
        self._wizard(self.source, self.target, merge=True).action_confirm()
        self.assertEqual(rule_moved.product_id, self.target)
        self.assertFalse(rule_dropped.exists())
        self.assertEqual(rule_target.product_min_qty, 3)

    def test_putaway_rules(self):
        Putaway = self.env["stock.putaway.rule"]
        moved = Putaway.create({"product_id": self.source.id, "location_in_id": self.stock_location.id,
                                "location_out_id": self.shelf_a.id})
        dropped = Putaway.create({"product_id": self.source.id, "location_in_id": self.shelf_b.id,
                                  "location_out_id": self.shelf_b.id})
        Putaway.create({"product_id": self.target.id, "location_in_id": self.shelf_b.id,
                        "location_out_id": self.shelf_b.id})
        self._wizard(self.source, self.target, merge=True).action_confirm()
        self.assertEqual(moved.product_id, self.target)
        self.assertFalse(dropped.exists())

    def test_alternate_codes(self):
        AltCode = self.env["product.alt.code"]
        own = AltCode.create({"product_id": self.source.id, "code": "TST-ALT-9", "label": "Drawing"})
        self._wizard(self.source, self.target, merge=True).action_confirm()
        self.assertEqual(own.product_id, self.target)
        merged = self.target.alt_code_ids.filtered(lambda c: c.code == "TST-DUP-1")
        self.assertTrue(merged)
        self.assertEqual(merged.description, "Duplicate Gasket")
        found = self.env["product.product"].name_search("TST-DUP-1")
        self.assertEqual([r[0] for r in found], self.target.ids)

    def test_archives_source_and_keeps_history(self):
        self._receive(self.source, 3, 10)
        receipt = self.env["stock.move"].search([("product_id", "=", self.source.id), ("state", "=", "done")])
        self._wizard(self.source, self.target, merge=True).action_confirm()
        self.assertFalse(self.source.active)
        self.assertFalse(self.source.product_tmpl_id.active)
        self.assertEqual(receipt.product_id, self.source)
        self.assertEqual(self._qty(self.target), 3)

    def test_multi_variant_template_stays_active(self):
        attribute = self.env["product.attribute"].create({
            "name": "Test Size",
            "value_ids": [Command.create({"name": "S"}), Command.create({"name": "L"})],
        })
        template = self.env["product.template"].create({
            "name": "Sized Gasket", "is_storable": True, "categ_id": self.category_avco_auto.id,
            "attribute_line_ids": [Command.create({
                "attribute_id": attribute.id, "value_ids": [Command.set(attribute.value_ids.ids)]})],
        })
        small, large = template.product_variant_ids
        self._wizard(small, large, merge=True).action_confirm()
        self.assertFalse(small.active)
        self.assertTrue(template.active)
        self.assertTrue(large.active)

    def test_merge_moves_everything(self):
        """Merge ignores a partial quantity on the line: all the stock moves."""
        self._receive(self.source, 4, 10)
        wizard = self._wizard(self.source, self.target, merge=True)
        wizard.line_ids.quantity_to_move = 1
        wizard.action_confirm()
        self.assertEqual(self._qty(self.source), 0)
        self.assertEqual(self._qty(self.target), 4)

    def test_merge_through_the_form(self):
        """Regression (#5609 review): ticking Merge in the dialog made the quantity read-only
        and the web client saved it as 0, so the merge was refused. Form drops read-only
        values on save exactly like the web client."""
        self._receive(self.source, 3, 10)
        self.source.product_tmpl_id.active = False
        form = Form(self.Wizard.with_context(
            active_model="product.product", active_id=self.source.id, active_ids=self.source.ids))
        form.target_product_id = self.target
        form.merge = True
        with form.line_ids.edit(0) as line:
            self.assertEqual(line.quantity_to_move, 3)
        form.save().action_confirm()
        self.assertEqual(self._qty(self.source), 0)
        self.assertEqual(self._qty(self.target), 3)
        self.assertFalse(self.source.active)

    def test_archived_source_leftover(self):
        """Data Cleaning leftover: archived duplicate with stock and a putaway rule."""
        self._receive(self.source, 1, 54, self.shelf_a)
        self._receive(self.target, 1, 0.01, self.shelf_a)
        Putaway = self.env["stock.putaway.rule"]
        source_rule = Putaway.create({"product_id": self.source.id, "location_in_id": self.stock_location.id,
                                      "location_out_id": self.shelf_a.id})
        Putaway.create({"product_id": self.target.id, "location_in_id": self.stock_location.id,
                        "location_out_id": self.shelf_a.id})
        self.source.product_tmpl_id.active = False
        self._wizard(self.source, self.target, merge=True).action_confirm()
        self.assertFalse(source_rule.exists())
        self.assertEqual(self._qty(self.target, self.shelf_a), 2)
        self.assertAlmostEqual(self._value(self.target), 54.01)

    def test_merge_chatter(self):
        self._wizard(self.source, self.target, merge=True).action_confirm()
        body = self.target.product_tmpl_id.message_ids[:1].body
        self.assertIn("fusionné", body)
        self.assertIn("merged", body)
