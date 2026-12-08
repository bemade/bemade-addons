# Copyright 2026 Bemade Inc.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl.html).
from odoo import _, fields, models


class ChooseDeliveryCarrier(models.TransientModel):
    _inherit = "choose.delivery.carrier"

    freightcom_rate_line_ids = fields.One2many(
        "choose.delivery.carrier.freightcom.rate", "wizard_id", string="Freightcom Quotes"
    )
    freightcom_service_id = fields.Many2one("delivery.freightcom.service", string="Freightcom Service")

    def _get_delivery_rate(self):
        if self.carrier_id.delivery_type != "freightcom":
            return super()._get_delivery_rate()
        carrier = self.carrier_id.with_context(
            order_weight=self.total_weight,
            freightcom_service_id=self.freightcom_service_id.id,
        )
        vals = carrier.rate_shipment(self.order_id)
        if not vals.get("success"):
            self.freightcom_rate_line_ids = [fields.Command.clear()]
            return {"error_message": vals["error_message"]}
        self.delivery_message = vals.get("warning_message", False)
        self.delivery_price = vals["price"]
        self.display_price = vals["carrier_price"]
        self.freightcom_service_id = vals["freightcom_service_id"]
        self.freightcom_rate_line_ids = [fields.Command.clear()] + [
            fields.Command.create(
                {
                    "service_id": quote["service_id"],
                    "price": quote["price"],
                    "carrier_price": quote["carrier_price"],
                    "transit_days": quote["transit_days"],
                    "selected": quote["service_id"] == vals["freightcom_service_id"],
                }
            )
            for quote in vals["freightcom_quotes"]
        ]
        return {"no_rate": vals.get("no_rate", False)}

    def _freightcom_reopen(self):
        return {
            "name": _("Add a shipping method"),
            "type": "ir.actions.act_window",
            "view_mode": "form",
            "res_model": "choose.delivery.carrier",
            "res_id": self.id,
            "target": "new",
        }

    def button_confirm(self):
        if self.carrier_id.delivery_type == "freightcom":
            selected = self.freightcom_rate_line_ids.filtered("selected")[:1]
            self.order_id.write(
                {
                    "freightcom_service_id": self.freightcom_service_id.id,
                    "freightcom_quoted_price": selected.price,
                    "freightcom_transit_days": selected.transit_days,
                }
            )
        else:
            self.order_id.write(
                {
                    "freightcom_service_id": False,
                    "freightcom_quoted_price": 0.0,
                    "freightcom_transit_days": 0,
                }
            )
        return super().button_confirm()


class ChooseDeliveryCarrierFreightcomRate(models.TransientModel):
    _name = "choose.delivery.carrier.freightcom.rate"
    _description = "Freightcom Quote"
    _order = "price, id"

    wizard_id = fields.Many2one("choose.delivery.carrier", required=True, ondelete="cascade")
    service_id = fields.Many2one(
        "delivery.freightcom.service", string="Freightcom Service", required=True, readonly=True
    )
    carrier_name = fields.Char(related="service_id.carrier_name")
    service_name = fields.Char(related="service_id.service_name")
    transit_days = fields.Integer(readonly=True)
    price = fields.Float(readonly=True)
    carrier_price = fields.Float(readonly=True)
    currency_id = fields.Many2one(related="wizard_id.currency_id")
    selected = fields.Boolean(readonly=True)

    def action_select(self):
        self.ensure_one()
        wizard = self.wizard_id
        wizard.freightcom_rate_line_ids.selected = False
        self.selected = True
        wizard.write(
            {
                "freightcom_service_id": self.service_id.id,
                "delivery_price": self.price,
                "display_price": self.carrier_price,
                "delivery_message": False,
            }
        )
        return wizard._freightcom_reopen()
