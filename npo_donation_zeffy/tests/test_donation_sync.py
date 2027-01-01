# Copyright 2026 Bemade Inc. (https://www.bemade.org)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).
"""Use case: synchronized Zeffy payments become donations.

Acceptance criteria
- A succeeded payment creates one donation, with source Zeffy: donor, UTM
  campaign, amount, date and time in America/Toronto, payment method, link to
  the payment and the fingerprint the .xlsx import computes.
- Synchronizing again duplicates nothing; a changed payment updates its
  donation.
- A pending payment creates no donation; it creates one once succeeded.
- A failed payment creates no donation; a donation imported from .xlsx that
  matches it exactly is linked to it, to flag a gift never collected.
- A donation imported from .xlsx (same fingerprint) is linked, not duplicated.
- Without a fingerprint match, the only unlinked donation of the same donor,
  date and amount is linked; when there are several, none is.
- Re-importing a synchronized payment from .xlsx creates no duplicate.
- Two payments identical to the minute give two donations.
- On install, payments synchronized earlier become donations.
"""

import datetime
from unittest.mock import patch

from odoo.tests import tagged

from odoo.addons.npo_donation_zeffy.tests.test_zeffy_import import _build_xlsx
from odoo.addons.npo_donation_zeffy.hooks import post_init_hook
from odoo.addons.zeffy_connector.models.zeffy_payment import ZeffyPayment

from odoo.addons.zeffy_connector.tests.common import (
    ZeffyCase,
    make_campaign,
    make_contact,
    make_payment,
)

# 2026-01-01 13:00 UTC = 08:00 in Toronto (EST).
CREATED = 1767272400
LOCAL_DATE = datetime.date(2026, 1, 1)


