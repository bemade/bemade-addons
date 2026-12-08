# Copyright 2026 Bemade Inc.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl.html).
from odoo import api, fields, models
from odoo.fields import Command


class FreightcomPickupWizard(models.TransientModel):
    _name = "freightcom.pickup.wizard"
    _description = "Freightcom Pickup"

    line_ids = fields.One2many("freightcom.pickup.wizard.line", "wizard_id", string="Deliveries")
    today_picking_ids = fields.Many2many(
        "stock.picking",
        compute="_compute_today_picking_ids",
        string="Already booked today",
    )

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if "line_ids" in fields_list:
            pickings = self.env["stock.picking"].browse(self.env.context.get("freightcom_pickup_picking_ids") or [])
            lines = []
            for picking in pickings:
                defaults = picking.carrier_id._freightcom_pickup_defaults(picking)
                lines.append(
                    Command.create(
                        {
                            "picking_id": picking.id,
                            "pickup_mode": defaults["freightcom_pickup_mode"],
                            "pickup_date": defaults["freightcom_pickup_date"],
                            "pickup_from": defaults["freightcom_pickup_from"],
                            "pickup_until": defaults["freightcom_pickup_until"],
                        }
                    )
                )
            values["line_ids"] = lines
        return values

    @api.depends("line_ids.picking_id")
    def _compute_today_picking_ids(self):
        Picking = self.env["stock.picking"]
        for wizard in self:
            pickings = wizard.line_ids.picking_id
            wizard.today_picking_ids = (
                Picking.search(pickings._freightcom_today_domain(include_cancelled=True), order="id")
                if pickings
                else Picking
            )

    def action_confirm(self):
        for line in self.line_ids:
            line.picking_id.write(
                {
                    "freightcom_pickup_mode": line.pickup_mode,
                    "freightcom_pickup_date": line.pickup_date,
                    "freightcom_pickup_from": line.pickup_from,
                    "freightcom_pickup_until": line.pickup_until,
                }
            )
        to_validate = self.env.context.get("button_validate_picking_ids")
        pickings = self.env["stock.picking"].browse(to_validate) if to_validate else self.line_ids.picking_id
        return pickings.with_context(freightcom_pickup_confirmed=True).button_validate()


class FreightcomPickupWizardLine(models.TransientModel):
    _name = "freightcom.pickup.wizard.line"
    _description = "Freightcom Pickup Line"

    wizard_id = fields.Many2one("freightcom.pickup.wizard", required=True, ondelete="cascade")
    picking_id = fields.Many2one("stock.picking", string="Delivery", required=True, readonly=True)
    partner_id = fields.Many2one(related="picking_id.partner_id")
    service_id = fields.Many2one(related="picking_id.freightcom_service_id")
    pickup_mode = fields.Selection(
        [("pre_scheduled", "Pickup already scheduled"), ("requested", "Request a pickup")],
        string="Pickup",
        required=True,
    )
    pickup_date = fields.Date()
    pickup_from = fields.Float("Ready From")
    pickup_until = fields.Float("Ready Until")
