# Copyright 2026 Bemade Inc. (https://www.bemade.org)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).
"""Use case: who may see and change donations.

Acceptance criteria
- A Donations user reads, creates and edits donations, but cannot delete one.
- A Donations manager deletes donations.
- An internal user outside both groups does not see donations.
"""

from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, new_test_user


class TestDonationAccess(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(cls.env, "donation_user", groups="base.group_user,npo_donation.group_user")
        cls.manager = new_test_user(cls.env, "donation_manager", groups="base.group_user,npo_donation.group_manager")
        cls.outsider = new_test_user(cls.env, "donation_outsider", groups="base.group_user")
        cls.partner = cls.env["res.partner"].create({"name": "Donor A"})

    def _vals(self):
        return {"partner_id": self.partner.id, "amount": 10.0, "donation_date": "2026-01-01"}

    def test_user_creates_and_edits_but_cannot_delete(self):
        donation = self.env["npo.donation"].with_user(self.user).create(self._vals())
        donation.amount = 12.0
        with self.assertRaises(AccessError):
            donation.unlink()

    def test_manager_deletes(self):
        donation = self.env["npo.donation"].with_user(self.manager).create(self._vals())
        donation.unlink()
        self.assertFalse(donation.exists())

    def test_outsider_sees_nothing(self):
        self.env["npo.donation"].create(self._vals())
        with self.assertRaises(AccessError):
            self.env["npo.donation"].with_user(self.outsider).search([])
