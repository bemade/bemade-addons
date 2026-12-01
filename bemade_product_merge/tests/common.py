from odoo import Command
from odoo.tools import mute_logger  # noqa: F401  (re-exported for the tests)

from odoo.addons.stock_account.tests.common import TestStockValuationCommon


class ProductMergeCommon(TestStockValuationCommon):
    """Synthetic fixtures: invented part numbers only (public repository)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Wizard = cls.env["product.stock.move.wizard"]
        cls.shelf_a = cls.env["stock.location"].create({
            "name": "Shelf A", "location_id": cls.stock_location.id, "usage": "internal",
        })
        cls.shelf_b = cls.env["stock.location"].create({
            "name": "Shelf B", "location_id": cls.stock_location.id, "usage": "internal",
        })
        cls.uom_ft = cls.env["uom.uom"].create({"name": "Test foot", "relative_factor": 1.0})
        cls.uom_dozen = cls.env["uom.uom"].create({
            "name": "Test dozen", "relative_uom_id": cls.uom.id, "relative_factor": 12.0,
        })

    @classmethod
    def _product(cls, name, code, categ, cost=10.0, **vals):
        return cls.env["product.product"].create({
            **cls.product_common_vals,
            "name": name,
            "default_code": code,
            "categ_id": categ.id,
            "standard_price": cost,
            **vals,
        })

    def _receive(self, product, qty, unit_cost, location=None):
        return self._make_in_move(
            product, qty, unit_cost=unit_cost,
            location_dest_id=(location or self.stock_location).id,
            uom_id=product.uom_id.id,
        )

    def _wizard(self, source, target, merge=False, **vals):
        wizard = self.Wizard.with_context(
            active_model="product.product", active_id=source.id, active_ids=source.ids,
        ).create({"target_product_id": target.id, "merge": merge, **vals})
        return wizard

    def _qty(self, product, location=None):
        product.invalidate_recordset()
        if location:
            return product.with_context(location=location.id).qty_available
        return product.qty_available

    def _value(self, product):
        product.invalidate_recordset()
        return product.total_value

    def _create_so(self, product, qty=1, confirm=False):
        partner = self.env["res.partner"].create({"name": "Test Buyer"})
        order = self.env["sale.order"].create({
            "partner_id": partner.id,
            "order_line": [Command.create({
                "product_id": product.id, "product_uom_qty": qty,
                "price_unit": 42.0, "name": "Custom line text",
            })],
        })
        if confirm:
            order.action_confirm()
        return order

    def _create_po(self, product, qty=1, confirm=False):
        order = self.env["purchase.order"].create({
            "partner_id": self.vendor.id,
            "order_line": [Command.create({
                "product_id": product.id, "product_qty": qty, "price_unit": 7.0,
                "name": "Custom RFQ text",
            })],
        })
        if confirm:
            order.button_confirm()
        return order
