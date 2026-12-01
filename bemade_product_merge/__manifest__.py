{
    "name": "Move Stock to Another Product / Merge Duplicates",
    "version": "19.0.1.0.0",
    "summary": "Move the stock of a product to another product at its cost, "
    "and optionally merge the duplicate into it",
    "description": """
Move Stock to Another Product / Merge Duplicates
================================================

Stock is sometimes recorded under the wrong product (received under a
neighbouring part number), or the same item exists twice under two part
numbers. A plain internal transfer cannot fix either case, and a generic
record merge rewrites stock moves and quants without revaluing anything.

This module adds one tool, **Move stock to another product**, in the action
menu of the product and product variant forms (stock managers only). It also
opens on an archived product, so stock left behind on an archived duplicate
can be cleaned up.

Move stock
----------

* Lists the source product's stock per internal location; choose the quantity
  to move from each.
* Each quantity leaves the source and enters the target as a pair of inventory
  moves through the inventory adjustment location. The source's value leaves at
  its cost (standard, average or FIFO), and the target receives that same value:
  an average or FIFO target blends it into its cost; a standard cost target
  keeps its standard price and the difference stays on the inventory
  adjustment account.
* Quantities are converted between related units of measure. When the units
  are unrelated (a product stocked in units that is really sold by the foot),
  the wizard asks for a factor: *1 source unit = N target units*.
* Lot and serial tracked products are refused in this version.
* A note (French, then English) is logged on both products.

Merge
-----

With the *Merge* box checked, all the stock is moved, then:

* The merge is **refused** while the source has open stock moves, open
  manufacturing or repair orders, confirmed sale or purchase lines not fully
  delivered or received, or any other open document; they are listed so they
  can be finished first.
* Every stored reference to the product is scanned (any installed module):
  quotation and RFQ lines, BoMs, pricelist rules, reordering rules, putaway
  rules, routes, optional products, quality points... are moved to the target,
  or deleted when the target already has an equivalent rule. Vendor prices are
  copied when the target has no price from that vendor. History (done moves,
  invoices, confirmed orders, reports) stays on the source.
* A reference the module does not know blocks the merge and is listed: no
  reference is ever skipped silently.
* The source's internal reference and alternate part numbers become alternate
  part numbers of the target, so its old number still finds the target.
* The source is archived (and its template, when it was the only variant).
  After the merge the source must only be referenced by history.
* Default values, server actions, automation rules and filters that mention the
  source are reported, not changed.
""",
    "category": "Inventory/Inventory",
    "author": "Bemade Inc.",
    "maintainer": "Denis Durepos <denis@bemade.org>",
    "website": "https://www.bemade.org",
    "license": "LGPL-3",
    "depends": ["stock_account", "sale", "purchase", "bemade_product_alt_code"],
    "data": [
        "security/ir.model.access.csv",
        "wizard/product_stock_move_wizard_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