@tagged("post_install", "-at_install")
class TestDonationSync(ZeffyCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Donation = cls.env["npo.donation"]
        cls.Wizard = cls.env["npo.donation.zeffy.import"]

    def setUp(self):
        super().setUp()
        self.campaign_data = make_campaign(title="Campagne annuelle")
        self.contact_data = make_contact(email="donateur@example.com")
        self.api.campaigns = [self.campaign_data]
        self.api.contacts = [self.contact_data]

    def _add(self, **over):
        data = make_payment(self.contact_data, self.campaign_data, created=CREATED, **over)
        self.api.payments.append(data)
        return data

    def _donations(self, data):
        return self.Donation.search([("zeffy_payment_id.zeffy_id", "=", data["id"])])

    def _xlsx_hash(self, time="08:00", amount=50.0):
        return self.Donation._zeffy_hash(
            "donateur@example.com", LOCAL_DATE, time, amount, "Campagne annuelle"
        )

    def test_succeeded_payment_creates_donation(self):
        data = self._add(amount=5000)
        self.sync()
        donation = self._donations(data)
        self.assertEqual(len(donation), 1)
        self.assertEqual(donation.partner_id.email, "donateur@example.com")
        self.assertEqual(donation.campaign_id.name, "Campagne annuelle")
        self.assertEqual(donation.amount, 50.0)
        self.assertEqual(donation.donation_date, LOCAL_DATE)
        self.assertEqual(donation.payment_time, "08:00")
        self.assertEqual(donation.payment_method, "card")
        self.assertEqual(donation.zeffy_hash, self._xlsx_hash())
        self.assertEqual(donation.source, "zeffy")

    def test_resync_updates_without_duplicating(self):
        data = self._add(amount=5000)
        self.sync()
        data.update(amount=7500, refund_status="partial")
        self.sync()
        donation = self._donations(data)
        self.assertEqual(len(donation), 1)
        self.assertEqual(donation.amount, 75.0)
        self.assertEqual(donation.zeffy_refund_status, "partial")
        self.assertEqual(self.Donation.search_count([]), 1)

    def test_pending_payment_waits_for_success(self):
        data = self._add(status="pending")
        self.sync()
        self.assertFalse(self.Donation.search_count([]))
        data["status"] = "succeeded"
        self.sync()
        self.assertEqual(len(self._donations(data)), 1)

    def test_xlsx_donation_is_adopted_by_hash(self):
        partner = self.Partner.create({"name": "Donateur", "email": "donateur@example.com"})
        imported = self.Donation.create(
            {
                "partner_id": partner.id,
                "amount": 50.0,
                "donation_date": LOCAL_DATE,
                "payment_time": "08:00",
                "zeffy_hash": self._xlsx_hash(),
                "source": "zeffy",
            }
        )
        data = self._add(amount=5000)
        self.sync()
        self.assertEqual(self._donations(data), imported)
        self.assertEqual(self.Donation.search_count([]), 1)

    def test_xlsx_donation_is_adopted_by_fallback(self):
        partner = self.Partner.create({"name": "Donateur", "email": "donateur@example.com"})
        imported = self.Donation.create(
            {
                "partner_id": partner.id,
                "amount": 50.0,
                "donation_date": LOCAL_DATE,
                "payment_time": "07:59",
                "zeffy_hash": self._xlsx_hash(time="07:59"),
                "source": "zeffy",
            }
        )
        data = self._add(amount=5000)
        self.sync()
        self.assertEqual(self._donations(data), imported)
        self.assertEqual(imported.payment_time, "07:59", "adopted donation kept as imported")

    def test_ambiguous_fallback_links_nothing(self):
        partner = self.Partner.create({"name": "Donateur", "email": "donateur@example.com"})
        for time in ("07:58", "07:59"):
            self.Donation.create(
                {
                    "partner_id": partner.id,
                    "amount": 50.0,
                    "donation_date": LOCAL_DATE,
                    "payment_time": time,
                    "zeffy_hash": self._xlsx_hash(time=time),
                    "source": "zeffy",
                }
            )
        data = self._add(amount=5000)
        self.sync()
        self.assertEqual(self.Donation.search_count([]), 3)
        self.assertFalse(self._donations(data).zeffy_hash in (self._xlsx_hash("07:58"), self._xlsx_hash("07:59")))

    def test_xlsx_reimport_of_synced_payment_is_skipped(self):
        self._add(amount=5000)
        self.sync()
        row = ("01/01/2026", "08:00", "50,00", "Alex", "Martin", "donateur@example.com", "Campagne annuelle")
        self.Wizard.create({"file": _build_xlsx([row]), "filename": "zeffy.xlsx"}).action_import()
        self.assertEqual(self.Donation.search_count([]), 1)

    def test_identical_payments_give_two_donations(self):
        first = self._add(amount=5000)
        second = self._add(amount=5000)
        self.sync()
        self.assertEqual(len(self._donations(first)), 1)
        self.assertEqual(len(self._donations(second)), 1)
        self.assertEqual(self.Donation.search_count([]), 2)

    def test_install_processes_already_synced_payments(self):
        data = self._add(amount=5000)
        with patch.object(type(self.Payment), "_zeffy_payment_synced", ZeffyPayment._zeffy_payment_synced):
            self.sync()
        self.assertFalse(self.Donation.search_count([]))
        post_init_hook(self.env)
        self.assertEqual(len(self._donations(data)), 1)

    def test_failed_payment_flags_imported_donation(self):
        partner = self.Partner.create({"name": "Donateur", "email": "donateur@example.com"})
        imported = self.Donation.create(
            {
                "partner_id": partner.id,
                "amount": 50.0,
                "donation_date": LOCAL_DATE,
                "payment_time": "08:00",
                "zeffy_hash": self._xlsx_hash(),
                "source": "zeffy",
            }
        )
        failed = self._add(amount=5000, status="failed")
        self.sync()
        self.assertEqual(self._donations(failed), imported)
        self.assertEqual(imported.zeffy_payment_status, "failed")

    def test_failed_payment_creates_no_donation(self):
        self._add(amount=5000, status="failed")
        self.sync()
        self.assertFalse(self.Donation.search_count([]))
