import logging
from datetime import timedelta

from markupsafe import escape

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class PurchaseOrder(models.Model):
    _name = "purchase.order"
    _inherit = ["purchase.order", "base.late.notification.mixin"]

    _late_config_prefix = "purchase"
    _late_activity_note = (
        "This purchase order is late. Please review and take appropriate action."
    )
    # Also identifies the date request activities, so it isn't translated.
    _date_request_activity_summary = "Demander une date au fournisseur"

    no_date_promised = fields.Boolean(
        copy=False,
        tracking=True,
        help="The vendor hasn't promised an arrival date. The expected arrival is only "
        "an estimate, so this order is never considered late. Depending on the "
        "Purchase settings, a date is requested until this box is unticked.",
    )
    date_request_sent = fields.Datetime(
        string="Last Date Request",
        copy=False,
        readonly=True,
        help="When an arrival date was last requested for this order.",
    )

    is_late = fields.Boolean(
        string="Late",
        compute="_compute_is_late",
        search="_search_is_late",
    )

    def _search_is_late(self, operator, value):
        return [("order_line.is_late", operator, value)]

    @api.depends("state", "order_line.is_late")
    def _compute_is_late(self):
        for order in self:
            order.is_late = (
                any(order.order_line.mapped("is_late")) and order.state == "purchase"
            )

    @api.depends(
        "late_days_threshold", "order_line.is_late", "order_line.date_planned"
    )
    def _compute_is_past_threshold(self):
        """Check if any late line of the purchase order is past the threshold.

        Only lines that are themselves late count: an old line that is already
        received, or a service line, must not make the order past threshold.
        """
        for order in self:
            threshold_date = fields.Date.today() - timedelta(
                days=order.late_days_threshold
            )
            order.is_past_threshold = any(
                line.is_late and line.date_planned.date() < threshold_date
                for line in order.order_line  # pyright: ignore[reportAttributeAccessIssue]
            )

    # -------------------------------------------------------------------------
    # Date requests (orders whose vendor promised no arrival date)
    # -------------------------------------------------------------------------

    @api.model
    def _get_date_request_mode(self):
        """Return how dates are requested: "none", "activity" or "email"."""
        return self._get_config_param("date_request_mode", "none")

    @api.model
    def _get_date_request_domain(self):
        """Confirmed orders still waiting for goods, with no promised date."""
        return [
            ("state", "=", "purchase"),
            ("no_date_promised", "=", True),
            (
                "order_line",
                "any",
                [
                    ("display_type", "=", False),
                    ("is_received", "=", False),
                    ("product_id.type", "!=", "service"),
                ],
            ),
        ]

    def _get_date_request_done_messages(self):
        """Return the "activity done" messages of the date request activities.

        A done activity only leaves its message behind, so it is recognized by the
        summary printed in the message body.
        """
        summary = str(escape(self._date_request_activity_summary))
        return self._get_activity_done_messages().filtered(
            lambda msg: summary in (msg.body or "")
        )

    def _get_late_activity_done_messages(self):
        return (
            super()._get_late_activity_done_messages()
            - self._get_date_request_done_messages()
        )

    def _get_open_date_request_activities(self):
        self.ensure_one()
        activity_type = self._get_activity_type()
        return self.activity_ids.filtered(
            lambda act: act.activity_type_id == activity_type
            and act.summary == self._date_request_activity_summary
        )

    def _is_date_request_cooldown_over(self, last_request):
        """Whether the re-notification cooldown has elapsed since a past request.

        Compares dates, so that a few seconds of difference between two daily cron
        runs don't push the next request back by a day.
        """
        if not last_request:
            return True
        elapsed = fields.Date.today() - last_request.date()
        return elapsed.days >= self._get_renotify_cooldown_days()

    def _request_date_by_activity(self):
        """Ask the responsible user to get a date from the vendor."""
        self.ensure_one()
        if self._get_open_date_request_activities():
            return
        done_dates = self._get_date_request_done_messages().mapped("date")
        last_request = max(
            filter(None, [self.date_request_sent, *done_dates]), default=False
        )
        if not self._is_date_request_cooldown_over(last_request):
            return
        user = self.env["res.users"].browse(self._get_late_activity_user_id())
        self.activity_schedule(
            activity_type_id=self._get_activity_type().id,
            summary=self._date_request_activity_summary,
            note=self.with_context(lang=user.lang).env._(
                "The vendor hasn't promised an arrival date for this order. Ask for "
                'one, then correct the expected arrival and untick "No Date Promised".'
            ),
            user_id=user.id,
            date_deadline=fields.Date.today() + timedelta(days=1),
        )
        self.date_request_sent = fields.Datetime.now()

    def _request_date_by_email(self):
        """Ask the vendor for a date, with a portal link to enter it."""
        self.ensure_one()
        if not self._is_date_request_cooldown_over(self.date_request_sent):
            return
        self.message_post_with_source(
            "sale_purchase_late_notification.email_template_purchase_date_request",
            email_layout_xmlid="mail.mail_notification_layout_with_responsible_signature",
            subtype_xmlid="mail.mt_comment",
        )
        self.date_request_sent = fields.Datetime.now()

    @api.model
    def _request_missing_dates(self):
        """Request a date for the orders that have no promised one.

        Orders whose vendor has no email address get an activity in email mode too.
        """
        mode = self._get_date_request_mode()
        if mode not in ("activity", "email"):
            return
        for order in self.search(self._get_date_request_domain()):
            try:
                with self.env.cr.savepoint():
                    if mode == "email" and order.partner_id.email:
                        order._request_date_by_email()
                    else:
                        order._request_date_by_activity()
            except Exception:
                # One order must not block the others, nor the late notifications.
                _logger.exception("Could not request a date for %s", order.name)

    def _update_date_planned_for_lines(self, updated_dates):
        """The vendor entered dates on the portal: they count as promised."""
        res = super()._update_date_planned_for_lines(updated_dates)
        self.filtered("no_date_promised").no_date_promised = False
        return res

    @api.model
    def _cron_create_late_activities(self):
        res = super()._cron_create_late_activities()
        self._request_missing_dates()
        return res
