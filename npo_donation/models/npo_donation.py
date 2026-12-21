# Copyright 2026 Bemade Inc. (https://www.bemade.org)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).
from odoo import api, fields, models


class NpoDonation(models.Model):
    _name = "npo.donation"
    _description = "Donation"
    _order = "donation_date desc, id desc"
    _check_company_auto = True

    name = fields.Char(compute="_compute_name", store=True)
    company_id = fields.Many2one(
        "res.company",
        string="Organization",
        required=True,
        index=True,
        default=lambda self: self.env.company,
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Donor",
        required=True,
        index=True,
        ondelete="restrict",
    )
    campaign_id = fields.Many2one("utm.campaign", string="Campaign")
    amount = fields.Monetary(required=True)
    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        required=True,
        default=lambda self: self.env.company.currency_id,
    )
    donation_date = fields.Date(string="Date", required=True, index=True)
    source = fields.Selection(
        [("manual", "Entered in Odoo")],
        required=True,
        default="manual",
        index=True,
        help="Where the donation was recorded first. Modules that bring donations "
        "in from another platform add their own source.",
    )
    kind = fields.Selection(
        [
            ("gift", "Receipt-eligible gift"),
            ("ticket", "Ticket"),
            ("ticket_gift", "Gift added to a ticket"),
        ],
        default="gift",
        index=True,
        help="A ticket's amount counts in the total collected but gives no tax "
        "receipt; a gift added to a ticket is the receipt-eligible part of a "
        "ticket purchase. Correct it by hand when the automatic choice is wrong.",
    )
    payment_method = fields.Char()
    # Same keys as the Zeffy API's tribute type.
    tribute_type = fields.Selection(
        [("in_memory_of", "In memory of"), ("in_honour_of", "In honour of")],
        string="Tribute",
    )
    tribute_name = fields.Char(string="Person honoured")
    notes = fields.Text()

    @api.depends("partner_id", "amount", "donation_date")
    def _compute_name(self):
        for donation in self:
            donation.name = (
                f"{donation.partner_id.name or ''} - {donation.amount or 0.0:.2f}"
                f" - {donation.donation_date or ''}"
            )
