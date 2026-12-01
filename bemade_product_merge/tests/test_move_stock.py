"""Use case: move stock recorded under the wrong product to the right one.

Acceptance criteria
-------------------
* The source loses the moved quantity and the target gains it, per location.
* The source's value leaves at its cost; an average-cost target blends that
  value in (6 @ 10 + 6 @ 20 -> 12 @ 15); the total stock value is unchanged.
* A standard-cost target keeps its standard price; the difference stays on the
  inventory adjustment account (journal entries checked).
* A FIFO source leaves at its FIFO value.
* Quantities convert between related units, and with an explicit factor when
  the units are unrelated (1 source unit = N target units).
* A partial quantity can be moved; more than available is refused.
* Refused: same product, lot/serial tracked products.
* Works from an archived source product.
* A bilingual note (French first) is logged on both products.
"""
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, tagged
from odoo.tools.misc import mute_logger

from .common import ProductMergeCommon


@tagged("post_install", "-at_install")
class TestMoveStock(ProductMergeCommon):

    def test_avco_to_avco_blends_cost(self):
        source = self._product("Wrong Seal", "TST-SRC-1", self.category_avco_auto, cost=10)
        target = self._product("Right Seal", "TST-TGT-1", self.category_avco_auto, cost=20)
        self._receive(source, 6, 10, self.shelf_a)
        self._receive(target, 6, 20, self.shelf_a)
        total_before = self._value(source) + self._value(target)
        self.assertAlmostEqual(total_before, 180.0)

        wizard = self._wizard(source, target)
        self.assertEqual(len(wizard.line_ids), 1)
        self.assertEqual(wizard.line_ids.quantity_to_move, 6)
        wizard.action_confirm()

        self.assertEqual(self._qty(source), 0)
        self.assertEqual(self._qty(target), 12)
        self.assertEqual(self._qty(target, self.shelf_a), 12)
        self.assertAlmostEqual(target.standard_price, 15.0)
        self.assertAlmostEqual(self._value(target), 180.0)
        self.assertAlmostEqual(self._value(source), 0.0)
        out_move = self.env["stock.move"].search([
            ("product_id", "=", source.id), ("is_inventory", "=", True)])
        in_move = self.env["stock.move"].search([
            ("product_id", "=", target.id), ("is_inventory", "=", True)])
        self.assertAlmostEqual(out_move.value, 60.0)
        self.assertAlmostEqual(in_move.value, 60.0)

    def test_journal_entries_balance_on_inventory_account(self):
        account_inventory = self._use_inventory_location_accounting()
        source = self._product("Wrong Seal", "TST-SRC-2", self.category_avco_auto, cost=10)
        target = self._product("Right Seal", "TST-TGT-2", self.category_avco_auto, cost=20)
        self._receive(source, 6, 10)
        self._receive(target, 6, 20)
        self._wizard(source, target).action_confirm()
        lines = self.env["account.move.line"].search([("account_id", "=", account_inventory.id)])
        self.assertTrue(lines)
        self.assertAlmostEqual(sum(lines.mapped("debit")), 60.0)
        self.assertAlmostEqual(sum(lines.mapped("credit")), 60.0)
        inventory_moves = self.env["stock.move"].search([
            ("product_id", "in", (source | target).ids), ("is_inventory", "=", True)])
        self.assertEqual(len(inventory_moves.account_move_id), 2)
        valuation = inventory_moves.account_move_id.line_ids.filtered(
            lambda l: l.account_id == self.account_stock_valuation)
        self.assertAlmostEqual(sum(valuation.filtered(lambda l: l.product_id == target).mapped("balance")), 60.0)
        self.assertAlmostEqual(sum(valuation.filtered(lambda l: l.product_id == source).mapped("balance")), -60.0)

    def test_standard_target_keeps_standard_price(self):
        account_inventory = self._use_inventory_location_accounting()
        source = self._product("Wrong Seal", "TST-SRC-3", self.category_avco_auto, cost=10)
        target = self._product("Right Seal", "TST-TGT-3", self.category_standard_auto, cost=20)
        self._receive(source, 6, 10)
        self._receive(target, 6, 20)
        self._wizard(source, target).action_confirm()
        self.assertAlmostEqual(target.standard_price, 20.0)
        self.assertEqual(self._qty(target), 12)
        self.assertAlmostEqual(self._value(target), 240.0)
        # 60 left the source at its cost, 120 entered the target at standard:
        # the 60 difference stays on the inventory adjustment account.
        lines = self.env["account.move.line"].search([("account_id", "=", account_inventory.id)])
        self.assertAlmostEqual(sum(lines.mapped("balance")), -60.0)

    def test_standard_source(self):
        source = self._product("Wrong Seal", "TST-SRC-4", self.category_standard_auto, cost=8)
        target = self._product("Right Seal", "TST-TGT-4", self.category_avco_auto, cost=20)
        self._receive(source, 5, 8)
        self._receive(target, 5, 20)
        self._wizard(source, target).action_confirm()
        self.assertAlmostEqual(target.standard_price, 14.0)
        self.assertAlmostEqual(self._value(target), 140.0)

    def test_fifo_source_and_target(self):
        source = self._product("Wrong Seal", "TST-SRC-5", self.category_fifo_auto, cost=10)
        target = self._product("Right Seal", "TST-TGT-5", self.category_fifo_auto, cost=30)
        self._receive(source, 2, 10)
        self._receive(source, 2, 20)
        self._receive(target, 4, 30)
        self._wizard(source, target).action_confirm()
        self.assertAlmostEqual(self._value(source), 0.0)
        self.assertAlmostEqual(self._value(target), 180.0)
        self.assertEqual(self._qty(target), 8)

    def test_partial_quantity_and_locations(self):
        source = self._product("Wrong Seal", "TST-SRC-6", self.category_avco_auto, cost=10)
        target = self._product("Right Seal", "TST-TGT-6", self.category_avco_auto, cost=10)
        self._receive(source, 4, 10, self.shelf_a)
        self._receive(source, 3, 10, self.shelf_b)
        wizard = self._wizard(source, target)
        self.assertEqual(len(wizard.line_ids), 2)
        line_a = wizard.line_ids.filtered(lambda l: l.location_id == self.shelf_a)
        line_b = wizard.line_ids.filtered(lambda l: l.location_id == self.shelf_b)
        line_a.quantity_to_move = 1
        line_b.quantity_to_move = 0
        wizard.action_confirm()
        self.assertEqual(self._qty(source, self.shelf_a), 3)
        self.assertEqual(self._qty(source, self.shelf_b), 3)
        self.assertEqual(self._qty(target, self.shelf_a), 1)
        self.assertEqual(self._qty(target, self.shelf_b), 0)

    def test_more_than_available_refused(self):
        source = self._product("Wrong Seal", "TST-SRC-7", self.category_avco_auto)
        target = self._product("Right Seal", "TST-TGT-7", self.category_avco_auto)
        self._receive(source, 2, 10)
        wizard = self._wizard(source, target)
        wizard.line_ids.quantity_to_move = 3
        with self.assertRaises(UserError):
            wizard.action_confirm()

    def test_related_uom_conversion(self):
        source = self._product("Seal box", "TST-SRC-8", self.category_avco_auto, cost=120,
                               uom_id=self.uom_dozen.id)
        target = self._product("Seal", "TST-TGT-8", self.category_avco_auto, cost=10)
        self._receive(source, 2, 120)
        wizard = self._wizard(source, target)
        self.assertTrue(wizard.uom_related)
        wizard.action_confirm()
        self.assertEqual(self._qty(target), 24)
        self.assertAlmostEqual(target.standard_price, 10.0)
        self.assertAlmostEqual(self._value(target), 240.0)

    def test_unrelated_uom_uses_factor(self):
        source = self._product("Hose (pieces)", "TST-SRC-9", self.category_avco_auto, cost=30)
        target = self._product("Hose (feet)", "TST-TGT-9", self.category_avco_auto, cost=0,
                               uom_id=self.uom_ft.id)
        self._receive(source, 4, 30)
        wizard = self._wizard(source, target, uom_factor=10.0)
        self.assertFalse(wizard.uom_related)
        wizard.action_confirm()
        self.assertEqual(self._qty(target), 40)
        self.assertAlmostEqual(target.standard_price, 3.0)
        self.assertAlmostEqual(self._value(target), 120.0)

    def test_factor_must_be_positive(self):
        source = self._product("Hose (pieces)", "TST-SRC-10", self.category_avco_auto)
        target = self._product("Hose (feet)", "TST-TGT-10", self.category_avco_auto,
                               uom_id=self.uom_ft.id)
        self._receive(source, 1, 10)
        with self.assertRaises(ValidationError):
            self._wizard(source, target, uom_factor=0.0)

    def test_same_product_refused(self):
        source = self._product("Wrong Seal", "TST-SRC-11", self.category_avco_auto)
        self._receive(source, 1, 10)
        with self.assertRaises(ValidationError):
            self._wizard(source, source)

    def test_tracked_product_refused(self):
        source = self._product("Lot Seal", "TST-SRC-12", self.category_avco_auto, tracking="lot")
        target = self._product("Right Seal", "TST-TGT-12", self.category_avco_auto)
        with self.assertRaises(ValidationError):
            self._wizard(source, target)

    def test_archived_source(self):
        """A leftover on an archived duplicate (Data Cleaning merge) can be moved."""
        source = self._product("Old Seal", "TST-SRC-13", self.category_avco_auto, cost=54)
        target = self._product("Kept Seal", "TST-TGT-13", self.category_avco_auto, cost=0)
        self._receive(source, 1, 54, self.shelf_a)
        source.product_tmpl_id.active = False
        self.assertFalse(source.active)
        wizard = self._wizard(source, target)
        self.assertEqual(wizard.line_ids.quantity, 1)
        wizard.action_confirm()
        self.assertEqual(self._qty(source.with_context(active_test=False)), 0)
        self.assertEqual(self._qty(target, self.shelf_a), 1)
        self.assertAlmostEqual(self._value(target), 54.0)

    def test_chatter_note_bilingual(self):
        source = self._product("Wrong Seal", "TST-SRC-14", self.category_avco_auto)
        target = self._product("Right Seal", "TST-TGT-14", self.category_avco_auto)
        self._receive(source, 2, 10)
        self._wizard(source, target).action_confirm()
        for product in (source, target):
            body = product.product_tmpl_id.message_ids[:1].body
            self.assertIn("Stock déplacé", body)
            self.assertIn("Stock moved", body)
            self.assertLess(body.index("Stock déplacé"), body.index("Stock moved"))

    def test_form_opens_with_lines(self):
        source = self._product("Wrong Seal", "TST-SRC-15", self.category_avco_auto)
        target = self._product("Right Seal", "TST-TGT-15", self.category_avco_auto)
        self._receive(source, 2, 10)
        with Form(self.Wizard.with_context(
                active_model="product.template", active_id=source.product_tmpl_id.id)) as form:
            self.assertEqual(form.source_product_id, source)
            form.target_product_id = target
            self.assertEqual(len(form.line_ids), 1)
        form.record.action_confirm()
        self.assertEqual(self._qty(target), 2)

    @mute_logger("odoo.models.unlink")
    def test_reserved_quantity_not_moved(self):
        source = self._product("Wrong Seal", "TST-SRC-16", self.category_avco_auto)
        target = self._product("Right Seal", "TST-TGT-16", self.category_avco_auto)
        self._receive(source, 3, 10)
        delivery = self.env["stock.move"].create({
            "product_id": source.id, "product_uom_qty": 1,
            "location_id": self.stock_location.id,
            "location_dest_id": self.customer_location.id,
        })
        delivery._action_confirm()
        delivery._action_assign()
        wizard = self._wizard(source, target)
        self.assertEqual(wizard.line_ids.quantity_to_move, 2)
        wizard.line_ids.quantity_to_move = 3
        with self.assertRaises(UserError):
            wizard.action_confirm()
