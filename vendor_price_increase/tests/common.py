from datetime import date

from odoo.tests.common import TransactionCase


class IncreaseCase(TransactionCase):
    """A vendor with prices, and helpers to run an increase."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Info = cls.env["product.supplierinfo"]
        cls.Increase = cls.env["vendor.price.increase"]
        cls.vendor = cls.env["res.partner"].create(
            {"name": "VPI Vendor", "is_company": True}
        )
        cls.other_vendor = cls.env["res.partner"].create(
            {"name": "VPI Other Vendor", "is_company": True}
        )
        cls.categ = cls.env["product.category"].create({"name": "VPI Brand"})
        cls.subcateg = cls.env["product.category"].create(
            {"name": "VPI Sub", "parent_id": cls.categ.id}
        )
        cls.other_categ = cls.env["product.category"].create({"name": "VPI Other"})
        cls.usd = cls.env.ref("base.USD")
        cls.cad = cls.env.ref("base.CAD")
        cls.start = date(2027, 1, 1)
        cls.before = date(2026, 6, 1)

    @classmethod
    def _product(cls, code, categ=None):
        return cls.env["product.template"].create(
            {
                "name": "Product %s" % code,
                "default_code": code,
                "categ_id": (categ or cls.categ).id,
            }
        )

    @classmethod
    def _price(cls, tmpl, price, qty=1.0, start=None, end=False, **vals):
        values = {
            "partner_id": cls.vendor.id,
            "product_tmpl_id": tmpl.id,
            "min_qty": qty,
            "price": price,
            "date_start": cls.before if start is None else start,
            "date_end": end,
            "currency_id": cls.usd.id,
        }
        values.update(vals)
        return cls.Info.create(values)

    def _increase(self, percent=5.0, start=None, **vals):
        values = {
            "partner_id": self.vendor.id,
            "percent": percent,
            "date_start": start or self.start,
        }
        values.update(vals)
        return self.Increase.create(values)

    def _run(self, percent=5.0, start=None, **vals):
        increase = self._increase(percent, start, **vals)
        increase.action_preview()
        increase.action_confirm()
        return increase

    def _in_force(self, tmpl, when=None, partner=None):
        """The prices of the vendor and product in force on ``when``."""
        when = when or self.start
        return self.Info.search(
            [
                ("partner_id", "=", (partner or self.vendor).id),
                ("product_tmpl_id", "=", tmpl.id),
                "|",
                ("date_start", "=", False),
                ("date_start", "<=", when),
                "|",
                ("date_end", "=", False),
                ("date_end", ">=", when),
            ],
            order="min_qty, id",
        )
