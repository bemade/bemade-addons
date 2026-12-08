# Copyright 2026 Bemade Inc.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl.html).
from odoo import _, fields, models

from .freightcom_request import FreightcomRequest

CREDENTIALS_GROUP = "stock.group_stock_manager"


class DeliveryCarrier(models.Model):
    _inherit = "delivery.carrier"

    delivery_type = fields.Selection(
        selection_add=[("freightcom", "Freightcom")],
        ondelete={"freightcom": lambda recs: recs.write({"delivery_type": "fixed", "fixed_price": 0})},
    )
    freightcom_api_key = fields.Char(
        "Freightcom API Key", groups=CREDENTIALS_GROUP, copy=False
    )
    freightcom_payment_method_id = fields.Char(
        "Freightcom Payment Method",
        groups=CREDENTIALS_GROUP,
        copy=False,
        help="Freightcom payment method id used to pay for bookings. "
        "« Test connection » fills it when the account has a single one.",
    )
    freightcom_service_ids = fields.One2many(
        "delivery.freightcom.service", "carrier_id", string="Freightcom Services"
    )

    def _freightcom(self):
        self.ensure_one()
        return FreightcomRequest(self)

    def action_freightcom_sync_services(self):
        self.ensure_one()
        remote = self._freightcom().services()
        Service = self.env["delivery.freightcom.service"].with_context(active_test=False)
        existing = {s.service_code: s for s in Service.search([("carrier_id", "=", self.id)])}
        seen = set()
        for row in remote:
            code = row.get("id")
            if not code:
                continue
            seen.add(code)
            vals = {
                "carrier_name": row.get("carrier_name"),
                "service_name": row.get("service_name"),
                "active": True,
            }
            if code in existing:
                existing[code].write(vals)
            else:
                Service.create({**vals, "carrier_id": self.id, "service_code": code})
        stale = [s for code, s in existing.items() if code not in seen]
        if stale:
            Service.browse([s.id for s in stale]).write({"active": False})
        return True

    def action_freightcom_test_connection(self):
        self.ensure_one()
        client = self._freightcom()
        services = client.services()
        methods = client.payment_methods()
        message = _("Connected to Freightcom: %s services available.", len(services))
        if len(methods) == 1 and not self.sudo().freightcom_payment_method_id:
            self.sudo().freightcom_payment_method_id = methods[0].get("id")
            message += " " + _("Payment method set to %s.", methods[0].get("label") or methods[0].get("id"))
        elif methods:
            listing = ", ".join(
                f"{m.get('label') or m.get('type')} ({m.get('id')})" for m in methods
            )
            message += " " + _("Payment methods on the account: %s", listing)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"type": "success", "title": _("Freightcom"), "message": message, "sticky": True},
        }
