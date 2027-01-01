# Copyright 2026 Bemade Inc. (https://www.bemade.org)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).
import base64
import io

from odoo.tests import Form, tagged
from odoo.tests.common import TransactionCase
from odoo.tools.misc import mute_logger

try:
    import openpyxl
except ImportError:  # pragma: no cover
    openpyxl = None

HEADERS = [
    "Date du paiement (America/Toronto)",
    "Heure du paiement (America/Toronto)",
    "Montant total",
    "Prénom",
    "Nom",
    "Courriel",
    "Titre de la campagne",
]


def _build_xlsx(rows, sheet_name="Liste total $", headers=None):
    """Build a base64-encoded .xlsx with the given header row and data rows."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name
    ws.append(headers if headers is not None else HEADERS)
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return base64.b64encode(buf.getvalue())


@tagged("post_install", "-at_install")
class TestZeffyImport(TransactionCase):
    """Use case: donations are imported from a Zeffy .xlsx export, as a fallback
    to the synchronization.

    Acceptance criteria
    - Each row becomes a donation with source Zeffy and no kind yet (the
      export does not say which part is receipt-eligible): donor matched by
      email or created, campaign matched by name or created.
    - Re-importing the same file creates nothing new.
    - Bad rows are skipped and reported; a missing column stops the import.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Donation = cls.env["npo.donation"]
        cls.Wizard = cls.env["npo.donation.zeffy.import"]
        cls.Partner = cls.env["res.partner"]
        cls.Campaign = cls.env["utm.campaign"]

        cls.known_partner = cls.Partner.create(
            {
                "name": "Jean Tremblay",
                "email": "jean.tremblay@example.com",
                "company_type": "person",
            }
        )

        cls.basic_rows = [
            (
                "01/03/2026",
                "12:08",
                "25,00",
                "Marie",
                "Lavoie",
                "marie.lavoie@example.com",
                "Campagne Printemps",
            ),
            (
                "02/03/2026",
                "14:30",
                "50",
                "Jean",
                "Tremblay",
                "jean.tremblay@example.com",
                "Campagne Printemps",
            ),
            (
                "03/03/2026",
                "09:15",
                "100,50",
                "Alice",
                "Roy",
                "alice.roy@example.com",
                "Campagne Été",
            ),
        ]

    def _make_wizard(self, rows, headers=None, **kwargs):
        content = _build_xlsx(rows, headers=headers)
        vals = {
            "file": content,
            "filename": "zeffy.xlsx",
        }
        vals.update(kwargs)
        return self.Wizard.create(vals)

    def test_basic_import_creates_donations(self):
        """3-row fixture -> 3 donations with correct amount/date/campaign;
        new donor created, known donor reused."""
        wizard = self._make_wizard(self.basic_rows)
        donations_before = self.Donation.search_count([])
        wizard.action_import()
        donations = self.Donation.search([], order="donation_date asc")
        self.assertEqual(len(donations) - donations_before, 3)

        d1, d2, d3 = donations[-3:]

        self.assertAlmostEqual(d1.amount, 25.0)
        self.assertEqual(d1.source, "zeffy")
        self.assertFalse(d1.kind)
        self.assertEqual(d1.donation_date.strftime("%d/%m/%Y"), "01/03/2026")
        self.assertEqual(d1.campaign_id.name, "Campagne Printemps")
        self.assertEqual(d1.partner_id.email, "marie.lavoie@example.com")
        self.assertNotEqual(d1.partner_id.id, self.known_partner.id)

        self.assertAlmostEqual(d2.amount, 50.0)
        self.assertEqual(d2.donation_date.strftime("%d/%m/%Y"), "02/03/2026")
        self.assertEqual(d2.partner_id.id, self.known_partner.id)

        self.assertAlmostEqual(d3.amount, 100.50)
        self.assertEqual(d3.donation_date.strftime("%d/%m/%Y"), "03/03/2026")
        self.assertEqual(d3.campaign_id.name, "Campagne Été")

    def test_reimport_skips_duplicates(self):
        """Re-running the same fixture with skip_duplicates=True creates
        nothing new and reports the duplicates in the summary."""
        wizard1 = self._make_wizard(self.basic_rows)
        wizard1.action_import()
        count_after_first = self.Donation.search_count([])

        wizard2 = self._make_wizard(self.basic_rows, skip_duplicates=True)
        result = wizard2.action_import()
        count_after_second = self.Donation.search_count([])

        self.assertEqual(count_after_first, count_after_second)
        message = result["params"]["message"]
        self.assertIn("Created: 0", message)
        self.assertIn("Duplicates skipped: 3", message)

    def test_bad_rows_are_skipped_with_errors(self):
        """A row missing the amount and a row with an unparseable date are
        skipped and reported, while the valid row still imports."""
        rows = [
            (
                "01/03/2026",
                "12:08",
                None,  # missing amount
                "Missing",
                "Amount",
                "missing.amount@example.com",
                "Campagne Printemps",
            ),
            (
                "2026-03-02",  # wrong format, unparseable per spec
                "14:30",
                "50",
                "Bad",
                "Date",
                "bad.date@example.com",
                "Campagne Printemps",
            ),
            (
                "04/03/2026",
                "10:00",
                "75",
                "Valid",
                "Row",
                "valid.row@example.com",
                "Campagne Printemps",
            ),
        ]
        wizard = self._make_wizard(rows)
        before = self.Donation.search_count([])
        result = wizard.action_import()
        after = self.Donation.search_count([])

        self.assertEqual(after - before, 1)
        valid_donation = self.Donation.search(
            [("partner_id.email", "=", "valid.row@example.com")]
        )
        self.assertEqual(len(valid_donation), 1)

        message = result["params"]["message"]
        self.assertIn("Created: 1", message)
        self.assertIn("Errors: 2", message)
        self.assertTrue(result["params"]["sticky"])

    def test_donor_matching_is_case_insensitive(self):
        """A pre-existing partner with an uppercase email is reused when the
        import row has the same email in a different case, no duplicate
        partner created."""
        partner = self.Partner.create(
            {
                "name": "Case Test",
                "email": "EMAIL@x.com",
                "company_type": "person",
            }
        )
        rows = [
            (
                "05/03/2026",
                "11:00",
                "20",
                "Case",
                "Test",
                "email@x.com",
                "Campagne Test",
            )
        ]
        wizard = self._make_wizard(rows)
        partner_count_before = self.Partner.search_count(
            [("email", "=ilike", "email@x.com")]
        )
        wizard.action_import()
        partner_count_after = self.Partner.search_count(
            [("email", "=ilike", "email@x.com")]
        )
        self.assertEqual(partner_count_before, partner_count_after)

        donation = self.Donation.search(
            [("partner_id", "=", partner.id)], limit=1
        )
        self.assertTrue(donation)

    def test_campaign_find_or_create(self):
        """A pre-existing campaign is reused by name; an unseen campaign
        name creates exactly one new utm.campaign."""
        existing_campaign = self.Campaign.create({"name": "Campagne Existante"})
        new_campaign_name = "Campagne Toute Nouvelle Zeffy XYZ"
        self.assertFalse(
            self.Campaign.search([("name", "=", new_campaign_name)])
        )

        rows = [
            (
                "06/03/2026",
                "08:00",
                "10",
                "Don",
                "Un",
                "don.un@example.com",
                "Campagne Existante",
            ),
            (
                "07/03/2026",
                "08:30",
                "15",
                "Don",
                "Deux",
                "don.deux@example.com",
                new_campaign_name,
            ),
        ]
        wizard = self._make_wizard(rows)
        wizard.action_import()

        donation_existing = self.Donation.search(
            [("partner_id.email", "=", "don.un@example.com")]
        )
        self.assertEqual(donation_existing.campaign_id.id, existing_campaign.id)

        new_campaigns = self.Campaign.search([("name", "=", new_campaign_name)])
        self.assertEqual(len(new_campaigns), 1)
        donation_new = self.Donation.search(
            [("partner_id.email", "=", "don.deux@example.com")]
        )
        self.assertEqual(donation_new.campaign_id.id, new_campaigns.id)

    def test_missing_required_header_raises_user_error(self):
        """A workbook missing a required header (e.g. Montant total) raises
        a UserError instead of silently importing garbage."""
        from odoo.exceptions import UserError

        bad_headers = [h for h in HEADERS if h != "Montant total"]
        rows = [
            (
                "01/03/2026",
                "12:08",
                "Marie",
                "Lavoie",
                "marie.lavoie@example.com",
                "Campagne Printemps",
            )
        ]
        wizard = self._make_wizard(rows, headers=bad_headers)
        with mute_logger("odoo.sql_db"), self.assertRaises(UserError):
            wizard.action_import()

    def test_wizard_and_donation_views_build(self):
        """Form smoke test: the wizard form and the npo.donation form build
        without errors (catches missing/renamed view fields)."""
        wizard_form = Form(self.Wizard)
        wizard_form.file = _build_xlsx(self.basic_rows)
        wizard_form.sheet_name = "Liste total $"
        wizard = wizard_form.save()
        self.assertTrue(wizard)

        donation_form = Form(self.Donation)
        donation_form.partner_id = self.known_partner
        donation_form.amount = 42.0
        donation_form.donation_date = "2026-03-10"
        donation = donation_form.save()
        self.assertTrue(donation)
        self.assertIn(self.known_partner.name, donation.name)
