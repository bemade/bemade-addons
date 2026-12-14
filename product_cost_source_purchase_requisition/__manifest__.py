# Copyright 2026 Bemade Inc.
# License LGPL-3 - See https://www.gnu.org/licenses/lgpl-3.0.html
{
    "name": "Product Cost Source - Purchase Agreements",
    "version": "18.0.1.0.0",
    "summary": "Count the prices of blanket orders in force in the resolved "
    "cost, and name the agreement.",
    "description": """Product Cost Source - Purchase Agreements
=========================================

Glue between ``product_cost_source`` and ``purchase_requisition``.

Confirming a blanket order copies each of its lines into an **undated** vendor
price, which Odoo deletes only when the agreement is closed or cancelled. To the
cost engine such a copy looks like any undated vendor price: an estimate, still
there after the agreement's end date, and silent about where it came from.

With this module installed:

* **An agreement price counts while the agreement is in force**: confirmed, and
  the cost date between its start and end dates. It is then firm, dated from the
  agreement's start, valid until its end, and named by the agreement's
  reference.
* **Outside that, it plays no part**, not even as the last known price: before
  the start, after the end, or with the agreement back in draft.
* **The best agreement price wins** when several agreements in force carry the
  product, compared in the requested currency.
* **Against a regular vendor price in force, the lower one wins**; on a tie, the
  agreement. A regular price not in force never beats an agreement in force.
* The agreement's customers (if a module adds them) play no part: the cost is
  what the company buys at, whoever the end customer is.

The evidence sentence names the agreement, and the cost source carries its
reference for other modules to show.
""",
    "author": "Bemade Inc.",
    "website": "https://www.bemade.org",
    "license": "LGPL-3",
    "category": "Inventory/Purchase",
    "depends": ["product_cost_source", "purchase_requisition"],
    "data": [],
    "installable": True,
    "auto_install": True,
}
