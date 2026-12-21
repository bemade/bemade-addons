# Copyright 2026 Bemade Inc. (https://www.bemade.org)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).
"""Use case: a donation is recorded in Odoo, whatever its source.

Acceptance criteria
- A donation entered by hand shows « Entered in Odoo » as its source and is a
  receipt-eligible gift unless the user picks another kind.
- The kind (ticket, receipt-eligible gift, gift added to a ticket) is an
  ordinary field: a user corrects it by hand.
- Donations can be filtered and grouped by source and by kind, so lists and
  totals cover every source.
- A tribute (in memory of / in honour of, and the person) is recorded on the
  donation.
- A contact shows how many donations it made and opens them.
"""

from odoo.tests import Form
from odoo.tests.common import TransactionCase


class TestDonation(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Donation = cls.env["npo.donation"]
        cls.partner = cls.env["res.partner"].create({"name": "Donor A"})
        cls.other = cls.env["res.partner"].create({"name": "Donor B"})

    def _create(self, partner=None, **vals):
        return self.Donation.create(
            dict(
                {
                    "partner_id": (partner or self.partner).id,
                    "amount": 50.0,
                    "donation_date": "2026-01-05",
                },
                **vals,
            )
        )

    def test_manual_donation_defaults(self):
        with Form(self.Donation) as form:
            form.partner_id = self.partner
            form.amount = 100.0
            form.donation_date = "2026-10-01"
            form.payment_method = "Cheque"
        donation = form.save()
        self.assertEqual(donation.source, "manual")
        self.assertEqual(donation.kind, "gift")
        self.assertEqual(donation.company_id, self.env.company)
        self.assertEqual(donation.name, "Donor A - 100.00 - 2026-10-01")

    def test_kind_corrected_by_hand(self):
        donation = self._create()
        with Form(donation) as form:
            form.kind = "ticket"
        self.assertEqual(donation.kind, "ticket")

    def test_tribute(self):
        with Form(self.Donation) as form:
            form.partner_id = self.partner
            form.amount = 100.0
            form.donation_date = "2026-10-01"
            form.tribute_type = "in_memory_of"
            form.tribute_name = "Jo Doe"
        donation = form.save()
        self.assertEqual(donation.tribute_type, "in_memory_of")
        self.assertEqual(donation.tribute_name, "Jo Doe")

    def test_filters_and_groups_cover_source_and_kind(self):
        self._create(kind="gift")
        self._create(kind="ticket", amount=40.0)
        self._create(kind="ticket_gift", amount=10.0)
        totals = {
            kind: amount
            for kind, amount in self.Donation._read_group(
                [("partner_id", "=", self.partner.id)], ["kind"], ["amount:sum"]
            )
        }
        self.assertEqual(totals, {"gift": 50.0, "ticket": 40.0, "ticket_gift": 10.0})
        search = self.env.ref("npo_donation.view_npo_donation_search")
        arch = search.get_combined_arch()
        for name in ("source_manual", "kind_gift", "kind_ticket", "kind_ticket_gift", "group_by_source", "group_by_kind"):
            self.assertIn(f'name="{name}"', arch)

    def test_partner_donations(self):
        self._create()
        self._create(amount=75.0)
        self._create(partner=self.other, amount=20.0)
        self.assertEqual(self.partner.donation_count, 2)
        self.assertEqual(self.other.donation_count, 1)
        self.assertEqual(set(self.partner.donation_ids.mapped("amount")), {50.0, 75.0})
        action = self.partner.action_view_donations()
        self.assertEqual(action["res_model"], "npo.donation")
        self.assertEqual(action["domain"], [("partner_id", "=", self.partner.id)])
        self.assertEqual(action["context"]["default_partner_id"], self.partner.id)
