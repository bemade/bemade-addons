# Copyright 2026 Bemade Inc.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl.html).
from odoo import api, fields, models

FREIGHTCOM_STATES = [
    ("draft", "Booking"),
    ("waiting-for-transit", "Waiting for pickup"),
    ("in-transit", "In transit"),
    ("delivered", "Delivered"),
    ("exception", "Exception"),
    ("missing", "Missing"),
    ("cancelled", "Cancelled"),
]


class StockPicking(models.Model):
    _inherit = "stock.picking"

    freightcom_service_id = fields.Many2one(
        related="sale_id.freightcom_service_id", store=True, string="Freightcom Service"
    )
    freightcom_shipment_id = fields.Char("Freightcom Shipment", copy=False, readonly=True)
    freightcom_state = fields.Selection(FREIGHTCOM_STATES, "Freightcom Status", copy=False, readonly=True)
    freightcom_tracking_url = fields.Char("Freightcom Tracking URL", copy=False, readonly=True)
    freightcom_last_event = fields.Char("Last Tracking Event", copy=False, readonly=True)
    freightcom_last_event_date = fields.Datetime("Last Event At", copy=False, readonly=True)
    freightcom_booked_date = fields.Date("Booked On", copy=False, readonly=True, index=True)
    freightcom_label_done = fields.Boolean(copy=False, readonly=True)
    freightcom_pickup_mode = fields.Selection(
        [("pre_scheduled", "Pickup already scheduled"), ("requested", "Request a pickup")],
        "Pickup",
        copy=False,
    )
    freightcom_pickup_date = fields.Date("Pickup Date", copy=False)
    freightcom_pickup_from = fields.Float("Pickup Ready From", copy=False)
    freightcom_pickup_until = fields.Float("Pickup Ready Until", copy=False)

    @api.depends("freightcom_tracking_url")
    def _compute_carrier_tracking_url(self):
        return super()._compute_carrier_tracking_url()

    def _freightcom_today_domain(self):
        """Other Freightcom shipments of the company booked today and still alive."""
        self.ensure_one()
        return [
            ("id", "!=", self.id),
            ("company_id", "=", self.company_id.id),
            ("freightcom_booked_date", "=", fields.Date.context_today(self)),
            ("freightcom_shipment_id", "!=", False),
            ("freightcom_state", "!=", "cancelled"),
        ]
