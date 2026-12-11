# Copyright 2026 Bemade Inc. (Marc Durepos <marc@bemade.org>, https://www.bemade.org)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""
Tests for the product-type guard on purchase.order.line.is_late.

Service lines on a purchase order (delivery fees, surcharges, processing fees) are
never received through a picking: their received quantity is manual and usually
stays at 0. Without a guard they keep the whole PO "late" forever and the cron
keeps creating late-order activities for it. This mirrors the guard already on
sale.order.line.

Acceptance criteria:
1. A service-type PO line that is not received, on a confirmed PO, with a
   date_planned in the past is is_late == False.
2. A consu PO line, not received, confirmed, with a date_planned in the past is
   still is_late == True (the guard does not over-suppress).
3. Search/compute parity: search([('is_late','=',True)]) returns the consu line and
   excludes the service line, and the reverse for ('is_late','=',False).
4. A confirmed PO whose only overdue, unreceived line is a service is not late, and
   the cron creates no late activity for it.
5. A PO with an overdue consu line is late even when it also has a service line.
"""
from datetime import timedelta

from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPurchaseIsLateServiceFilter(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))

        cls.vendor = cls.env["res.partner"].create(
            {"name": "Test Vendor Service Filter"}
        )
        cls.product_consu = cls.env["product.product"].create(
            {"name": "Test PO Consu Product", "type": "consu"}
        )
        cls.product_service = cls.env["product.product"].create(
            {"name": "Test PO Service Fee", "type": "service"}
        )
        cls.user = cls.env["res.users"].create(
            {
                "name": "Test PO Service Filter User",
                "login": "test_po_service_filter_user",
                "email": "test_po_service_filter@example.com",
            }
        )
        icp = cls.env["ir.config_parameter"].sudo()
        icp.set_param("sale_purchase_late_notification.purchase_enabled", "True")
        icp.set_param(
            "sale_purchase_late_notification.purchase_late_days_threshold", "5"
        )
        icp.set_param(
            "sale_purchase_late_notification.purchase_default_user_id",
            str(cls.user.id),
        )

    def _create_confirmed_po(self, lines):
        """Create and confirm a PO from a list of (product, date_planned) tuples."""
        order = self.env["purchase.order"].create(
            {
                "partner_id": self.vendor.id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "name": product.name,
                            "product_qty": 1,
                            "price_unit": 50,
                            "date_planned": date_planned,
                        },
                    )
                    for product, date_planned in lines
                ],
            }
        )
        order.button_confirm()
        return order

    def test_service_line_not_late_when_overdue(self):
        """Criterion 1: an overdue, unreceived service line is not late."""
        past = fields.Datetime.now() - timedelta(days=10)
        order = self._create_confirmed_po([(self.product_service, past)])
        self.assertFalse(
            order.order_line.is_late,
            "An overdue service PO line must not be flagged as late.",
        )

    def test_consu_line_is_late_when_overdue(self):
        """Criterion 2: an overdue, unreceived consu line is still late."""
        past = fields.Datetime.now() - timedelta(days=10)
        order = self._create_confirmed_po([(self.product_consu, past)])
        self.assertTrue(
            order.order_line.is_late,
            "An overdue consu PO line must still be flagged as late.",
        )

    def test_search_compute_parity(self):
        """Criterion 3: the search method agrees with the compute."""
        past = fields.Datetime.now() - timedelta(days=10)
        consu_line = self._create_confirmed_po([(self.product_consu, past)]).order_line
        service_line = self._create_confirmed_po(
            [(self.product_service, past)]
        ).order_line
        lines = consu_line | service_line

        late = self.env["purchase.order.line"].search(
            [("id", "in", lines.ids), ("is_late", "=", True)]
        )
        not_late = self.env["purchase.order.line"].search(
            [("id", "in", lines.ids), ("is_late", "=", False)]
        )
        self.assertEqual(late, consu_line)
        self.assertEqual(not_late, service_line)
        for line in lines:
            self.assertEqual(line.is_late, line in late)

    def test_service_only_po_not_late_and_no_activity(self):
        """Criterion 4: a PO late only because of a service line gets no activity."""
        past = fields.Datetime.now() - timedelta(days=10)
        order = self._create_confirmed_po([(self.product_service, past)])
        self.assertFalse(order.is_late, "A service-only overdue PO must not be late.")
        self.assertNotIn(
            order,
            self.env["purchase.order"].search([("is_late", "=", True)]),
            "PO search on is_late must exclude a service-only overdue PO.",
        )

        self.env["purchase.order"]._cron_create_late_activities()

        self.assertFalse(
            order.activity_ids,
            "The cron must not create a late activity for a service-only PO.",
        )
        self.assertFalse(order.late_notification_date)

    def test_consu_line_makes_mixed_po_late(self):
        """Criterion 5: an overdue consu line makes the PO late despite a service line."""
        past = fields.Datetime.now() - timedelta(days=10)
        order = self._create_confirmed_po(
            [(self.product_service, past), (self.product_consu, past)]
        )
        self.assertTrue(order.is_late)
        self.assertIn(
            order, self.env["purchase.order"].search([("is_late", "=", True)])
        )
