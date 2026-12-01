{
    "name": "Move Stock to Another Product: Data Cleaning Guard",
    "version": "19.0.1.0.0",
    "summary": "Data Cleaning refuses to merge products that still have stock or open documents",
    "description": """
Move Stock to Another Product: Data Cleaning Guard
==================================================

Data Cleaning's *Merge* (enterprise ``data_cleaning``) rewrites every reference
from the merged records to the kept one, without revaluing anything. On a
product that still has stock, it leaves the quantity and its value behind on
the archived duplicate (or merges stock moves without revaluation).

With this bridge, a Data Cleaning merge of products or product variants is
refused when a product being merged away still has stock on hand, open stock
moves, or another open document (manufacturing or repair order, confirmed
order not fully delivered or received...). The message points to the
*Move stock to another product* tool, which moves the stock at its cost and
merges the duplicate safely.

Products with no stock and nothing open still merge through Data Cleaning as
before. Installed automatically with ``bemade_product_merge`` and
``data_cleaning``.
""",
    "category": "Inventory/Inventory",
    "author": "Bemade Inc.",
    "maintainer": "Denis Durepos <denis@bemade.org>",
    "website": "https://www.bemade.org",
    "license": "LGPL-3",
    "depends": ["bemade_product_merge", "data_cleaning"],
    "data": [],
    "installable": True,
    "application": False,
    "auto_install": True,
}
