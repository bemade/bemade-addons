{
    "name": "Freightcom Shipping",
    "version": "18.0.1.0.0",
    "summary": "Rate, book, track and cancel shipments through Freightcom",
    "description": """
Freightcom Shipping
===================

Adds **Freightcom** as a delivery carrier provider, built on Odoo's standard
carrier hooks and Freightcom's public Customer API (v2).

Freightcom is a broker: one account quotes many carriers and services.

* **Services**: a button on the carrier synchronises the account's services.
  Only the services marked *Allowed* are ever quoted.
* **Rating**: the *Add a shipping method* dialog lists every quote Freightcom
  returns, cheapest first and preselected. The chosen service and its price
  are stored on the sales order, and the delivery books that same service.
* **Booking**: on validation of the delivery, through the standard send
  flow. A dialog first shows the day's other Freightcom shipments and their
  carriers, and proposes whether a pickup is already scheduled or must be
  requested. Each delivery books under a fixed unique id, so a retry never
  books a second shipment.
* **Label**: the PDF label Freightcom returns is attached to the delivery.
* **Tracking**: the tracking number fills the delivery's tracking reference;
  *Update tracking* refreshes the shipment state and last event.
* **Cancel**: cancels the shipment at Freightcom and clears its tracking data.

Safety: test environment unless the carrier is switched to production;
database copies are neutralised (key blanked, test mode). The API key is
visible to Inventory administrators only, never logged, and every call has a
timeout.

Domestic (Canadian) parcel shipments in this version: no pallets/LTL, no
customs.
""",
    "category": "Inventory/Delivery",
    "author": "Bemade Inc.",
    "website": "https://www.bemade.org",
    "license": "LGPL-3",
    "depends": [
        "stock_delivery",
        "sale_stock",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/delivery_carrier_views.xml",
        "views/sale_order_views.xml",
        "views/stock_picking_views.xml",
        "wizard/choose_delivery_carrier_views.xml",
        "wizard/freightcom_pickup_wizard_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
