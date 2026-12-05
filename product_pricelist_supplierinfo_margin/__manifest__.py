#
#    Bemade Inc.
#
#    Copyright (C) 2026 Bemade Inc. (<https://www.bemade.org>).
#    Author: Marc Durepos (Contact : marc@bemade.org)
#
#    License: LGPL-3
#
{
    "name": "Pricelist Supplier Info Target Margin",
    "version": "18.0.1.0.0",
    "summary": "Type a target margin % on pricelist rules based on the vendor price",
    "description": """Pricelist Supplier Info Target Margin
=====================================

On a formula pricelist rule whose base is the vendor price (*Prices based on
supplier info*, OCA ``product_pricelist_supplierinfo``), a markup is entered as
a negative discount, which hides the margin it gives. This module adds a
**Target Margin (%)** to those rules: a margin on the sale price.

* The margin is the equivalent of the rule's discount:
  ``discount = -margin / (100 - margin) * 100``. A target margin of 38 % writes
  a discount of -61.29, so the sale price is the vendor price * 1.6129.
* The discount stays the stored value that prices are computed from, so
  installing the module changes no price, and existing rules show their margin
  at once (computed from their discount at install).
* The margin is kept as typed, with two decimals. The discount stays visible
  and editable; typing either one updates the other.
* A margin of 100 % or more is refused.
* Rules on other bases (cost, sales price, other pricelist) are unchanged.
""",
    "author": "Bemade Inc.",
    "website": "https://www.bemade.org",
    "category": "Sales/Sales",
    "license": "LGPL-3",
    "depends": [
        "product_pricelist_supplierinfo",
    ],
    "data": [
        "views/product_pricelist_item_views.xml",
    ],
    "installable": True,
    "auto_install": False,
}
