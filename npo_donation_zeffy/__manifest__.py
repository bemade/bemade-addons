# Copyright 2026 Bemade Inc. (https://www.bemade.org)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).
{
    "name": "Donations from Zeffy",
    "version": "19.0.1.0.0",
    "category": "Fundraising",
    "summary": "Turn the Zeffy payments synchronized by the Zeffy Connector into "
    "donations, with their kind, and import a Zeffy .xlsx export as a fallback.",
    "description": """
Donations from Zeffy
====================

Glue between *Donations* (``npo_donation``) and the *Zeffy Connector*
(``zeffy_connector``), installed automatically when both are. The connector
stays usable on its own.

Synchronized payments
---------------------

- Each **succeeded** Zeffy payment becomes a donation with source *Zeffy*:
  donor, campaign, amount, date and time (America/Toronto), payment method and
  tribute. A pending or failed payment creates no donation until it succeeds.
- **Kind.** A payment from a campaign that is not an event (donation form,
  peer to peer) is a *Receipt-eligible gift*. An event payment uses the
  receipt-eligible amount Zeffy sends: none eligible is a *Ticket*, all
  eligible is a *Receipt-eligible gift*, and a payment partly eligible is
  **split** into a *Ticket* (the amount minus the eligible amount) and a *Gift
  added to a ticket* (the eligible amount), both linked to the payment. The
  kind is set when the donation is created; a kind corrected by hand is never
  overwritten.
- A changed payment updates its donations (amounts, campaign, tribute...).
- The donation shows the link to Zeffy's tax receipt, monthly giving, the
  refund state and a deletion in Zeffy, and can be filtered on them.

.xlsx import
------------

*Donations > Import Zeffy Donations (.xlsx)*, in developer mode, reads a
Zeffy export as a fallback to the synchronization. Imported donations have no
kind until the synchronization links them to their payment.

A fingerprint (email, date, time, amount and campaign) keeps the two paths
from duplicating each other: a payment adopts the donation imported for it
(or, failing an exact fingerprint, the only unlinked Zeffy donation of the
same donor, date and amount), and re-importing a file skips what exists. A
donation imported for a payment that **failed** is linked to it and flagged,
since it was never collected.

On installation, payments synchronized earlier are processed the same way.
""",
    "author": "Bemade Inc.",
    "website": "https://www.bemade.org",
    "license": "LGPL-3",
    "depends": ["npo_donation", "zeffy_connector"],
    "external_dependencies": {"python": ["openpyxl"]},
    "data": [
        "security/npo_donation_zeffy_security.xml",
        "security/ir.model.access.csv",
        "views/npo_donation_views.xml",
    ],
    "post_init_hook": "post_init_hook",
    "installable": True,
    "auto_install": True,
    "application": False,
}
