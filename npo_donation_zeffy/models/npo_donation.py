# Copyright 2026 Bemade Inc. (https://www.bemade.org)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).
import hashlib

from odoo import api, fields, models


class NpoDonation(models.Model):
    _inherit = "npo.donation"

    _unique_zeffy_hash = models.Constraint(
        "unique(zeffy_hash)",
        "This Zeffy donation was already imported.",
    )
    _unique_zeffy_payment_part = models.Constraint(
        "unique(zeffy_payment_id, zeffy_part)",
        "This part of the Zeffy payment is already linked to a donation.",
    )

    source = fields.Selection(selection_add=[("zeffy", "Zeffy")], ondelete={"zeffy": "set default"})
    zeffy_payment_id = fields.Many2one(
        "zeffy.payment",
        string="Zeffy Payment",
        index=True,
        copy=False,
        ondelete="set null",
    )
    zeffy_part = fields.Selection(
        [("whole", "Whole payment"), ("ticket", "Ticket part"), ("gift", "Gift part")],
        string="Part of the Zeffy Payment",
        copy=False,
        readonly=True,
        help="A Zeffy payment mixing a ticket and a receipt-eligible gift gives two "
        "donations, one per part.",
    )
    zeffy_hash = fields.Char(
        string="Zeffy Fingerprint",
        index=True,
        copy=False,
        help="Deduplication fingerprint computed from the email, date, time, total "
        "amount and campaign of the Zeffy payment.",
    )
    payment_time = fields.Char(
        string="Zeffy Payment Time",
        help="Time of the payment as Zeffy gives it (e.g. 12:08), kept for the "
        "deduplication fingerprint.",
    )
    zeffy_payment_status = fields.Char(related="zeffy_payment_id.status", string="Zeffy Payment Status")
    zeffy_receipt_url = fields.Char(related="zeffy_payment_id.receipt_url", string="Zeffy Tax Receipt")
    zeffy_is_recurring = fields.Boolean(related="zeffy_payment_id.is_recurring", string="Monthly Giving")
    zeffy_refund_status = fields.Selection(related="zeffy_payment_id.refund_status", string="Refund")
    zeffy_deleted = fields.Boolean(related="zeffy_payment_id.zeffy_deleted", string="Deleted in Zeffy")

    @api.model
    def _zeffy_hash(self, email, date, time, amount, campaign_name):
        """Fingerprint of a Zeffy payment, the same from the .xlsx export and
        from the API, so neither path duplicates the other."""
        raw = "|".join(
            [
                (email or "").strip().lower(),
                date.isoformat() if date else "",
                (time or "").strip(),
                f"{amount:.2f}" if amount is not None else "",
                (campaign_name or "").strip().lower(),
            ]
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()
