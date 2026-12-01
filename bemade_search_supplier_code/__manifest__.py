{
    "name": "Bemade Search Supplier Code",
    "version": "19.0.1.1.0",
    "summary": "Search for products by supplier code",
    "sequence": 10,
    "description": """
Search products by vendor product code
======================================

Finds a product by the product code any of its vendors uses (the
« Vendor Product Code » on the product's Purchase tab), for example a
manufacturer part number, so users find the existing product instead of
creating a duplicate.

* ``Supplier Codes`` (stored on variants, searchable on variants and
  templates) holds the codes of every vendor line that applies to the
  product: lines set on the template apply to all its variants, lines set
  on a variant apply to that variant only.
* The generic product search (the « Product » search field, and every
  product dropdown such as quotation and sales order lines) also matches
  vendor product codes, whichever vendor they belong to.
* Purchase order lines too: a product is found by any vendor's code, not only
  the code of the order's vendor (owner decision 2026-11-30).
""",
    "category": "Inventory/Purchase",
    "author": "Bemade",
    "website": "https://www.bemade.org",
    "depends": ["purchase", "product"],
    "data": [
        "views/product_product_views.xml",
    ],
    "demo": [],
    "installable": True,
    "application": False,
    "auto_install": False,
    "license": "LGPL-3",
}
