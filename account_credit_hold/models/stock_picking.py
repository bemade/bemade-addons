from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.osv import expression


class StockPicking(models.Model):
    _inherit = "stock.picking"

    client_on_hold = fields.Boolean(
        string="Client on Hold",
        help="Whether or not a client has been put on hold due to unpaid invoices.",
        related="partner_id.on_hold",
    )
    credit_hold_blocked = fields.Boolean(
        string="Credit Hold",
        compute="_compute_credit_hold_blocked",
        search="_search_credit_hold_blocked",
        help="The customer is on credit hold: this delivery cannot be validated "
        "until the hold is lifted or postponed by the accounting team.",
    )

    # ------------------------------------------------------------------
    # Warn mode (setting "account_credit_hold.confirm_warn_only")
    #
    # Orders of a customer on hold can then be confirmed, so the hold moves to
    # the deliveries: every open outgoing delivery of the customer refuses to
    # be validated, and shows as Waiting even when its stock is reserved. The
    # reservation is kept, so lifting the hold makes it Ready again at once.
    # ------------------------------------------------------------------

    def _credit_hold_applies(self):
        """The outgoing pickings of ``self`` whose customer is held in warn mode."""
        if not self.env["res.partner"]._credit_hold_warn_only():
            return self.browse()
        return self.filtered(
            lambda p: p.picking_type_code == "outgoing" and p.partner_id.on_hold
        )

    @api.depends("state", "picking_type_code", "partner_id.on_hold")
    @api.depends_context("tz", "uid")
    def _compute_credit_hold_blocked(self):
        applies = self._credit_hold_applies()
        for picking in self:
            picking.credit_hold_blocked = picking in applies and picking.state not in (
                "done",
                "cancel",
            )

    def _search_credit_hold_blocked(self, operator, value):
        if operator not in ("=", "!=") or not isinstance(value, bool):
            raise NotImplementedError(
                _("Unsupported operator %r for credit hold search.") % operator
            )
        if self.env["res.partner"]._credit_hold_warn_only():
            domain = [
                ("picking_type_code", "=", "outgoing"),
                ("state", "not in", ("done", "cancel")),
                ("partner_id.on_hold", "=", True),
            ]
        else:
            domain = expression.FALSE_DOMAIN
        if value == (operator == "="):
            return domain
        return ["!"] + expression.normalize_domain(domain)

    @api.depends("partner_id")
    def _compute_state(self):
        res = super()._compute_state()
        for picking in self._credit_hold_applies():
            if picking.state == "assigned":
                picking.state = "confirmed"
        return res

    @api.model
    def _credit_hold_refresh_state(self, partners=None):
        """Recompute the state of open deliveries after a hold or setting change.

        ``partners`` limits it to the deliveries of their commercial entities;
        without it, every held customer's open deliveries are refreshed.
        """
        domain = [
            ("picking_type_code", "=", "outgoing"),
            ("state", "not in", ("draft", "done", "cancel")),
        ]
        if partners is None:
            domain.append(("partner_id.on_hold", "=", True))
        else:
            domain.append(
                ("partner_id.commercial_partner_id", "in", partners.commercial_partner_id.ids)
            )
        pickings = self.sudo().search(domain)
        if pickings:
            pickings.invalidate_recordset(["credit_hold_blocked"])
            self.env.add_to_compute(self._fields["state"], pickings)

    def button_validate(self):
        # Every validation path goes through here, the backorder and immediate
        # transfer wizards included. No group bypasses it, on purpose.
        blocked = self._credit_hold_applies().filtered(
            lambda p: p.state not in ("done", "cancel")
        )
        if blocked:
            raise UserError(
                _(
                    "The customer is on credit hold, so these deliveries cannot be "
                    "validated: %(pickings)s. They will be released automatically "
                    "once the overdue invoices are paid or the accounting team "
                    "postpones the hold.",
                    pickings=", ".join(blocked.mapped("name")),
                )
            )
        return super().button_validate()
