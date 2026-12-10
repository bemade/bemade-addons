# Copyright 2026 Bemade Inc.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl.html).
from odoo import fields, models


class DeliveryFreightcomService(models.Model):
    _name = "delivery.freightcom.service"
    _description = "Freightcom Service"
    _order = "carrier_name, service_name"
    _rec_names_search = ["carrier_name", "service_name", "service_code"]

    carrier_id = fields.Many2one(
        "delivery.carrier", string="Shipping Method", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(related="carrier_id.company_id", store=True)
    service_code = fields.Char("Freightcom Service ID", required=True, readonly=True)
    carrier_name = fields.Char("Carrier", readonly=True)
    service_name = fields.Char("Service", readonly=True)
    allowed = fields.Boolean(
        help="Only allowed services are quoted and booked through Freightcom."
    )
    active = fields.Boolean(default=True)

    _sql_constraints = [
        (
            "service_code_uniq",
            "unique(carrier_id, service_code)",
            "A Freightcom service is listed once per carrier.",
        )
    ]

    def _compute_display_name(self):
        for service in self:
            service.display_name = " ".join(
                filter(None, [service.carrier_name, service.service_name])
            ) or service.service_code
