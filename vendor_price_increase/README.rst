=====================
Vendor Price Increase
=====================

.. |badge1| image:: https://img.shields.io/badge/maturity-Beta-yellow.png
    :target: https://odoo-community.org/page/development-status
    :alt: Beta
.. |badge2| image:: https://img.shields.io/badge/licence-LGPL--3-blue.png
    :target: http://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3

|badge1| |badge2|

When a vendor announces a price increase without sending a new price list,
this module raises the vendor's prices by a percentage from a start date, the
way a price list import would: the prices in force end the day before, and
raised copies start on the date.

Usage
=====

In *Purchase > Configuration > Vendor Price Increases* (purchase managers):

#. Click *New*, choose the vendor, the percentage and the start date.
   Optionally choose product categories (their child categories are
   included); without a category, every price of the vendor is raised.
#. Click *Preview*. Each price in force at the start date is listed: raised
   (with its new price), ended, or left out with the reason. Prices with no
   start date, or that started more than a year before the start date, are
   marked and counted; tick *Leave Out Undated Prices* or *Leave Out Old
   Prices* to keep them as they are.
#. Click *Confirm*. The increase is kept with its lines.

Rules
=====

* The raised copy keeps the quantity break, discount, vendor product code and
  name, lead time, currency, company, sequence and end date of the price it
  replaces. The list price rises and the discount stays, so the net price
  rises by the same percentage. Prices are rounded to the *Product Price*
  precision.
* When several prices are in force for one product and quantity break, the
  one Odoo would buy at (lowest net price in the company currency, then
  sequence) is raised and the others end.
* Never changed: prices copied from a purchase agreement, zero prices, prices
  of another partner (including the vendor's contacts), prices of another
  company, and prices that already have a newer one starting on or after the
  start date. Confirming twice for the same date raises nothing twice.
* Confirmation re-reads the prices, so a price changed after the preview is
  raised from its new value.

Credits
=======

Authors
-------

* Bemade Inc.

Maintainers
-----------

* `Marc Durepos <https://github.com/mdurepos>`_
