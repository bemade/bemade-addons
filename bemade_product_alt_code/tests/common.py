from odoo.tests import TransactionCase


class AltCodeCommon(TransactionCase):
    """Synthetic fixtures shared by the alternate part number tests."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({"name": "Test Customer Alpha"})
        cls.product = cls.env["product.product"].create({
            "name": "Test Gasket",
            "default_code": "INT-001",
            "description_sale": "Generic test gasket",
            "list_price": 10.0,
            "type": "consu",
            "sale_ok": True,
        })
        cls.other_product = cls.env["product.product"].create({
            "name": "Test Washer",
            "default_code": "INT-002",
            "list_price": 5.0,
            "type": "consu",
            "sale_ok": True,
        })
        cls.AltCode = cls.env["product.alt.code"]
        cls.code_a = cls.AltCode.create({
            "product_id": cls.product.id,
            "code": "ALT-1001",
            "label": "Origin A",
            "description": "Gasket for origin A housing",
        })
        cls.code_b = cls.AltCode.create({
            "product_id": cls.product.id,
            "code": "ALT-2002",
            "label": "Origin B",
        })
