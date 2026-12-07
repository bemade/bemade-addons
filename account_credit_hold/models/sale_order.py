from odoo import _, fields, models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = "sale.order"

    client_on_hold = fields.Boolean(
        string="Client on Hold",
        help="Whether or not a client has been put on hold due to unpaid invoices.",
        related="partner_id.on_hold",
    )
    credit_hold_notice_sent = fields.Boolean(
        copy=False,
        readonly=True,
        help="The customer was emailed that this order is confirmed but its "
        "delivery is on credit hold.",
    )

    def action_confirm(self):
        held = self.filtered("client_on_hold")
        if held and not self.env["res.partner"]._credit_hold_warn_only():
            raise UserError(
                _(
                    "This client is on credit hold. No new orders can be confirmed "
                    "until past-due invoices are paid or the accounting team postpones"
                    " the hold."
                )
            )
        res = super().action_confirm()
        if held:
            held._credit_hold_confirmed_on_hold()
        return res

    def _credit_hold_confirmed_on_hold(self):
        """Warn mode: tell the user, note it on the order, email the customer."""
        customers = self.partner_id.commercial_partner_id
        self.env.user._bus_send(
            "simple_notification",
            {
                "type": "warning",
                "title": _("Credit Hold"),
                "message": _(
                    "%(customers)s is on credit hold. The order is confirmed, but its "
                    "deliveries cannot be validated until the hold is lifted.",
                    customers=", ".join(customers.mapped("display_name")),
                ),
                "sticky": True,
            },
        )
        for order in self:
            order.message_post(
                body=_(
                    "Confirmed while %(customer)s is on credit hold: its deliveries "
                    "cannot be validated until the hold is lifted or postponed.",
                    customer=order.partner_id.commercial_partner_id.display_name,
                ),
                subtype_xmlid="mail.mt_note",
            )

        notify = self.env["res.partner"]._credit_hold_notify_customer()
        template = self.env.ref(
            "account_credit_hold.mail_template_credit_hold_order_confirmed",
            raise_if_not_found=False,
        )
        if not (notify and template):
            return
        for order in self.filtered(lambda o: not o.credit_hold_notice_sent):
            order.message_post_with_source(
                template,
                email_layout_xmlid="mail.mail_notification_light",
                subtype_xmlid="mail.mt_comment",
            )
            order.credit_hold_notice_sent = True
