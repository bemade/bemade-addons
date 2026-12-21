# Copyright 2026 Bemade Inc. (https://www.bemade.org)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)

{
    "name": "Vendor Price Increase",
    "version": "18.0.1.0.0",
    "category": "Inventory/Purchase",
    "summary": "Raise a vendor's prices by a percentage from a start date, "
    "with a preview",
    "description": """
Vendor Price Increase
=====================

Raise a vendor's prices by a percentage from a start date, when the vendor
announces an increase without sending a new price list.

* Choose the vendor, the percentage, the start date and, optionally, product
  categories (their child categories included). Without a category, every
  price of the vendor is raised.
* A preview lists each price in force at the start date with its new value,
  before anything is written.
* On confirmation, each price ends the day before the start date and a raised
  copy starts on it. Quantity breaks, discount, vendor product code and name,
  lead time, currency and sequence are kept: the list price rises, so the net
  price rises by the same percentage.
* When several prices are in force for one product and quantity, the one Odoo
  would buy at is raised and the others end.
* Never changed: prices copied from a purchase agreement, zero prices, prices
  of another partner, and prices that already have a newer one starting on or
  after the start date. Running it twice for the same date raises nothing
  twice.
* Prices with no start date, or that started more than a year before the
  start date, are marked in the preview and can be left out.
* Each increase is kept as a record, with its lines.
""",
    "author": "Bemade Inc.",
    "maintainers": ["mdurepos"],
    "website": "https://www.bemade.org",
    "license": "LGPL-3",
    "depends": ["purchase"],
    "data": [
        "security/ir.model.access.csv",
        "views/vendor_price_increase_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "vendor_price_increase/static/tests/tours/vendor_price_increase_flow.steps.js",
            "vendor_price_increase/static/tests/tours/vendor_price_increase_flow.tour.js",
        ],
    },
    "installable": True,
    "application": False,
}
