from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    credit_hold_warn_only = fields.Boolean(
        string="Credit Hold: Warn Instead of Blocking",
        config_parameter="account_credit_hold.confirm_warn_only",
        help="Orders of a customer on credit hold can be confirmed, with a "
        "warning. Their deliveries cannot be validated until the hold is lifted "
        "or postponed.",
    )
    credit_hold_notify_customer = fields.Boolean(
        string="Email the Customer",
        config_parameter="account_credit_hold.notify_customer_on_confirm",
        help="When an order is confirmed for a customer on credit hold, email "
        "the order's contact that the order is confirmed and its delivery held.",
    )

    def set_values(self):
        Partner = self.env["res.partner"]
        was_warn_only = Partner._credit_hold_warn_only()
        res = super().set_values()
        if Partner._credit_hold_warn_only() != was_warn_only:
            # Applies at once to the open deliveries of customers on hold.
            self.env["stock.picking"]._credit_hold_refresh_state()
        return res

    def action_credit_hold_edit_template(self):
        template = self.env.ref(
            "account_credit_hold.mail_template_credit_hold_order_confirmed"
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": "mail.template",
            "res_id": template.id,
            "view_mode": "form",
            "target": "current",
        }
