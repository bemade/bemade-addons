# Copyright 2026 Bemade Inc. (Marc Durepos <marc@bemade.org>, https://www.bemade.org)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""
Tests that the late-days threshold is measured on the lines that are actually late.

is_past_threshold used to look at the date of every line on the order, including
lines that are not late at all (services, or lines already received/delivered). An
old non-late line therefore made an order "past threshold" as soon as any other
line slipped by a single day, so the reminder fired days before the configured
threshold.

Acceptance criteria (threshold = 5 days):
1. PO: a service line planned 30 days ago plus a consu line planned 2 days ago is
   not past threshold, and the cron creates no activity.
2. PO: a service line planned 30 days ago plus a consu line planned 10 days ago is
   past threshold, and the cron creates one activity.
3. SO: a service line expected 30 days ago plus a consu line expected 2 days ago is
   not past threshold.
4. SO: a service line expected 30 days ago plus a consu line expected 10 days ago is
   past threshold.
"""
from datetime import timedelta

from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPastThresholdLateLines(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))

        cls.partner = cls.env["res.partner"].create({"name": "Test Threshold Partner"})
        cls.product_consu = cls.env["product.product"].create(
            {"name": "Test Threshold Consu", "type": "consu"}
        )
        cls.product_service = cls.env["product.product"].create(
            {"name": "Test Threshold Service", "type": "service"}
        )
        cls.user = cls.env["res.users"].create(
            {
                "name": "Test Threshold User",
                "login": "test_threshold_late_lines_user",
                "email": "test_threshold@example.com",
            }
        )
        icp = cls.env["ir.config_parameter"].sudo()
        for prefix in ("sale", "purchase"):
            key = f"sale_purchase_late_notification.{prefix}"
            icp.set_param(f"{key}_enabled", "True")
            icp.set_param(f"{key}_late_days_threshold", "5")
            icp.set_param(f"{key}_default_user_id", str(cls.user.id))

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------

    def _create_po(self, service_days_ago, consu_days_ago):
        now = fields.Datetime.now()
        order = self.env["purchase.order"].create(
            {
                "partner_id": self.partner.id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "name": product.name,
                            "product_qty": 1,
                            "price_unit": 50,
                            "date_planned": now - timedelta(days=days),
                        },
                    )
                    for product, days in (
                        (self.product_service, service_days_ago),
                        (self.product_consu, consu_days_ago),
                    )
                ],
            }
        )
        order.button_confirm()
        return order

    def _create_so(self, service_days_ago, consu_days_ago):
        order = self.env["sale.order"].create(
            {
                "partner_id": self.partner.id,
                "client_order_ref": "test-threshold",
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "product_uom_qty": 1,
                            "price_unit": 50,
                        },
                    )
                    for product in (self.product_service, self.product_consu)
                ],
            }
        )
        order.with_context(skip_tax_warning=True).action_confirm()
        today = fields.Date.today()
        service_line = order.order_line.filtered(
            lambda line: line.product_id == self.product_service
        )
        consu_line = order.order_line - service_line
        service_line.expected_ship_date = today - timedelta(days=service_days_ago)
        consu_line.expected_ship_date = today - timedelta(days=consu_days_ago)
        return order

    # -------------------------------------------------------------------------
    # Purchase
    # -------------------------------------------------------------------------

    def test_po_old_service_line_does_not_trigger_threshold(self):
        """Criterion 1."""
        order = self._create_po(service_days_ago=30, consu_days_ago=2)
        self.assertTrue(order.is_late, "The consu line is late (2 days).")
        self.assertFalse(
            order.is_past_threshold,
            "Only the consu line is late, and only by 2 days: below threshold.",
        )
        self.env["purchase.order"]._cron_create_late_activities()
        self.assertFalse(order.activity_ids)

    def test_po_late_line_past_threshold(self):
        """Criterion 2."""
        order = self._create_po(service_days_ago=30, consu_days_ago=10)
        self.assertTrue(order.is_past_threshold)
        self.env["purchase.order"]._cron_create_late_activities()
        self.assertEqual(len(order.activity_ids), 1)

    # -------------------------------------------------------------------------
    # Sale
    # -------------------------------------------------------------------------

    def test_so_old_service_line_does_not_trigger_threshold(self):
        """Criterion 3."""
        order = self._create_so(service_days_ago=30, consu_days_ago=2)
        self.assertTrue(order.is_late, "The consu line is late (2 days).")
        self.assertFalse(
            order.is_past_threshold,
            "Only the consu line is late, and only by 2 days: below threshold.",
        )

    def test_so_late_line_past_threshold(self):
        """Criterion 4."""
        order = self._create_so(service_days_ago=30, consu_days_ago=10)
        self.assertTrue(order.is_past_threshold)
