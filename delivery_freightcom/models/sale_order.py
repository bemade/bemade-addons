# Copyright 2026 Bemade Inc.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl.html).
from odoo import fields, models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    freightcom_service_id = fields.Many2one(
        "delivery.freightcom.service",
        string="Freightcom Service",
        copy=False,
        readonly=True,
        help="Service chosen in the shipping method dialog; the delivery books this service.",
    )
    freightcom_quoted_price = fields.Monetary("Freightcom Quote", copy=False, readonly=True)
    freightcom_transit_days = fields.Integer("Transit Days", copy=False, readonly=True)

    def _prepare_delivery_line_vals(self, carrier, price_unit):
        values = super()._prepare_delivery_line_vals(carrier, price_unit)
        if (
            carrier.delivery_type == "freightcom"
            and self.freightcom_service_id
            and not carrier.product_id.description_sale
        ):
            values["name"] = f"{carrier.name}: {self.freightcom_service_id.display_name}"
        return values
