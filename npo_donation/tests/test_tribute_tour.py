# Copyright 2026 Bemade Inc. (https://www.bemade.org)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).
"""Use case: in a real browser, a user records who a donation honours.

Acceptance criteria
- From the donation's form, choosing « In honour of » shows the honoured
  person's field; saving keeps both values.
- The tour does not depend on the database's language (the option is picked
  by its position in the field's selection, not by its label).
"""

from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestDonationTributeTour(HttpCase):
    def test_donation_tribute_tour(self):
        partner = self.env["res.partner"].create({"name": "Tour donor"})
        donation = self.env["npo.donation"].create(
            {"partner_id": partner.id, "amount": 25.0, "donation_date": "2026-10-01"}
        )
        self.start_tour(
            "/odoo/action-npo_donation.action_npo_donation/%s" % donation.id,
            "npo_donation_tribute_tour",
            login="admin",
        )
        donation.invalidate_recordset(["tribute_type", "tribute_name"])
        self.assertEqual(donation.tribute_type, "in_honour_of")
        self.assertEqual(donation.tribute_name, "Sam Roe")
