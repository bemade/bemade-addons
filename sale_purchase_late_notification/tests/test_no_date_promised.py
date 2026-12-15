# Copyright 2026 Bemade Inc. (Marc Durepos <marc@bemade.org>, https://www.bemade.org)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""
Tests for purchase orders whose vendor promised no arrival date.

Acceptance criteria:
1. `no_date_promised` is off by default, isn't copied, and can be edited on the form
   of a confirmed PO.
2. The line-level `is_late` compute and search agree on flagged and unflagged POs,
   for every supported operator.
3. A flagged PO is neither late nor past the threshold, is left out of the "Late"
   search, and gets no late activity. Unflagging it makes it late again.
4. Flagging a PO changes neither its planned date nor an already open late activity.
5. No date is requested while the setting is at its default, on an unflagged PO, on a
   PO that isn't confirmed, or when only services are left to receive.
6. Activity mode: one open request at a time, for the configured user, independently
   of the late-notification switch. It is re-created only once the cooldown has
   elapsed since it was marked Done.
7. Late activities and date requests don't hold each other back.
8. Email mode: the vendor gets an email from the buyer with the portal link to update
   the dates. It is sent again only after the cooldown.
9. Email mode, vendor without an email address: the activity is scheduled instead.
10. Dates submitted by the vendor on the portal clear the flag; a manual change of
    the planned date doesn't.
11. A vendor who isn't logged in can submit dates with the link from the email, and
    can't without its access token.
