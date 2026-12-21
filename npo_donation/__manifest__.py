# Copyright 2026 Bemade Inc. (https://www.bemade.org)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).
{
    "name": "Donations",
    "version": "19.0.1.0.0",
    "category": "Fundraising",
    "summary": "Record the donations a non-profit receives, whatever their source, "
    "with their kind (gift, ticket, gift added to a ticket).",
    "description": """
Donations
=========

A donation record for non-profits, independent of the platform the money came
through. A donation can be entered by hand in Odoo (a cheque, cash, a gift in
kind) or brought in by another module from an online fundraising platform.

- **Source:** where the donation was recorded first. This module provides
  *Entered in Odoo*; integration modules add their own (for instance the Zeffy
  integration adds *Zeffy*). Lists and totals cover every source, and can be
  filtered or grouped by it.
- **Kind:** *Receipt-eligible gift*, *Ticket* or *Gift added to a ticket*.
  A ticket's amount stays in the total collected but gives no tax receipt; the
  receipt-eligible part of a ticket purchase is a separate *Gift added to a
  ticket*. The kind is an ordinary field, so a wrong automatic choice is
  corrected by hand. Grouping by kind gives the split of the total collected.
- **Tribute:** a donation made in memory of, or in honour of, someone.
- **Donor:** each contact shows how many donations it made and opens them.

Access
------

*Donations / User* reads, creates and edits donations; *Donations / Manager*
also deletes them. Each donation belongs to an organization (company) and is
visible only from it.

Menus
-----

*Contacts > Donations*. An app that groups donations with other fundraising
records can move this menu under its own root.
""",
    "author": "Bemade Inc.",
    "website": "https://www.bemade.org",
    "license": "LGPL-3",
    "depends": ["contacts", "utm"],
    "data": [
        "security/npo_donation_security.xml",
        "security/ir.model.access.csv",
        "views/npo_donation_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "npo_donation/static/tests/tours/donation_tribute_tour.js",
        ],
    },
    "installable": True,
    "application": False,
}
