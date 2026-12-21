# Copyright 2026 Bemade Inc. (https://www.bemade.org)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).
import base64
import datetime
import io
import logging

from odoo import fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

try:
    import openpyxl
except ImportError:  # pragma: no cover - declared as external_dependency
    openpyxl = None

# Header names as they appear in the Zeffy "Liste total $" export (French,
# narrower than a generic donation list: no phone/address/payment
# method/notes/donor-id columns).
COL_DATE = "Date du paiement (America/Toronto)"
COL_TIME = "Heure du paiement (America/Toronto)"
COL_AMOUNT = "Montant total"
COL_FIRST_NAME = "Prénom"
COL_LAST_NAME = "Nom"
COL_EMAIL = "Courriel"
COL_CAMPAIGN = "Titre de la campagne"

REQUIRED_HEADERS = [
    COL_DATE,
    COL_TIME,
    COL_AMOUNT,
    COL_FIRST_NAME,
    COL_LAST_NAME,
    COL_EMAIL,
    COL_CAMPAIGN,
]

DEFAULT_SHEET_NAME = "Liste total $"


class NpoDonationZeffyImport(models.TransientModel):
    _name = "npo.donation.zeffy.import"
    _description = "Import Zeffy Donations (.xlsx)"

    file = fields.Binary(string="Zeffy File (.xlsx)", required=True)
    filename = fields.Char(string="File Name")
    sheet_name = fields.Char(string="Sheet Name", default=DEFAULT_SHEET_NAME, required=True)
    create_missing_partners = fields.Boolean(string="Create Missing Donors", default=True)
    skip_duplicates = fields.Boolean(string="Skip Duplicates", default=True)

    def _parse_date(self, value):
        """Return a datetime.date from either a native datetime cell or a
        fr ``%d/%m/%Y`` string. Never interpret ambiguous digits as
        US month/day order."""
        if value in (None, ""):
            return None
        if isinstance(value, datetime.datetime):
            return value.date()
        if isinstance(value, datetime.date):
            return value
        if isinstance(value, str):
            value = value.strip()
            try:
                return datetime.datetime.strptime(value, "%d/%m/%Y").date()
            except ValueError:
                return None
        return None

    def _parse_time(self, value):
        """Return a normalized HH:MM string from either a native time/datetime
        cell or an ``%H:%M`` string."""
        if value in (None, ""):
            return None
        if isinstance(value, datetime.datetime):
            return value.strftime("%H:%M")
        if isinstance(value, datetime.time):
            return value.strftime("%H:%M")
        if isinstance(value, str):
            value = value.strip()
            try:
                return datetime.datetime.strptime(value, "%H:%M").strftime("%H:%M")
            except ValueError:
                return value or None
        return None

    def _parse_amount(self, value):
        """Return a float from an int/float openpyxl cell or a fr
        comma-decimal string (e.g. "25,00")."""
        if value in (None, ""):
            return None
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            value = value.strip().replace("\xa0", "").replace(" ", "")
            value = value.replace(",", ".")
            try:
                return float(value)
            except ValueError:
                return None
        return None

    def _find_or_create_partner(self, first_name, last_name, email):
        Partner = self.env["res.partner"]
        partner = False
        if email:
            partner = Partner.search(
                [("email", "=ilike", email.strip())], limit=1
            )
        if partner:
            return partner
        if not self.create_missing_partners:
            return Partner
        name = f"{first_name or ''} {last_name or ''}".strip()
        if not name:
            name = email or self.env._("Unknown Zeffy donor")
        return Partner.create(
            {
                "name": name,
                "email": email or False,
                "company_type": "person",
            }
        )

    def _find_or_create_campaign(self, campaign_name):
        Campaign = self.env["utm.campaign"]
        if not campaign_name:
            return Campaign
        campaign = Campaign.search([("name", "=", campaign_name)], limit=1)
        if campaign:
            return campaign
        return Campaign.create({"name": campaign_name})

    def action_import(self):
        self.ensure_one()
        if openpyxl is None:
            raise UserError(
                self.env._(
                    "The openpyxl Python library is required to import Zeffy "
                    "files. Please install it on the server."
                )
            )
        if not self.file:
            raise UserError(self.env._("Please select a file to import."))

        sheet_name = self.sheet_name or DEFAULT_SHEET_NAME
        content = base64.b64decode(self.file)
        try:
            workbook = openpyxl.load_workbook(
                io.BytesIO(content), read_only=True, data_only=True
            )
        except Exception as exc:  # noqa: BLE001
            raise UserError(
                self.env._("Could not read the file as an Excel (.xlsx) workbook: %s")
                % exc
            ) from exc

        if sheet_name not in workbook.sheetnames:
            raise UserError(
                self.env._(
                    "Sheet '%(sheet)s' was not found in the file. Available "
                    "sheets: %(available)s"
                )
                % {
                    "sheet": sheet_name,
                    "available": ", ".join(workbook.sheetnames),
                }
            )
        sheet = workbook[sheet_name]

        rows_iter = sheet.iter_rows(values_only=True)
        try:
            header_row = next(rows_iter)
        except StopIteration:
            raise UserError(self.env._("The sheet is empty."))

        header_index = {}
        for idx, cell in enumerate(header_row):
            if cell is not None:
                header_index[str(cell).strip()] = idx

        missing_headers = [h for h in REQUIRED_HEADERS if h not in header_index]
        if missing_headers:
            raise UserError(
                self.env._(
                    "The file is missing required column(s): %s"
                )
                % ", ".join(missing_headers)
            )

        Donation = self.env["npo.donation"]

        created = 0
        skipped_duplicates = 0
        errors = []

        for row_num, row in enumerate(rows_iter, start=2):
            if row is None or all(v is None for v in row):
                continue

            def get(col):
                idx = header_index[col]
                return row[idx] if idx < len(row) else None

            raw_date = get(COL_DATE)
            raw_time = get(COL_TIME)
            raw_amount = get(COL_AMOUNT)
            first_name = get(COL_FIRST_NAME)
            last_name = get(COL_LAST_NAME)
            email = get(COL_EMAIL)
            campaign_name = get(COL_CAMPAIGN)

            date = self._parse_date(raw_date)
            if not date:
                errors.append(
                    self.env._("Row %(row)s: could not parse date '%(value)s'.")
                    % {"row": row_num, "value": raw_date}
                )
                continue

            amount = self._parse_amount(raw_amount)
            if amount is None:
                errors.append(
                    self.env._("Row %(row)s: missing or invalid amount '%(value)s'.")
                    % {"row": row_num, "value": raw_amount}
                )
                continue

            time_str = self._parse_time(raw_time)

            zeffy_hash = Donation._zeffy_hash(
                email, date, time_str, amount, campaign_name
            )

            if Donation.search_count([("zeffy_hash", "=", zeffy_hash)]):
                if self.skip_duplicates:
                    skipped_duplicates += 1
                    continue
                errors.append(
                    self.env._("Row %(row)s: duplicate donation (already imported).")
                    % {"row": row_num}
                )
                continue

            partner = self._find_or_create_partner(first_name, last_name, email)
            if not partner:
                errors.append(
                    self.env._(
                        "Row %(row)s: no matching donor for email "
                        "'%(email)s' and partner creation is disabled."
                    )
                    % {"row": row_num, "email": email}
                )
                continue

            campaign = self._find_or_create_campaign(campaign_name)

            Donation.create(
                {
                    "partner_id": partner.id,
                    "campaign_id": campaign.id if campaign else False,
                    "amount": amount,
                    "donation_date": date,
                    "payment_time": time_str,
                    "zeffy_hash": zeffy_hash,
                    "source": "zeffy",
                    # The export does not say which part is receipt-eligible:
                    # the kind comes when the synchronization links the payment.
                    "kind": False,
                }
            )
            created += 1

        workbook.close()

        message_lines = [
            self.env._("Import complete."),
            self.env._("Created: %s") % created,
            self.env._("Duplicates skipped: %s") % skipped_duplicates,
            self.env._("Errors: %s") % len(errors),
        ]
        if errors:
            message_lines.append("")
            message_lines.extend(errors)
        summary = "\n".join(message_lines)
        _logger.info("Zeffy import summary: %s", summary)

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": self.env._("Zeffy import"),
                "message": summary,
                "sticky": bool(errors),
                "type": "warning" if errors else "success",
            },
        }
