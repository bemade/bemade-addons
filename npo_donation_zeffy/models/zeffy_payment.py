# Copyright 2026 Bemade Inc. (https://www.bemade.org)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).
import pytz

from odoo import api, fields, models
from odoo.tools import float_compare, float_is_zero

# The Zeffy .xlsx export states its dates and times in this zone; the
# deduplication fingerprint is computed on them.
ZEFFY_EXPORT_TZ = pytz.timezone("America/Toronto")


class ZeffyPayment(models.Model):
    _inherit = "zeffy.payment"

    donation_ids = fields.One2many("npo.donation", "zeffy_payment_id", string="Donations")

    def _zeffy_payment_synced(self):
        res = super()._zeffy_payment_synced()
        for payment in self:
            payment._npo_sync_donation()
        return res

    def _npo_local_date_time(self):
        local = pytz.utc.localize(self.payment_date).astimezone(ZEFFY_EXPORT_TZ)
        return local.date(), local.strftime("%H:%M")

    def _npo_donation_parts(self):
        """The donations this payment gives, as (part, kind, amount).

        Only event payments carry a ticket. Zeffy's eligible amount tells the
        ticket from the receipt-eligible gift: none eligible is a ticket, all
        eligible is a gift, and a payment partly eligible is split into a
        ticket and a gift added to that ticket."""
        amount = self.amount
        eligible = self.eligible_amount or 0.0
        digits = self.currency_id.decimal_places if self.currency_id else 2
        if self.campaign_category != "event" or float_compare(eligible, amount, precision_digits=digits) >= 0:
            return [("whole", "gift", amount)]
        if float_is_zero(eligible, precision_digits=digits):
            return [("whole", "ticket", amount)]
        return [("ticket", "ticket", amount - eligible), ("gift", "ticket_gift", eligible)]

    def _npo_part_amounts(self):
        amounts = {"whole": self.amount}
        amounts.update({part: amount for part, _kind, amount in self._npo_donation_parts()})
        return amounts

    def _npo_donation_values(self):
        """What the payment sets on its donations, at creation and on every
        later synchronization: never the kind, which a user may correct."""
        date, time = self._npo_local_date_time()
        return {
            "source": "zeffy",
            "campaign_id": self.utm_campaign_id.id,
            "currency_id": self.currency_id.id,
            "donation_date": date,
            "payment_time": time,
            "payment_method": self.payment_method,
            **self._npo_tribute_values(),
        }

    def _npo_tribute_values(self):
        """The payment's tribute, when Zeffy has one. Without one nothing is
        returned, so a tribute entered by hand on the donation is kept."""
        types = dict(self.env["npo.donation"]._fields["tribute_type"].selection)
        if self.tribute_type not in types:
            return {}
        return {"tribute_type": self.tribute_type, "tribute_name": self.tribute_name}

    def _npo_hash(self):
        date, time = self._npo_local_date_time()
        return self.env["npo.donation"]._zeffy_hash(self.buyer_email, date, time, self.amount, self.description)

    def _npo_find_imported_donation(self, zeffy_hash):
        """The donation imported from an .xlsx export for this payment: same
        fingerprint, else the only unlinked Zeffy donation of the donor on that
        date for that amount (the export's minute can differ from the API's)."""
        Donation = self.env["npo.donation"]
        donation = Donation.search([("zeffy_hash", "=", zeffy_hash), ("zeffy_payment_id", "=", False)], limit=1)
        if donation:
            return donation
        date, _time = self._npo_local_date_time()
        candidates = Donation.search(
            [
                ("zeffy_payment_id", "=", False),
                ("source", "=", "zeffy"),
                ("partner_id", "=", self.partner_id.id),
                ("donation_date", "=", date),
            ]
        ).filtered(lambda d: float_compare(d.amount, self.amount, precision_digits=2) == 0)
        return candidates if len(candidates) == 1 else Donation

    def _npo_adopt(self, donation):
        """Link a donation imported from .xlsx. It is kept as imported, given
        what the export lacks, and, when it has no kind yet, classified like a
        new donation: a mixed payment splits it in two."""
        donation.write(
            {
                "zeffy_payment_id": self.id,
                "source": "zeffy",
                "payment_method": self.payment_method,
                **self._npo_tribute_values(),
            }
        )
        if donation.kind:
            donation.zeffy_part = "whole"
            return donation
        (part, kind, amount), *others = self._npo_donation_parts()
        donation.write({"zeffy_part": part, "kind": kind, **({"amount": amount} if others else {})})
        for part, kind, amount in others:
            donation |= donation.copy(
                {
                    "zeffy_payment_id": self.id,
                    "zeffy_part": part,
                    "kind": kind,
                    "amount": amount,
                    "payment_time": donation.payment_time,
                }
            )
        return donation

    def _npo_sync_donation(self):
        self.ensure_one()
        Donation = self.env["npo.donation"]
        donations = self.donation_ids
        if donations:
            if self.status == "succeeded":
                amounts = self._npo_part_amounts()
                values = self._npo_donation_values()
                for donation in donations:
                    amount = amounts.get(donation.zeffy_part or "whole")
                    donation.write(dict(values, **({"amount": amount} if amount is not None else {})))
            return donations
        if not self.payment_date or not self.partner_id:
            return Donation
        zeffy_hash = self._npo_hash()
        if self.status != "succeeded":
            # Never creates a donation, but an .xlsx export also lists failed
            # attempts: link the exact match so it shows as never collected.
            donation = Donation.search([("zeffy_hash", "=", zeffy_hash), ("zeffy_payment_id", "=", False)], limit=1)
            if donation:
                donation.write({"zeffy_payment_id": self.id, "zeffy_part": "whole"})
            return donation
        donation = self._npo_find_imported_donation(zeffy_hash)
        if donation:
            return self._npo_adopt(donation)
        if Donation.search_count([("zeffy_hash", "=", zeffy_hash)]):
            # Same donor, minute, amount and campaign as an already linked
            # payment: a genuine second gift, which the fingerprint cannot tell.
            zeffy_hash = False
        values = self._npo_donation_values()
        return Donation.create(
            [
                dict(
                    values,
                    partner_id=self.partner_id.id,
                    zeffy_payment_id=self.id,
                    zeffy_part=part,
                    kind=kind,
                    amount=amount,
                    zeffy_hash=zeffy_hash if index == 0 else False,
                )
                for index, (part, kind, amount) in enumerate(self._npo_donation_parts())
            ]
        )

    @api.model
    def _npo_sync_all_donations(self):
        """Payments synchronized before this module was installed never reach
        the synchronization hook again unless they change: process them."""
        for payment in self.with_context(active_test=False).search([], order="payment_date, id"):
            payment._npo_sync_donation()
