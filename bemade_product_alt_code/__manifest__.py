{
    "name": "Alternate Part Numbers",
    "version": "19.0.1.0.0",
    "summary": "Several alternate part numbers per product, each with its own "
    "description, usable on quotation lines",
    "description": """
Alternate Part Numbers
======================

One stocked product is often quoted under different part numbers depending on
where the request comes from (a drawing number, another manufacturer's
number...). Each of those numbers should bring its own description to the
quotation.

Features
--------

* **Alternate part numbers on products**: a product variant carries any number
  of alternate part numbers. Each one has an optional *label* (where the number
  comes from) and an optional, translatable *description*. They are edited on
  the variant form, and on the product form when the product has a single
  variant.
* **Uniqueness**: a part number is unique among active numbers, without regard
  to case. An archived number can be reused.
* **Search**: typing an alternate part number in any product field (including
  the Product column of a quotation line) finds the product. The Products
  search views have an *Alternate part number* filter.
* **Part number on sale order lines**: a *Part number* column (optional) on
  quotation lines. Choosing a part number sets the product and the line
  description to ``[<part number>] <description>``; when the part number has no
  description, the product's own description is used after the bracketed
  number. Changing the product clears the part number; clearing the part number
  restores the standard description.
* The description follows the line to the quotation PDF and to the invoice
  through the standard line description.
""",
    "category": "Sales/Sales",
    "author": "Bemade Inc.",
    "maintainer": "Denis Durepos <denis@bemade.org>",
    "website": "https://www.bemade.org",
    "license": "LGPL-3",
    "depends": ["sale"],
    "data": [
        "security/ir.model.access.csv",
        "views/product_alt_code_views.xml",
        "views/product_views.xml",
        "views/sale_order_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
