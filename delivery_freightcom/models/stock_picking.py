# Copyright 2026 Bemade Inc.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl.html).
from odoo import _, api, fields, models
from odoo.exceptions import UserError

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

    def action_freightcom_refresh(self):
        self.check_access("write")
        for picking in self:
            if picking.carrier_id.delivery_type != "freightcom":
                raise UserError(_("%s is not shipped with Freightcom.", picking.name))
            picking.carrier_id._freightcom_refresh(picking)
        return True

    def _freightcom_today_domain(self, include_cancelled=False):
        """Other Freightcom shipments of the same company booked today."""
        domain = [
            ("id", "not in", self.ids),
            ("company_id", "in", self.company_id.ids),
            ("freightcom_booked_date", "=", fields.Date.context_today(self)),
            ("freightcom_shipment_id", "!=", False),
        ]
        if not include_cancelled:
            domain.append(("freightcom_state", "!=", "cancelled"))
        return domain

    def _freightcom_will_book(self):
        """Mirror of the native condition under which validation sends to the shipper
        (stock_delivery ``_send_confirmation_email``)."""
        self.ensure_one()
        return (
            self.carrier_id.delivery_type == "freightcom"
            and self.carrier_id.integration_level == "rate_and_ship"
            and self.picking_type_code != "incoming"
            and self.picking_type_id.print_label
            and not self.carrier_tracking_ref
            and not self.freightcom_shipment_id
        )

    def _pre_action_done_hook(self):
        res = super()._pre_action_done_hook()
        if res is not True or self.env.context.get("freightcom_pickup_confirmed"):
            return res
        to_book = self.filtered(lambda p: p._freightcom_will_book())
        if not to_book:
            return res
        return {
            "name": _("Freightcom pickup"),
            "type": "ir.actions.act_window",
            "view_mode": "form",
            "res_model": "freightcom.pickup.wizard",
            "views": [(self.env.ref("delivery_freightcom.freightcom_pickup_wizard_form").id, "form")],
            "target": "new",
            "context": dict(self.env.context, freightcom_pickup_picking_ids=to_book.ids),
        }
