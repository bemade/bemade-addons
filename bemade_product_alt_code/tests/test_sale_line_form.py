"""Use case: part number on a quote line, through the form (onchange path).

Acceptance criteria
-------------------
- On a new quote line, choosing a part number fills the product and the
  description ``[CODE] <code description>``.
- Changing the product afterwards clears the part number and gives the
  standard description.
- Clearing the part number gives the standard description back.
- The saved order keeps the part number, product and description.
"""
from odoo.tests import Form, tagged

from .common import AltCodeCommon


@tagged("post_install", "-at_install")
class TestSaleLineForm(AltCodeCommon):

    def test_form_choose_part_number(self):
        so_form = Form(self.env["sale.order"])
        so_form.partner_id = self.partner
        with so_form.order_line.new() as line:
            line.alt_code_id = self.code_a
            self.assertEqual(line.product_id, self.product)
            self.assertEqual(line.name, "[ALT-1001] Gasket for origin A housing")
        order = so_form.save()
        self.assertEqual(order.order_line.alt_code_id, self.code_a)
        self.assertEqual(order.order_line.product_id, self.product)
        self.assertEqual(order.order_line.name, "[ALT-1001] Gasket for origin A housing")

    def test_form_change_product_clears(self):
        so_form = Form(self.env["sale.order"])
        so_form.partner_id = self.partner
        with so_form.order_line.new() as line:
            line.alt_code_id = self.code_a
            line.product_id = self.other_product
            self.assertFalse(line.alt_code_id)
            self.assertEqual(line.name, self.other_product.get_product_multiline_description_sale())
        so_form.save()

    def test_form_clear_part_number(self):
        so_form = Form(self.env["sale.order"])
        so_form.partner_id = self.partner
        with so_form.order_line.new() as line:
            line.alt_code_id = self.code_b
            self.assertEqual(line.name, "[ALT-2002] Test Gasket\nGeneric test gasket")
            line.alt_code_id = self.AltCode
            self.assertEqual(line.product_id, self.product)
            self.assertEqual(line.name, self.product.get_product_multiline_description_sale())
        so_form.save()
