# Copyright 2026 Bemade Inc. (https://www.bemade.org)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).
"""Use case: a Zeffy tribute lands on the donation.

Acceptance criteria
- A Zeffy payment made in memory or in honour of someone creates a donation
  with the same tribute and the person's name (optional).
- A tribute added or changed later in Zeffy updates the donation.
- A donation imported from .xlsx and linked to its payment gets the tribute.
- A payment without a tribute never erases a tribute entered by hand.
"""

from odoo.tests import tagged

from odoo.addons.zeffy_connector.tests.common import ZeffyCase, make_campaign, make_contact, make_payment

from .test_donation_sync import CREATED, LOCAL_DATE


@tagged("post_install", "-at_install")
class TestDonationTribute(ZeffyCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Donation = cls.env["npo.donation"]

    def setUp(self):
        super().setUp()
        self.campaign_data = make_campaign(title="Campagne annuelle")
        self.contact_data = make_contact(email="donateur@example.com")
        self.api.campaigns = [self.campaign_data]
        self.api.contacts = [self.contact_data]

    def _add(self, tribute=None, **over):
        data = make_payment(self.contact_data, self.campaign_data, created=CREATED, **over)
        data["items"][0]["tribute"] = tribute
        self.api.payments.append(data)
        return data

    def _donation(self, data):
        return self.Donation.search([("zeffy_payment_id.zeffy_id", "=", data["id"])])

    def test_tribute_lands_on_new_donation(self):
        data = self._add({"type": "in_memory_of", "honouree_name": "Jo Doe"})
        self.sync()
        donation = self._donation(data)
        self.assertEqual(donation.tribute_type, "in_memory_of")
        self.assertEqual(donation.tribute_name, "Jo Doe")

    def test_tribute_set_later_in_zeffy_updates_donation(self):
        data = self._add()
        self.sync()
        self.assertFalse(self._donation(data).tribute_type)
        data["items"][0]["tribute"] = {"type": "in_honour_of", "honouree_name": None}
        self.sync()
        donation = self._donation(data)
        self.assertEqual(donation.tribute_type, "in_honour_of")
        self.assertFalse(donation.tribute_name)

    def test_adopted_xlsx_donation_gets_tribute(self):
        partner = self.Partner.create({"name": "Donateur", "email": "donateur@example.com"})
        imported = self.Donation.create(
            {
                "partner_id": partner.id,
                "amount": 50.0,
                "donation_date": LOCAL_DATE,
                "payment_time": "08:00",
                "zeffy_hash": self.Donation._zeffy_hash(
                    "donateur@example.com", LOCAL_DATE, "08:00", 50.0, "Campagne annuelle"
                ),
            }
        )
        data = self._add({"type": "in_memory_of", "honouree_name": "Jo Doe"}, amount=5000)
        self.sync()
        self.assertEqual(self._donation(data), imported)
        self.assertEqual(imported.tribute_type, "in_memory_of")
        self.assertEqual(imported.tribute_name, "Jo Doe")

    def test_payment_without_tribute_keeps_manual_entry(self):
        data = self._add(amount=5000)
        self.sync()
        donation = self._donation(data)
        donation.write({"tribute_type": "in_honour_of", "tribute_name": "Sam Roe"})
        data["amount"] = 7500
        self.sync()
        self.assertEqual(donation.amount, 75.0)
        self.assertEqual(donation.tribute_type, "in_honour_of")
        self.assertEqual(donation.tribute_name, "Sam Roe")
