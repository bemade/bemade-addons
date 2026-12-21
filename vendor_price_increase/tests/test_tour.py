from datetime import timedelta

from odoo import fields
from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestIncreaseTour(HttpCase):
    def test_increase_flow_tour(self):
        vendor = self.env["res.partner"].create(
            {"name": "VPI Tour Vendor", "is_company": True}
        )
        tmpl = self.env["product.template"].create({"name": "VPI Tour Product"})
        today = fields.Date.context_today(self.env.user)
        old = self.env["product.supplierinfo"].create(
            {
                "partner_id": vendor.id,
                "product_tmpl_id": tmpl.id,
                "price": 100.0,
                "date_start": today - timedelta(days=30),
            }
        )
        self.start_tour(
            "/odoo/action-vendor_price_increase.vendor_price_increase_action",
            "vendor_price_increase_flow",
            login="admin",
        )
        increase = self.env["vendor.price.increase"].search(
            [("partner_id", "=", vendor.id)]
        )
        self.assertEqual(increase.state, "done")
        self.assertEqual(old.date_end, increase.date_start - timedelta(days=1))
        new = increase.line_ids.new_supplierinfo_id
        self.assertAlmostEqual(new.price, 105.0)
        self.assertEqual(new.date_start, increase.date_start)
