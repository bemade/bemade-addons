"""Warn mode: confirm orders of a customer on hold, hold their deliveries.

Acceptance criteria:
- With the "warn only" setting OFF (the default), nothing changes: confirming
  an order for a customer on hold raises the existing UserError, and that
  customer's deliveries can be validated.
- With it ON, the order confirms, the user gets a warning and the order a
  chatter note naming the hold.
- With it ON, every open outgoing delivery of a held customer (its delivery
  contacts included) cannot be validated, by anyone. It shows as Waiting,
  even one that was Ready, keeps its reservation, and is found by the
  "credit hold" filter. Receipts are not affected.
- The block lifts by itself when the hold is lifted (payment release) or
  postponed, and turning the setting on or off applies to open deliveries at
  once.
- With the customer email option also ON, confirming an order for a held
  customer emails the order's contact once, from an editable template.
"""
from datetime import date, timedelta
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import Form, common, tagged

WARN_PARAM = "account_credit_hold.confirm_warn_only"
NOTIFY_PARAM = "account_credit_hold.notify_customer_on_confirm"


@tagged("post_install", "-at_install")
class TestCreditHoldWarnMode(common.TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        Partner = cls.env["res.partner"]
        cls.customer = Partner.create(
            {"name": "Held Customer", "is_company": True, "email": "held@example.com"}
        )
        cls.ship_to = Partner.create(
            {"name": "Held Customer Warehouse", "parent_id": cls.customer.id, "type": "delivery"}
        )
        cls.other = Partner.create({"name": "Good Customer", "is_company": True})
        cls.product = cls.env["product.product"].create(
            {"name": "Widget", "type": "consu", "is_storable": True, "list_price": 10.0}
        )
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.warehouse.lot_stock_id, 100.0
        )
        cls.template = cls.env.ref("account_credit_hold.mail_template_credit_hold_order_confirmed")
        cls.comment = cls.env.ref("mail.mt_comment")

    # -- helpers -------------------------------------------------------------

    def _set(self, warn=None, notify=None):
        params = self.env["ir.config_parameter"].sudo()
        if warn is not None:
            params.set_param(WARN_PARAM, warn)
        if notify is not None:
            params.set_param(NOTIFY_PARAM, notify)

    def _order(self, partner=None, ship_to=None):
        partner = partner or self.customer
        return self.env["sale.order"].create(
            {
                "partner_id": partner.id,
                "partner_shipping_id": (ship_to or partner).id,
                "order_line": [(0, 0, {"product_id": self.product.id, "product_uom_qty": 2})],
            }
        )

    def _confirmed_picking(self, partner=None, ship_to=None):
        """A Ready delivery for a customer who is not held yet."""
        order = self._order(partner, ship_to)
        order.action_confirm()
        picking = order.picking_ids
        self.assertEqual(picking.state, "assigned")
        return picking

    def _hold(self, partner=None):
        (partner or self.customer).action_credit_hold()

    def _assert_blocked(self, picking, env=None):
        picking = picking.with_env(env) if env else picking
        with self.assertRaisesRegex(UserError, "credit hold"):
            picking.button_validate()
        self.assertNotEqual(picking.state, "done")

    def _validate(self, picking):
        picking.button_validate()
        self.assertEqual(picking.state, "done")

    def _notice_messages(self, order):
        return order.message_ids.filtered(
            lambda m: m.subtype_id == self.comment and order.partner_id in m.partner_ids
        )

    # -- setting OFF: default-inert -------------------------------------------

    def test_off_blocks_confirmation(self):
        self._hold()
        order = self._order()
        with self.assertRaisesRegex(UserError, "credit hold"):
            order.action_confirm()
        self.assertIn(order.state, ("draft", "sent"))

    def test_off_deliveries_unaffected(self):
        picking = self._confirmed_picking()
        self._hold()
        self.assertEqual(picking.state, "assigned")
        self.assertFalse(picking.credit_hold_blocked)
        self._validate(picking)

    # -- setting ON: confirmation warns ---------------------------------------

    def test_on_confirms_with_warning(self):
        self._set(warn=True)
        self._hold()
        order = self._order()
        users = type(self.env["res.users"])
        with patch.object(users, "_bus_send", autospec=True) as bus_send:
            order.action_confirm()
        self.assertEqual(order.state, "sale")
        notices = [c for c in bus_send.call_args_list if c.args[1] == "simple_notification"]
        self.assertEqual(len(notices), 1)
        self.assertEqual(notices[0].args[2]["type"], "warning")
        self.assertIn(self.customer.name, notices[0].args[2]["message"])
        self.assertTrue(
            any(self.customer.name in m.body and "credit hold" in m.body for m in order.message_ids)
        )

    def test_on_customer_not_held_confirms_silently(self):
        self._set(warn=True)
        order = self._order(self.other)
        users = type(self.env["res.users"])
        with patch.object(users, "_bus_send", autospec=True) as bus_send:
            order.action_confirm()
        self.assertFalse([c for c in bus_send.call_args_list if c.args[1] == "simple_notification"])
        self.assertEqual(order.picking_ids.state, "assigned")
        self.assertFalse(order.picking_ids.credit_hold_blocked)

    # -- setting ON: deliveries blocked ---------------------------------------

    def test_on_delivery_of_held_order_is_blocked(self):
        self._set(warn=True)
        self._hold()
        order = self._order()
        order.action_confirm()
        picking = order.picking_ids
        self.assertTrue(picking.credit_hold_blocked)
        self.assertEqual(picking.state, "confirmed")
        self._assert_blocked(picking)

    def test_ready_delivery_goes_waiting_and_keeps_reservation(self):
        self._set(warn=True)
        picking = self._confirmed_picking()
        reserved = picking.move_ids.quantity
        self._hold()
        self.assertEqual(picking.state, "confirmed")
        self.assertEqual(picking.move_ids.quantity, reserved)
        self.assertEqual(picking.move_ids.state, "assigned")
        self._assert_blocked(picking)

    def test_delivery_contact_of_held_company_is_blocked(self):
        self._set(warn=True)
        picking = self._confirmed_picking(ship_to=self.ship_to)
        self.assertEqual(picking.partner_id, self.ship_to)
        self._hold()
        self.assertEqual(picking.state, "confirmed")
        self._assert_blocked(picking)

    def test_no_override(self):
        self._set(warn=True)
        picking = self._confirmed_picking()
        self._hold()
        admin = self.env.ref("base.user_admin")
        for env in (self.env, self.env(user=admin), self.env(user=admin, su=True)):
            self._assert_blocked(picking, env)
        # Not through the backorder wizard either.
        picking.move_ids.quantity = 1
        with self.assertRaisesRegex(UserError, "credit hold"):
            picking.with_context(skip_backorder=True, picking_ids_not_to_backorder=picking.ids).button_validate()
        self.assertNotEqual(picking.state, "done")

    def test_filter(self):
        self._set(warn=True)
        held = self._confirmed_picking(ship_to=self.ship_to)
        done = self._confirmed_picking()
        self._validate(done)
        good = self._confirmed_picking(self.other)
        receipt_type = self.warehouse.in_type_id
        receipt = self.env["stock.picking"].create(
            {
                "partner_id": self.customer.id,
                "picking_type_id": receipt_type.id,
                "location_id": self.env.ref("stock.stock_location_customers").id,
                "location_dest_id": self.warehouse.lot_stock_id.id,
                "move_ids": [
                    (
                        0,
                        0,
                        {
                            "name": "return",
                            "product_id": self.product.id,
                            "product_uom_qty": 1,
                            "location_id": self.env.ref("stock.stock_location_customers").id,
                            "location_dest_id": self.warehouse.lot_stock_id.id,
                        },
                    )
                ],
            }
        )
        receipt.action_confirm()
        self._hold()
        Picking = self.env["stock.picking"]
        candidates = held | done | good | receipt
        blocked = Picking.search([("id", "in", candidates.ids), ("credit_hold_blocked", "=", True)])
        self.assertEqual(blocked, held)
        free = Picking.search([("id", "in", candidates.ids), ("credit_hold_blocked", "=", False)])
        self.assertEqual(free, done | good | receipt)
        self.assertFalse(receipt.credit_hold_blocked)
        self.assertNotEqual(receipt.state, "confirmed")

    # -- release ---------------------------------------------------------------

    def test_release_by_payment(self):
        self._set(warn=True)
        picking = self._confirmed_picking()
        self._hold()
        self.assertEqual(picking.state, "confirmed")
        # What the payment release check does once nothing is overdue.
        self.customer.action_lift_credit_hold()
        self.assertEqual(picking.state, "assigned")
        self.assertFalse(picking.credit_hold_blocked)
        self._validate(picking)

    def test_release_by_postponement(self):
        self._set(warn=True)
        picking = self._confirmed_picking(ship_to=self.ship_to)
        self._hold()
        self.customer.postpone_hold_until = date.today() + timedelta(days=7)
        self.assertEqual(picking.state, "assigned")
        self.assertFalse(picking.credit_hold_blocked)
        self._validate(picking)

    def test_postponement_ending_blocks_again(self):
        self._set(warn=True)
        picking = self._confirmed_picking()
        self._hold()
        self.customer.postpone_hold_until = date.today() + timedelta(days=7)
        self.assertEqual(picking.state, "assigned")
        # The daily cleanup clears the postponement once it has ended.
        self.customer.postpone_hold_until = date.today() - timedelta(days=1)
        self.env["res.partner"]._cleanup_expired_hold_postponements()
        self.assertEqual(picking.state, "confirmed")
        self._assert_blocked(picking)

    # -- toggling the setting --------------------------------------------------

    def _settings(self, warn):
        with Form(self.env["res.config.settings"]) as form:
            form.credit_hold_warn_only = warn
        form.save().execute()

    def test_toggle_setting_with_open_deliveries(self):
        picking = self._confirmed_picking()
        self._hold()
        self.assertEqual(picking.state, "assigned")
        self._settings(True)
        self.assertEqual(picking.state, "confirmed")
        self._assert_blocked(picking)
        self._settings(False)
        self.assertEqual(picking.state, "assigned")
        self._validate(picking)

    # -- customer email ----------------------------------------------------------

    def test_email_sent_once_per_order(self):
        self._set(warn=True, notify=True)
        self._hold()
        order = self._order()
        order.action_confirm()
        notices = self._notice_messages(order)
        self.assertEqual(len(notices), 1)
        self.assertIn(order.name, notices.subject)
        # Re-confirming the same order does not send it again.
        order._action_cancel()
        order.action_draft()
        order.action_confirm()
        self.assertEqual(self._notice_messages(order), notices)

    def test_email_off(self):
        self._set(warn=True, notify=False)
        self._hold()
        order = self._order()
        order.action_confirm()
        self.assertFalse(self._notice_messages(order))

    def test_email_not_for_customer_in_good_standing(self):
        self._set(warn=True, notify=True)
        order = self._order(self.other)
        order.action_confirm()
        self.assertFalse(self._notice_messages(order))

    def test_email_needs_warn_mode(self):
        self._set(warn=False, notify=True)
        self._hold()
        order = self._order()
        with self.assertRaises(UserError):
            order.action_confirm()
        self.assertFalse(self._notice_messages(order))

    def test_email_uses_edited_template(self):
        self._set(warn=True, notify=True)
        self._hold()
        self.template.body_html = "<p>Edited by an administrator</p>"
        order = self._order()
        order.action_confirm()
        self.assertIn("Edited by an administrator", self._notice_messages(order).body)
