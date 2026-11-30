"""Use case: part number on a sale order line, through the API (create/write).

Acceptance criteria
-------------------
- Creating a line with only ``alt_code_id`` fills the product and the
  description ``[CODE] <code description>``.
- A part number without its own description gives ``[CODE] <product's
  own description>`` (product name and sales description, without the
  internal reference).
- Writing another part number of another product switches the product.
- Changing the product to a different one clears the part number and
  restores the standard description.
- Clearing the part number restores the standard description.
"""
from odoo.tests import tagged

from .common import AltCodeCommon


@tagged("post_install", "-at_install")
class TestSaleLineApi(AltCodeCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.order = cls.env["sale.order"].create({"partner_id": cls.partner.id})
        cls.std_name = cls.product.get_product_multiline_description_sale()

    def _line(self, **vals):
        return self.env["sale.order.line"].create({"order_id": self.order.id, **vals})

    def test_create_with_part_number(self):
        line = self._line(alt_code_id=self.code_a.id)
        self.assertEqual(line.product_id, self.product)
        self.assertEqual(line.name, "[ALT-1001] Gasket for origin A housing")

    def test_part_number_without_description(self):
        line = self._line(alt_code_id=self.code_b.id)
        self.assertEqual(line.name, "[ALT-2002] Test Gasket\nGeneric test gasket")

    def test_write_part_number_switches_product(self):
        other_code = self.AltCode.create({
            "product_id": self.other_product.id, "code": "ALT-9009", "description": "Washer for origin C",
        })
        line = self._line(alt_code_id=self.code_a.id)
        line.write({"alt_code_id": other_code.id})
        self.assertEqual(line.product_id, self.other_product)
        self.assertEqual(line.name, "[ALT-9009] Washer for origin C")

    def test_change_product_clears_part_number(self):
        line = self._line(alt_code_id=self.code_a.id)
        line.write({"product_id": self.other_product.id})
        self.assertFalse(line.alt_code_id)
        self.assertEqual(line.name, self.other_product.get_product_multiline_description_sale())

    def test_clear_part_number(self):
        line = self._line(alt_code_id=self.code_a.id)
        line.write({"alt_code_id": False})
        self.assertEqual(line.product_id, self.product)
        self.assertEqual(line.name, self.std_name)

    def test_plain_line_unchanged(self):
        line = self._line(product_id=self.product.id)
        self.assertFalse(line.alt_code_id)
        self.assertEqual(line.name, self.std_name)
