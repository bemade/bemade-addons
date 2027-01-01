# Copyright 2026 Bemade Inc. (https://www.bemade.org)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).
"""Use case: a synchronized Zeffy payment gets its kind, and a mixed ticket
plus gift payment is split.

Acceptance criteria
- A payment from a campaign that is not an event (donation form, peer to
  peer) is a receipt-eligible gift, whatever its eligible amount.
- An event payment with no eligible amount is a ticket.
- An event payment entirely eligible is a receipt-eligible gift.
- An event payment partly eligible gives two donations linked to the
  payment: a ticket for the amount minus the eligible amount, and a gift
  added to a ticket for the eligible amount. Their sum is the payment.
- Synchronizing again duplicates neither part, and a changed payment
  updates both amounts.
- The kind is set when the donation is created; a kind corrected by hand is
  never overwritten by a later synchronization.
- A donation imported from .xlsx has no kind; once linked to its payment it
  gets one, and is split when the payment is mixed.
"""

from odoo.tests import tagged

from odoo.addons.zeffy_connector.tests.common import (
    ZeffyCase,
    make_campaign,
    make_contact,
    make_payment,
)

from .test_donation_sync import CREATED, LOCAL_DATE


@tagged("post_install", "-at_install")
class TestDonationKind(ZeffyCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Donation = cls.env["npo.donation"]

    def setUp(self):
        super().setUp()
        self.form = make_campaign(title="Annual campaign")
        self.gala = make_campaign(title="Gala", type="ticketing")
        self.contact_data = make_contact(email="donor@example.com")
        self.api.campaigns = [self.form, self.gala]
        self.api.contacts = [self.contact_data]

    def _add(self, campaign, category, amount, eligible, **over):
        data = make_payment(
            self.contact_data,
            campaign,
            created=CREATED,
            amount=amount,
            eligible_amount=eligible,
            campaign_category=category,
            **over,
        )
        self.api.payments.append(data)
        return data

    def _donations(self, data):
        return self.Donation.search([("zeffy_payment_id.zeffy_id", "=", data["id"])], order="id")

    def _kinds(self, data):
        return sorted((d.kind, d.amount) for d in self._donations(data))

    def test_donation_form_is_gift_even_without_eligible_amount(self):
        full = self._add(self.form, "donation", 5000, 5000)
        none = self._add(self.form, "donation", 2000, 0)
        p2p = self._add(self.form, "peer_to_peer", 3000, 3000)
        self.sync()
        self.assertEqual(self._kinds(full), [("gift", 50.0)])
        self.assertEqual(self._kinds(none), [("gift", 20.0)])
        self.assertEqual(self._kinds(p2p), [("gift", 30.0)])

    def test_event_without_eligible_amount_is_ticket(self):
        data = self._add(self.gala, "event", 5000, 0)
        self.sync()
        self.assertEqual(self._kinds(data), [("ticket", 50.0)])

    def test_event_fully_eligible_is_gift(self):
        data = self._add(self.gala, "event", 2500, 2500)
        self.sync()
        self.assertEqual(self._kinds(data), [("gift", 25.0)])

    def test_mixed_event_payment_is_split(self):
        data = self._add(self.gala, "event", 15000, 10000)
        self.sync()
        donations = self._donations(data)
        self.assertEqual(self._kinds(data), [("ticket", 50.0), ("ticket_gift", 100.0)])
        self.assertEqual(sum(donations.mapped("amount")), 150.0)
        self.assertEqual(set(donations.mapped("source")), {"zeffy"})
        self.assertEqual(set(donations.mapped("donation_date")), {LOCAL_DATE})
        self.assertEqual(len(donations.filtered("zeffy_hash")), 1, "one fingerprint per payment")

    def test_resync_of_split_payment(self):
        data = self._add(self.gala, "event", 15000, 10000)
        self.sync()
        self.sync()
        self.assertEqual(len(self._donations(data)), 2)
        data.update(amount=17500, eligible_amount=12500)
        self.sync()
        self.assertEqual(self._kinds(data), [("ticket", 50.0), ("ticket_gift", 125.0)])

    def test_kind_corrected_by_hand_survives_resync(self):
        data = self._add(self.gala, "event", 5000, 0)
        self.sync()
        donation = self._donations(data)
        donation.kind = "gift"
        data["amount"] = 6000
        self.sync()
        self.assertEqual(self._kinds(data), [("gift", 60.0)])

    def _imported(self, amount):
        partner = self.Partner.create({"name": "Donor", "email": "donor@example.com"})
        return self.Donation.create(
            {
                "partner_id": partner.id,
                "amount": amount,
                "donation_date": LOCAL_DATE,
                "payment_time": "08:00",
                "source": "zeffy",
                "kind": False,
                "zeffy_hash": self.Donation._zeffy_hash("donor@example.com", LOCAL_DATE, "08:00", amount, "Gala"),
            }
        )

    def test_linked_import_gets_its_kind(self):
        imported = self._imported(50.0)
        data = self._add(self.gala, "event", 5000, 0)
        self.sync()
        self.assertEqual(self._donations(data), imported)
        self.assertEqual(imported.kind, "ticket")

    def test_linked_mixed_import_is_split(self):
        imported = self._imported(150.0)
        data = self._add(self.gala, "event", 15000, 10000)
        self.sync()
        donations = self._donations(data)
        self.assertIn(imported, donations)
        self.assertEqual(self._kinds(data), [("ticket", 50.0), ("ticket_gift", 100.0)])
        self.assertEqual(self.Donation.search_count([]), 2)
