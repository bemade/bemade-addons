# Copyright 2026 Bemade Inc. (Marc Durepos <marc@bemade.org>, https://www.bemade.org)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""
Tests for the daily removal of the late reminders of orders that are no longer late.

Acceptance criteria, for sales and purchase orders unless stated otherwise:
1. With the setting off (the default), the daily run removes nothing.
2. With the setting on, it removes the open reminder of an order that isn't late:
   fully delivered or received, date pushed back, cancelled, only services left, or a
   purchase order marked "No Date Promised". A locked sales order can still be late.
3. The reminder is deleted, not marked done: no message is left in the chatter.
4. An order that is still late keeps its reminder, even when it is no longer past the
   notification threshold.
5. The other activities of the order stay, the date requests to vendors included.
6. An order that gets late again after a removal is reminded by the next daily run past
   the threshold, without waiting for the cooldown. The cooldown after a reminder marked
   done doesn't change.
7. The removal also runs when the late notifications of that side are off.
8. The setting is shared by both sides.
9. An order that can't be updated doesn't hold back the others.
"""

from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger

PARAM = "sale_purchase_late_notification.%s"
MIXIN_LOGGER = (
    "odoo.addons.sale_purchase_late_notification.models.base_late_notification"
)


class OutdatedRemindersCases:
    """Cases shared by both sides. Subclasses say how their orders are handled."""

    side = None
    cron_xmlid = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.partner = cls.env["res.partner"].create({"name": "Reminder Partner"})
        cls.product, cls.service = cls.env["product.product"].create(
            [
                {"name": "Reminder Product", "type": "consu"},
                {"name": "Reminder Fee", "type": "service"},
            ]
        )
        cls._set_param("remove_outdated_reminders", "True")
        cls._set_param(f"{cls.side}_enabled", "True")
        cls._set_param(f"{cls.side}_late_days_threshold", "5")
        cls._set_param(f"{cls.side}_renotify_cooldown_days", "7")

    @classmethod
    def _set_param(cls, key, value):
        cls.env["ir.config_parameter"].sudo().set_param(PARAM % key, value)

    def _run_daily_check(self):
        self.env.ref(self.cron_xmlid).method_direct_trigger()

    def _create_order(self, product=None, days_late=10):
        raise NotImplementedError

    def _set_days_late(self, order, days):
        raise NotImplementedError

    def _complete(self, order):
        raise NotImplementedError

    def _cancel(self, order):
        raise NotImplementedError

    def _create_reminded_order(self):
        order = self._create_order()
        self._run_daily_check()
        self.assertTrue(order._get_open_late_activities())
        return order

    def _assert_removed(self, order):
        self._run_daily_check()
        self.assertFalse(order._get_open_late_activities())
        self.assertFalse(order._get_activity_done_messages())

    def _assert_kept(self, order):
        reminder = order._get_open_late_activities()
        self._run_daily_check()
        self.assertTrue(reminder)
        self.assertEqual(order._get_open_late_activities(), reminder)

    def test_completed_order(self):
        order = self._create_reminded_order()
        self._complete(order)
        self._assert_removed(order)

    def test_date_pushed_back(self):
        order = self._create_reminded_order()
        self._set_days_late(order, -3)
        self._assert_removed(order)

    def test_cancelled_order(self):
        order = self._create_reminded_order()
        self._cancel(order)
        self._assert_removed(order)

    def test_old_reminder_of_service_only_order(self):
        """Earlier versions of the module reminded about services too."""
        order = self._create_order(product=self.service)
        order.activity_schedule(
            "mail.mail_activity_data_todo", summary=order._get_late_activity_summary()
        )
        self.assertTrue(order._get_open_late_activities())
        self._assert_removed(order)

    def test_still_late_order(self):
        order = self._create_reminded_order()
        self._assert_kept(order)

    def test_still_late_under_threshold(self):
        order = self._create_reminded_order()
        self._set_days_late(order, 1)
        self.assertFalse(order.is_past_threshold)
        self._assert_kept(order)

    def test_setting_off(self):
        self._set_param("remove_outdated_reminders", False)
        order = self._create_reminded_order()
        self._complete(order)
        self._assert_kept(order)

    def test_late_notifications_off(self):
        order = self._create_reminded_order()
        self._complete(order)
        late_order = self._create_order()
        self._set_param(f"{self.side}_enabled", False)
        self._assert_removed(order)
        self.assertFalse(late_order._get_open_late_activities())

    def test_other_activities_stay(self):
        order = self._create_reminded_order()
        summary = order._get_late_activity_summary()
        others = order.activity_schedule(
            "mail.mail_activity_data_todo", summary="Demander une date au fournisseur"
        ) | order.activity_schedule("mail.mail_activity_data_call", summary=summary)
        self._complete(order)
        self._assert_removed(order)
        self.assertEqual(order.activity_ids, others)

    def test_late_again_after_removal(self):
        order = self._create_reminded_order()
        self._set_days_late(order, -3)
        self._assert_removed(order)
        self._set_days_late(order, 1)
        self._run_daily_check()
        self.assertFalse(order._get_open_late_activities())
        self._set_days_late(order, 10)
        self._run_daily_check()
        self.assertEqual(len(order._get_open_late_activities()), 1)

    def test_late_again_after_done(self):
        """No reminder was removed here, so the cooldown still applies."""
        order = self._create_reminded_order()
        order._get_open_late_activities().action_done()
        self._set_days_late(order, -3)
        self._run_daily_check()
        self._set_days_late(order, 10)
        self._run_daily_check()
        self.assertFalse(order._get_open_late_activities())
        order._get_activity_done_messages().date -= timedelta(days=8)
        self._run_daily_check()
        self.assertEqual(len(order._get_open_late_activities()), 1)

    def test_one_failure_does_not_block_the_others(self):
        failing = self._create_reminded_order()
        order = self._create_reminded_order()
        self._complete(failing)
        self._complete(order)
        late_order = self._create_order()
        OrderClass = self.env.registry[order._name]
        remove = OrderClass._remove_late_activities

        def _remove_late_activities(records):
            if failing in records:
                raise ValueError("This order can't be updated")
            return remove(records)

        with (
            patch.object(OrderClass, "_remove_late_activities", _remove_late_activities),
            mute_logger(MIXIN_LOGGER),
        ):
            self._assert_removed(order)
        self.assertTrue(failing._get_open_late_activities())
        self.assertTrue(failing.late_notification_date)
        self.assertTrue(late_order._get_open_late_activities())


@tagged("post_install", "-at_install")
class TestSaleOutdatedReminders(OutdatedRemindersCases, TransactionCase):
    allow_inherited_tests_method = True
    side = "sale"
    cron_xmlid = "sale_purchase_late_notification.ir_cron_check_late_sale_orders"

    def _create_order(self, product=None, days_late=10):
        order = self.env["sale.order"].create(
            {
                "partner_id": self.partner.id,
                "client_order_ref": "reminder",
                "order_line": [
                    fields.Command.create({"product_id": (product or self.product).id})
                ],
            }
        )
        order.with_context(skip_tax_warning=True).action_confirm()
        self._set_days_late(order, days_late)
        return order

    def _set_days_late(self, order, days):
        order.order_line.expected_ship_date = fields.Date.today() - timedelta(days=days)

    def _complete(self, order):
        order.order_line.qty_delivered = order.order_line.product_uom_qty
        self.assertTrue(order.order_line.is_delivered)

    def _cancel(self, order):
        order._action_cancel()
        self.assertEqual(order.state, "cancel")

    def test_locked_order_is_still_late(self):
        order = self._create_reminded_order()
        order.action_lock()
        self._assert_kept(order)


@tagged("post_install", "-at_install")
class TestPurchaseOutdatedReminders(OutdatedRemindersCases, TransactionCase):
    allow_inherited_tests_method = True
    side = "purchase"
    cron_xmlid = "sale_purchase_late_notification.ir_cron_check_late_purchase_orders"

    def _create_order(self, product=None, days_late=10):
        product = product or self.product
        order = self.env["purchase.order"].create(
            {
                "partner_id": self.partner.id,
                "order_line": [
                    fields.Command.create(
                        {
                            "product_id": product.id,
                            "name": product.name,
                            "product_qty": 1,
                            "price_unit": 50,
                        }
                    )
                ],
            }
        )
        order.button_confirm()
        self._set_days_late(order, days_late)
        return order

    def _set_days_late(self, order, days):
        order.order_line.date_planned = fields.Datetime.now() - timedelta(days=days)

    def _complete(self, order):
        order.order_line.qty_received = order.order_line.product_qty
        self.assertTrue(order.order_line.is_received)

    def _cancel(self, order):
        order.button_cancel()
        self.assertEqual(order.state, "cancel")

    def test_no_date_promised(self):
        """The reminder goes, and the request for a date that replaces it stays."""
        self._set_param("purchase_date_request_mode", "activity")
        order = self._create_reminded_order()
        order.no_date_promised = True
        self._assert_removed(order)
        request = order._get_open_date_request_activities()
        self.assertEqual(len(request), 1)
        self._run_daily_check()
        self.assertEqual(order.activity_ids, request)
