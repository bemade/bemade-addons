# Copyright 2026 Bemade Inc.
# License LGPL-3 - See https://www.gnu.org/licenses/lgpl-3.0.html
{
    "name": "Pricelist on Supplier Info - Ignore Purchase Agreements",
    "version": "18.0.1.0.0",
    "summary": "Pricelist rules based on the vendor price never start from a "
    "price copied from a purchase agreement.",
    "description": """Pricelist on Supplier Info - Ignore Purchase Agreements
=======================================================

Glue between ``product_pricelist_supplierinfo`` and ``purchase_requisition``.

Confirming a blanket order copies each of its lines into a vendor price. A
pricelist rule based on the vendor price (``base = supplierinfo``) then picks
those copies up like any other vendor price, so a negotiated agreement price,
often struck for one end customer, ends up driving the sale price of every
customer on that pricelist.

With this module installed, such a rule skips vendor prices copied from a
purchase agreement and starts from the regular vendor price. When the product
has no regular vendor price, the rule behaves as it does for any product with
no vendor price.

Opt-in: it changes the prices the rule computes, so it is installed by the
modules that want it, not automatically.
""",
    "author": "Bemade Inc.",
    "website": "https://www.bemade.org",
    "license": "LGPL-3",
    "category": "Sales/Sales",
    "depends": ["product_pricelist_supplierinfo", "purchase_requisition"],
    "data": [],
    "installable": True,
    "auto_install": False,
}