"""

import json
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

from odoo import fields
from odoo.tests import Form, HttpCase, TransactionCase, tagged

PARAM = "sale_purchase_late_notification.purchase_%s"


class NoDatePromisedCommon(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.PurchaseOrder = cls.env["purchase.order"]
        cls.vendor = cls.env["res.partner"].create(
            {"name": "No Promise Vendor", "email": "vendor@example.com"}
        )
        cls.product = cls.env["product.product"].create(
            {"name": "No Promise Product", "type": "consu"}
        )
        cls.service = cls.env["product.product"].create(
            {"name": "No Promise Fee", "type": "service"}
        )
        cls.responsible = cls.env["res.users"].create(
            {
                "name": "Late PO Responsible",
                "login": "test_no_promise_responsible",
                "email": "responsible@example.com",
            }
        )
        cls.buyer = cls.env["res.users"].create(
            {
                "name": "PO Buyer",
                "login": "test_no_promise_buyer",
                "email": "buyer@example.com",
            }
        )
        cls._set_param("enabled", "True")
        cls._set_param("late_days_threshold", "5")
        cls._set_param("default_user_id", str(cls.responsible.id))
        cls._set_param("renotify_cooldown_days", "7")
        cls._set_param("date_request_mode", "none")

    @classmethod
    def _set_param(cls, suffix, value):
        cls.env["ir.config_parameter"].sudo().set_param(PARAM % suffix, value)

    @classmethod
    def _create_po(cls, flagged=True, confirm=True, days=-10, product=None, **vals):
        product = product or cls.product
        order = cls.PurchaseOrder.create(
            {
                "partner_id": cls.vendor.id,
                "user_id": cls.buyer.id,
                "no_date_promised": flagged,
                "order_line": [
                    fields.Command.create(
                        {
                            "product_id": product.id,
                            "name": product.name,
                            "product_qty": 1,
                            "price_unit": 50,
                            "date_planned": fields.Datetime.now()
                            + timedelta(days=days),
                        }
                    )
                ],
                **vals,
            }
        )
        if confirm:
            order.button_confirm()
        return order


@tagged("post_install", "-at_install")
class TestNoDatePromised(NoDatePromisedCommon):
    def _run_cron(self):
        self.PurchaseOrder._cron_create_late_activities()

    def _requests(self, order):
        return order.activity_ids.filtered(
            lambda activity: activity.summary == "Demander une date au fournisseur"
        )

    def _late_activities(self, order):
        return order.activity_ids - self._requests(order)

    def _request_emails(self, order):
        return order.message_ids.filtered(lambda msg: self.vendor in msg.partner_ids)

    def _backdate(self, order, days):
        """Move the past requests and activity closures of the PO back in time."""
        past = fields.Datetime.now() - timedelta(days=days)
        order.date_request_sent = past
        order.message_ids.filtered("mail_activity_type_id").write({"date": past})

    # -- Flag ---------------------------------------------------------------

    def test_flag_default_copy_and_form(self):
        """Criterion 1."""
        self.assertFalse(self.PurchaseOrder.new({}).no_date_promised)
        order = self._create_po(flagged=False)
        with Form(order) as form:
            form.no_date_promised = True
        self.assertTrue(order.no_date_promised)
        self.assertFalse(order.copy().no_date_promised)

    def test_line_search_agrees_with_compute(self):
        """Criterion 2."""
        lines = (
            self._create_po(flagged=False)
            | self._create_po(flagged=False, days=10)
            | self._create_po(flagged=True)
            | self._create_po(flagged=True, days=10)
        ).order_line
        late = lines.filtered("is_late")
        self.assertEqual(late, lines[0])
        for operator, value, expected in (
            ("=", True, late),
            ("=", False, lines - late),
            ("!=", True, lines - late),
            ("!=", False, late),
            ("in", [True], late),
            ("in", [False], lines - late),
            ("in", [True, False], lines),
            ("not in", [True], lines - late),
            ("not in", [False], late),
        ):
            with self.subTest(operator=operator, value=value):
                found = lines.search(
                    [("id", "in", lines.ids), ("is_late", operator, value)]
                )
                self.assertEqual(found, expected)

    def test_flagged_order_is_not_late(self):
        """Criterion 3."""
        order = self._create_po()
        late_domain = [("id", "=", order.id), ("is_late", "=", True)]
        self.assertFalse(order.is_late)
        self.assertFalse(order.is_past_threshold)
        self.assertFalse(self.PurchaseOrder.search(late_domain))
        self._run_cron()
        self.assertFalse(order.activity_ids)

        order.no_date_promised = False
        self.assertTrue(order.is_late)
        self.assertTrue(order.is_past_threshold)
        self.assertEqual(self.PurchaseOrder.search(late_domain), order)
        self._run_cron()
        self.assertEqual(len(self._late_activities(order)), 1)

    def test_flagging_keeps_date_and_open_late_activity(self):
        """Criterion 4."""
        order = self._create_po(flagged=False)
        self._run_cron()
        activity = order.activity_ids
        self.assertEqual(len(activity), 1)
        planned = order.order_line.date_planned

        order.no_date_promised = True

        self.assertEqual(order.order_line.date_planned, planned)
        self.assertEqual(order.date_planned, planned)
        self.assertEqual(order.activity_ids, activity)

    # -- Date requests --------------------------------------------------------

    def test_no_request_by_default(self):
        """Criterion 5: nothing is requested while the setting isn't set."""
        order = self._create_po()
        self.env["ir.config_parameter"].search(
            [("key", "=", PARAM % "date_request_mode")]
        ).unlink()
        self._run_cron()
        self.assertFalse(order.activity_ids)
        self.assertFalse(self._request_emails(order))
        self.assertFalse(order.date_request_sent)

    def test_orders_without_request(self):
        """Criterion 5: POs that aren't waiting for a date."""
        self._set_param("date_request_mode", "activity")
        unflagged = self._create_po(flagged=False, days=10)
        draft = self._create_po(confirm=False)
        service_only = self._create_po(product=self.service)
        received = self._create_po()
        received.order_line.qty_received = 1
        self._run_cron()
        for order in (unflagged, draft, service_only, received):
            self.assertFalse(self._requests(order))

    def test_request_activity_cadence(self):
        """Criterion 6."""
        self._set_param("date_request_mode", "activity")
        self._set_param("enabled", "False")
        order = self._create_po(days=10)

        self._run_cron()
        self._run_cron()
        request = self._requests(order)
        self.assertEqual(len(request), 1)
        self.assertEqual(request.user_id, self.responsible)
        self.assertEqual(
            request.date_deadline, fields.Date.today() + timedelta(days=1)
        )
        self.assertFalse(self._request_emails(order))

        self._backdate(order, days=30)
        self._run_cron()
        self.assertEqual(self._requests(order), request, "Never stack requests")

        request.action_done()
        self._run_cron()
        self.assertFalse(self._requests(order), "Cooldown runs from the closure")

        self._backdate(order, days=8)
        self._run_cron()
        self.assertEqual(len(self._requests(order)), 1)

    def test_done_request_does_not_delay_late_activity(self):
        """Criterion 7: a date request closed today isn't a late reminder."""
        self._set_param("date_request_mode", "activity")
        order = self._create_po(flagged=False)
        self._run_cron()
        self._late_activities(order).action_done()
        self._backdate(order, days=8)

        order.no_date_promised = True
        order.date_request_sent = False
        self._run_cron()
        self._requests(order).action_done()

        order.no_date_promised = False
        self._run_cron()
        self.assertEqual(len(self._late_activities(order)), 1)

    def test_done_late_activity_does_not_delay_request(self):
        """Criterion 7: a late reminder closed today isn't a date request."""
        self._set_param("date_request_mode", "activity")
        order = self._create_po()
        self._run_cron()
        self._requests(order).action_done()
        self._backdate(order, days=8)

        order.no_date_promised = False
        self._run_cron()
        self._late_activities(order).action_done()

        order.no_date_promised = True
        self._run_cron()
        self.assertEqual(len(self._requests(order)), 1)

    def test_request_email_cadence(self):
        """Criterion 8."""
        self._set_param("date_request_mode", "email")
        order = self._create_po()
        planned = order.date_planned

        self._run_cron()
        email = self._request_emails(order)
        self.assertEqual(len(email), 1)
        self.assertEqual(email.email_from, self.buyer.email_formatted)
        self.assertEqual(email.author_id, self.buyer.partner_id)
        self.assertIn(order.access_token, email.body)
        self.assertIn("update=True", email.body)
        self.assertFalse(order.activity_ids)
        self.assertTrue(order.date_request_sent)
        self.assertEqual(order.date_planned, planned)
        self.assertFalse(order.mail_reminder_confirmed)

        self._backdate(order, days=6)
        self._run_cron()
        self.assertEqual(len(self._request_emails(order)), 1)

        self._backdate(order, days=7)
        self._run_cron()
        self.assertEqual(len(self._request_emails(order)), 2)

    def test_request_email_without_buyer(self):
        """Criterion 8: the company sends the email when the PO has no buyer."""
        self._set_param("date_request_mode", "email")
        self.env.company.email = "company@example.com"
        order = self._create_po(user_id=False)
        self._run_cron()
        self.assertEqual(
            self._request_emails(order).email_from, self.env.company.email_formatted
        )

    def test_vendor_without_email_gets_activity(self):
        """Criterion 9."""
        self._set_param("date_request_mode", "email")
        self.vendor.email = False
        order = self._create_po()
        self._run_cron()
        self._run_cron()
        self.assertEqual(len(self._requests(order)), 1)
        self.assertFalse(self._request_emails(order))

    # -- Clearing -------------------------------------------------------------

    def test_vendor_dates_clear_the_flag(self):
        """Criterion 10: dates entered on the vendor portal."""
        order = self._create_po()
        past = fields.Datetime.now() - timedelta(days=8)
        order._update_date_planned_for_lines([(order.order_line, past)])
        self.assertFalse(order.no_date_promised)
        self.assertEqual(order.order_line.date_planned, past)
        self.assertTrue(order.is_late)

    def test_manual_date_keeps_the_flag(self):
        """Criterion 10: a date edited by the buyer."""
        order = self._create_po()
        order.date_planned = fields.Datetime.now() + timedelta(days=3)
        self.assertTrue(order.no_date_promised)


@tagged("post_install", "-at_install")
class TestVendorPortalDates(NoDatePromisedCommon, HttpCase):
    def _submit_date(self, order, query):
        """Send the request of the portal's date picker, without logging in."""
        response = self.url_open(
            f"/my/purchase/{order.id}/update{query}",
            data=json.dumps({"params": {str(order.order_line.id): "2040-05-17"}}),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(response.status_code, 200)
        order.invalidate_recordset()

    def test_public_vendor_submits_date(self):
        """Criterion 11."""
        order = self._create_po()
        planned = order.order_line.date_planned
        token = parse_qs(urlsplit(order.get_update_url()).query)["access_token"][0]

        for query in ("", "?access_token=wrong"):
            self._submit_date(order, query)
            self.assertTrue(order.no_date_promised)
            self.assertEqual(order.order_line.date_planned, planned)

        self._submit_date(order, f"?access_token={token}")
        self.assertFalse(order.no_date_promised)
        self.assertEqual(
            order.order_line.date_planned.date(), fields.Date.to_date("2040-05-17")
        )
