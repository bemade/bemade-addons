# Copyright 2026 Bemade Inc. (https://www.bemade.org)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).
from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    donation_ids = fields.One2many("npo.donation", "partner_id", string="Donations")
    donation_count = fields.Integer(compute="_compute_donation_count", string="Donation Count")

    @api.depends("donation_ids")
    def _compute_donation_count(self):
        counts = dict(
            self.env["npo.donation"]._read_group([("partner_id", "in", self.ids)], ["partner_id"], ["__count"])
        )
        for partner in self:
            partner.donation_count = counts.get(partner, 0)

    def action_view_donations(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Donations"),
            "res_model": "npo.donation",
            "view_mode": "list,form",
            "domain": [("partner_id", "=", self.id)],
            "context": {"default_partner_id": self.id},
        }
