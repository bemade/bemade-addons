"""Use case: the part number description reaches the invoice.

Acceptance criteria
-------------------
- The invoice line values prepared from a confirmed order line that carries a
  part number contain the ``[CODE] description`` line description (core may
  put the product's name on a line above it). The values are checked rather
  than a posted invoice so the test does not depend on the accounting setup
  of the database it runs on.
"""
from odoo.fields import Command
from odoo.tests import tagged

from .common import AltCodeCommon


@tagged("post_install", "-at_install")
class TestInvoiceDescription(AltCodeCommon):

    def test_invoice_line_description(self):
        # A service keeps the test independent of warehouse routes.
        service = self.env["product.product"].create({
            "name": "Test Fitting Service",
            "type": "service",
            "invoice_policy": "order",
            "list_price": 20.0,
        })
        code = self.AltCode.create({
            "product_id": service.id,
            "code": "ALT-5005",
            "description": "Fitting for origin A housing",
        })
        order = self.env["sale.order"].create({
            "partner_id": self.partner.id,
            # Some installations require a customer reference to confirm.
            "client_order_ref": "TEST-REF-1",
            "order_line": [Command.create({"alt_code_id": code.id, "product_uom_qty": 2})],
        })
        order.action_confirm()
        vals = order.order_line._prepare_invoice_line()
        self.assertEqual(vals["product_id"], service.id)
        self.assertIn("[ALT-5005] Fitting for origin A housing", vals["name"])
