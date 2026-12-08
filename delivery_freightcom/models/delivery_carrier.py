# Copyright 2026 Bemade Inc.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl.html).
import logging
import re
from datetime import datetime, timezone

from markupsafe import Markup

from odoo import _, fields, models
from odoo.exceptions import UserError

from . import freightcom_request
from .freightcom_request import FreightcomRequest

_logger = logging.getLogger(__name__)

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
    freightcom_package_type_id = fields.Many2one(
        "stock.package.type",
        string="Freightcom Default Package",
        domain=[("package_carrier_type", "=", "none")],
        help="Dimensions sent for products that are not in a package.",
    )
    freightcom_receiving_from = fields.Float(
        "Receiving From", default=9.0, help="Hour the recipient starts receiving."
    )
    freightcom_receiving_until = fields.Float(
        "Receiving Until", default=17.0, help="Hour the recipient stops receiving."
    )
    freightcom_label_size = fields.Selection(
        [("letter", "Letter"), ("a6", "4 x 6 in (A6)")],
        string="Label Size",
        default="letter",
        required=True,
    )
    freightcom_pickup_from = fields.Float(
        "Pickup Ready From", default=9.0, help="Default start of the pickup window."
    )
    freightcom_pickup_until = fields.Float(
        "Pickup Ready Until", default=16.0, help="Default end of the pickup window."
    )
    freightcom_signature = fields.Selection(
        [
            ("not-required", "Not required"),
            ("required", "Required"),
            ("adult-required", "Adult signature"),
        ],
        string="Signature",
        default="not-required",
        required=True,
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

    # ------------------------------------------------------------------
    # Payload building
    # ------------------------------------------------------------------

    @staticmethod
    def _freightcom_time(hour_float):
        hours = int(hour_float)
        minutes = int(round((hour_float - hours) * 60))
        if minutes == 60:
            hours, minutes = hours + 1, 0
        return {"hour": hours, "minute": minutes}

    @staticmethod
    def _freightcom_date(date):
        return {"year": date.year, "month": date.month, "day": date.day}

    def _freightcom_check_domestic(self, *partners):
        for partner in partners:
            if partner.country_id.code != "CA":
                raise UserError(
                    _(
                        "Freightcom shipping is set up for Canada only: %(partner)s is in %(country)s.",
                        partner=partner.display_name,
                        country=partner.country_id.name or _("an unknown country"),
                    )
                )

    def _freightcom_establishment(self, partner):
        commercial = partner.commercial_partner_id
        postal_code = (partner.zip or "").upper()
        if partner.country_id.code == "CA":
            postal_code = re.sub(r"\s+", "", postal_code)
        values = {
            "name": (commercial.name or partner.name or "")[:100],
            "address": {
                "address_line_1": partner.street or "",
                "address_line_2": partner.street2 or "",
                "city": partner.city or "",
                "region": partner.state_id.code or "",
                "country": partner.country_id.code or "",
                "postal_code": postal_code,
            },
            "residential": not commercial.is_company,
            "contact_name": partner.name if partner.name != commercial.name else "",
        }
        phone = partner.phone or partner.mobile or commercial.phone
        if phone:
            values["phone_number"] = {"number": phone}
        email = partner.email or commercial.email
        if email:
            values["email_addresses"] = [email]
        return values

    def _freightcom_destination(self, partner):
        values = self._freightcom_establishment(partner)
        values.update(
            {
                "ready_at": self._freightcom_time(self.freightcom_receiving_from),
                "ready_until": self._freightcom_time(self.freightcom_receiving_until),
                "signature_requirement": self.freightcom_signature,
            }
        )
        return values

    def _freightcom_units(self):
        weight_unit = self.env["product.template"]._get_weight_uom_name_from_ir_config_parameter()
        length_unit = self.env["product.template"]._get_length_uom_name_from_ir_config_parameter()
        weight_map = {"kg": "kg", "lb": "lb", "lbs": "lb", "g": "g", "oz": "oz"}
        length_map = {"mm": "mm", "cm": "cm", "m": "m", "in": "in", "ft": "ft"}
        if weight_unit not in weight_map or length_unit not in length_map:
            raise UserError(
                _(
                    "Freightcom cannot use the units %(weight)s / %(length)s.",
                    weight=weight_unit,
                    length=length_unit,
                )
            )
        return weight_map[weight_unit], length_map[length_unit]

    def _freightcom_packages(self, packages, description):
        weight_unit, length_unit = self._freightcom_units()
        result = []
        for package in packages:
            result.append(
                {
                    "description": (package.name or description or "Goods")[:100],
                    "measurements": {
                        "weight": {"unit": weight_unit, "value": round(package.weight, 3)},
                        "cuboid": {
                            "unit": length_unit,
                            "l": package.dimension["length"],
                            "w": package.dimension["width"],
                            "h": package.dimension["height"],
                        },
                    },
                }
            )
        return result

    def _freightcom_origin_partner(self, warehouse, company):
        return warehouse.partner_id or company.partner_id

    def _freightcom_allowed_services(self):
        services = self.freightcom_service_ids.filtered("allowed")
        if not services:
            raise UserError(
                _(
                    "No Freightcom service is allowed on carrier %s. Synchronise the services "
                    "and allow at least one.",
                    self.name,
                )
            )
        return services

    def _freightcom_rate_payload(self, order):
        origin = self._freightcom_origin_partner(order.warehouse_id, order.company_id)
        destination = order.partner_shipping_id
        self._freightcom_check_domestic(origin, destination)
        if not self.freightcom_package_type_id:
            raise UserError(_("Set a Freightcom default package on carrier %s.", self.name))
        packages = self._get_packages_from_order(order, self.freightcom_package_type_id)
        return {
            "services": self._freightcom_allowed_services().mapped("service_code"),
            "details": {
                "origin": self._freightcom_establishment(origin),
                "destination": self._freightcom_destination(destination),
                "expected_ship_date": self._freightcom_date(fields.Date.context_today(self)),
                "packaging_type": "package",
                "packaging_properties": {
                    "packages": self._freightcom_packages(packages, order.name),
                },
            },
        }

    # ------------------------------------------------------------------
    # Rating
    # ------------------------------------------------------------------

    @staticmethod
    def _freightcom_cents(money):
        return int((money or {}).get("value") or 0)

    def _freightcom_quotes(self, rates, order):
        """Allowed quotes, priced (base + surcharges) in the order currency, cheapest first."""
        services = {s.service_code: s for s in self.freightcom_service_ids.filtered("allowed")}
        company = order.company_id
        date = order.date_order or fields.Date.context_today(self)
        quotes = []
        for rate in rates:
            service = services.get(rate.get("service_id"))
            if not service:
                continue
            base = rate.get("base") or rate.get("total") or {}
            cents = self._freightcom_cents(base) + sum(
                self._freightcom_cents(s.get("amount")) for s in rate.get("surcharges") or []
            )
            currency = self.env["res.currency"].with_context(active_test=False).search(
                [("name", "=", base.get("currency") or company.currency_id.name)], limit=1
            )
            if not currency:
                continue
            amount = cents / 100.0
            if currency != order.currency_id:
                amount = currency._convert(amount, order.currency_id, company, date)
            quotes.append(
                {
                    "service_id": service.id,
                    "price": amount,
                    "transit_days": 0 if rate.get("transit_time_not_available") else rate.get("transit_time_days") or 0,
                }
            )
        return sorted(quotes, key=lambda q: q["price"])

    def freightcom_rate_shipment(self, order):
        try:
            payload = self._freightcom_rate_payload(order)
            rates = self._freightcom().rate(payload)
        except UserError as err:
            return {"success": False, "price": 0.0, "error_message": str(err), "warning_message": False}
        quotes = self._freightcom_quotes(rates, order)
        if not quotes:
            return {
                "success": False,
                "price": 0.0,
                "error_message": _("Freightcom returned no quote for the allowed services."),
                "warning_message": False,
            }
        preferred = self.env["delivery.freightcom.service"].browse(
            self.env.context.get("freightcom_service_id") or order.freightcom_service_id.id
        )
        chosen = next((q for q in quotes if q["service_id"] == preferred.id), None)
        warning = False
        if preferred and not chosen:
            warning = _(
                "Freightcom no longer offers %(old)s for this order; the cheapest service was used instead.",
                old=preferred.display_name,
            )
        chosen = chosen or quotes[0]
        return {
            "success": True,
            "price": chosen["price"],
            "error_message": False,
            "warning_message": warning,
            "freightcom_quotes": quotes,
            "freightcom_service_id": chosen["service_id"],
        }

    def _freightcom_final_price(self, order, price):
        """Same steps as the native rate_shipment applies to a provider's price:
        tax-included product price, margins, then free over an amount."""
        company = self.company_id or order.company_id or self.env.company
        price = self.product_id._get_tax_included_unit_price(
            company,
            company.currency_id,
            order.date_order,
            "sale",
            fiscal_position=order.fiscal_position_id,
            product_price_unit=price,
            product_currency=company.currency_id,
        )
        carrier_price = self.with_context(order=order)._apply_margins(price)
        final = carrier_price
        if self.free_over and self._compute_currency(
            order, order._compute_amount_total_without_delivery(), "pricelist_to_company"
        ) >= self.amount:
            final = 0.0
        return final, carrier_price

    def rate_shipment(self, order):
        res = super().rate_shipment(order)
        if self.delivery_type == "freightcom" and res.get("freightcom_quotes"):
            for quote in res["freightcom_quotes"]:
                quote["price"], quote["carrier_price"] = self._freightcom_final_price(
                    order, quote["price"]
                )
        return res

    # ------------------------------------------------------------------
    # Booking
    # ------------------------------------------------------------------

    def _freightcom_unique_id(self, picking):
        """Fixed per delivery: a retry (e.g. after a rollback) gets the same shipment back."""
        uuid = self.env["ir.config_parameter"].sudo().get_param("database.uuid")
        return f"odoo-{uuid}-picking-{picking.id}"

    def _freightcom_check_company(self, records):
        for record in records:
            if self.company_id and record.company_id != self.company_id:
                raise UserError(
                    _(
                        "Carrier %(carrier)s belongs to %(company)s and cannot ship %(record)s.",
                        carrier=self.name,
                        company=self.company_id.name,
                        record=record.display_name,
                    )
                )

    def _freightcom_pickup_defaults(self, picking):
        """Pickup already scheduled when a shipment with the same underlying carrier
        was booked today through Freightcom; otherwise request one."""
        today = fields.Date.context_today(self)
        values = {
            "freightcom_pickup_date": today,
            "freightcom_pickup_from": self.freightcom_pickup_from,
            "freightcom_pickup_until": self.freightcom_pickup_until,
        }
        same_carrier = self.env["stock.picking"].search_count(
            picking._freightcom_today_domain()
            + [("freightcom_service_id.carrier_name", "=", picking.freightcom_service_id.carrier_name)],
            limit=1,
        )
        values["freightcom_pickup_mode"] = "pre_scheduled" if same_carrier else "requested"
        return values

    def _freightcom_pickup_payload(self, picking):
        if picking.freightcom_pickup_mode == "pre_scheduled":
            return {"pre_scheduled_pickup": True}
        origin = self._freightcom_origin_partner(picking.picking_type_id.warehouse_id, picking.company_id)
        values = {
            "pre_scheduled_pickup": False,
            "date": self._freightcom_date(picking.freightcom_pickup_date or fields.Date.context_today(self)),
            "ready_at": self._freightcom_time(picking.freightcom_pickup_from),
            "ready_until": self._freightcom_time(picking.freightcom_pickup_until),
            "contact_name": origin.name or picking.company_id.name,
        }
        phone = origin.phone or picking.company_id.phone
        if phone:
            values["contact_phone_number"] = {"number": phone}
        return values

    def _freightcom_shipment_payload(self, picking):
        origin = self._freightcom_origin_partner(picking.picking_type_id.warehouse_id, picking.company_id)
        destination = picking.partner_id
        self._freightcom_check_domestic(origin, destination)
        if not self.freightcom_package_type_id:
            raise UserError(_("Set a Freightcom default package on carrier %s.", self.name))
        payment_method = self.sudo().freightcom_payment_method_id
        if not payment_method:
            raise UserError(
                _("Set the Freightcom payment method on carrier %s (« Test connection » can fill it).", self.name)
            )
        packages = self._get_packages_from_picking(picking, self.freightcom_package_type_id)
        ship_date = max(fields.Date.context_today(self), picking.freightcom_pickup_date or fields.Date.context_today(self))
        return {
            "unique_id": self._freightcom_unique_id(picking),
            "payment_method_id": payment_method,
            "service_id": picking.freightcom_service_id.service_code,
            "details": {
                "origin": self._freightcom_establishment(origin),
                "destination": self._freightcom_destination(destination),
                "expected_ship_date": self._freightcom_date(ship_date),
                "packaging_type": "package",
                "packaging_properties": {
                    "packages": self._freightcom_packages(packages, picking.name),
                },
                "reference_codes": [picking.name] + ([picking.sale_id.name] if picking.sale_id else []),
            },
            "pickup_details": self._freightcom_pickup_payload(picking),
        }

    def _freightcom_booked_cost(self, picking, shipment):
        """Cost of the booked rate (base + surcharges) in the company currency."""
        booked = (shipment or {}).get("rate") or {}
        base = booked.get("base") or booked.get("total")
        if not base:
            return picking.sale_id.freightcom_quoted_price
        cents = self._freightcom_cents(base) + sum(
            self._freightcom_cents(s.get("amount")) for s in booked.get("surcharges") or []
        )
        currency = self.env["res.currency"].with_context(active_test=False).search(
            [("name", "=", base.get("currency"))], limit=1
        ) or picking.company_id.currency_id
        return currency._convert(
            cents / 100.0, picking.company_id.currency_id, picking.company_id, fields.Date.context_today(self)
        )

    def _freightcom_attach_label(self, picking, shipment, client):
        labels = [label for label in shipment.get("labels") or [] if label.get("format") == "pdf" and label.get("url")]
        if not labels:
            return self.env["ir.attachment"]
        label = next((lab for lab in labels if lab.get("size") == self.freightcom_label_size), labels[0])
        content = client.download(label["url"])
        reference = shipment.get("primary_tracking_number") or shipment.get("id")
        return self.env["ir.attachment"].create(
            {
                "name": f"{self._get_delivery_label_prefix()}-{reference}.pdf",
                "raw": content,
                "res_model": "stock.picking",
                "res_id": picking.id,
                "mimetype": "application/pdf",
            }
        )

    def _freightcom_apply_shipment(self, picking, shipment, client, set_reference=False):
        """Store what a booked shipment returns; return its tracking number."""
        tracking = shipment.get("primary_tracking_number") or ",".join(shipment.get("tracking_numbers") or [])
        values = {
            "freightcom_state": shipment.get("state") or "waiting-for-transit",
            "freightcom_tracking_url": shipment.get("tracking_url") or False,
        }
        if set_reference and tracking:
            values["carrier_tracking_ref"] = tracking
        picking.write(values)
        label = self.env["ir.attachment"]
        if not picking.freightcom_label_done:
            label = self._freightcom_attach_label(picking, shipment, client)
            picking.freightcom_label_done = bool(label)
        if label:
            picking.message_post(
                body=_("Freightcom label for shipment %s.", tracking or shipment.get("id")),
                attachment_ids=label.ids,
            )
        return tracking or False

    def freightcom_send_shipping(self, pickings):
        client = self._freightcom()
        results = []
        for picking in pickings:
            self._freightcom_check_company(picking)
            if not picking.freightcom_service_id:
                raise UserError(
                    _(
                        "No Freightcom service is chosen on %s. Choose one with « Add shipping » on the order.",
                        picking.sale_id.name or picking.name,
                    )
                )
            if not picking.freightcom_pickup_mode:
                picking.write(self._freightcom_pickup_defaults(picking))
            shipment_id, previously_created = client.book(self._freightcom_shipment_payload(picking))
            if previously_created:
                _logger.info("Freightcom returned existing shipment %s for %s", shipment_id, picking.name)
            picking.write(
                {
                    "freightcom_shipment_id": shipment_id,
                    "freightcom_booked_date": fields.Date.context_today(self),
                    "freightcom_state": "draft",
                }
            )
            shipment = client.shipment(shipment_id, budget=freightcom_request.BOOKING_BUDGET)
            tracking = False
            if shipment:
                tracking = self._freightcom_apply_shipment(picking, shipment, client)
            else:
                picking.message_post(
                    body=Markup("<p>%s</p>")
                    % _(
                        "Freightcom is still booking shipment %s. Use « Update tracking » in a "
                        "moment to get the tracking number and the label.",
                        shipment_id,
                    )
                )
            results.append(
                {"exact_price": self._freightcom_booked_cost(picking, shipment), "tracking_number": tracking}
            )
        return results

    def freightcom_get_tracking_link(self, picking):
        return picking.freightcom_tracking_url or False

    # ------------------------------------------------------------------
    # Tracking and cancel
    # ------------------------------------------------------------------

    def _freightcom_last_event(self, events):
        dated = [e for e in events if e.get("when")]
        if not dated:
            return False, False
        event = max(dated, key=lambda e: e["when"])
        where = event.get("where") or {}
        place = ", ".join(filter(None, [where.get("city"), where.get("region")]))
        text = " — ".join(filter(None, [event.get("message") or event.get("type"), place]))
        try:
            when = datetime.fromisoformat(event["when"].replace("Z", "+00:00"))
        except ValueError:
            return text, False
        if when.tzinfo:
            when = when.astimezone(timezone.utc).replace(tzinfo=None)
        return text, when

    def _freightcom_refresh(self, picking):
        self._freightcom_check_company(picking)
        if not picking.freightcom_shipment_id:
            raise UserError(_("%s has no Freightcom shipment to track.", picking.name))
        client = self._freightcom()
        shipment = client.shipment(picking.freightcom_shipment_id)
        if not shipment:
            picking.message_post(
                body=_("Freightcom is still booking shipment %s.", picking.freightcom_shipment_id)
            )
            return
        self._freightcom_apply_shipment(
            picking, shipment, client, set_reference=not picking.carrier_tracking_ref
        )
        text, when = self._freightcom_last_event(client.tracking_events(picking.freightcom_shipment_id))
        if text:
            picking.write({"freightcom_last_event": text, "freightcom_last_event_date": when})

    def freightcom_cancel_shipment(self, pickings):
        client = self._freightcom()
        for picking in pickings:
            self._freightcom_check_company(picking)
            if not picking.freightcom_shipment_id:
                continue
            client.cancel(picking.freightcom_shipment_id)
            picking.message_post(
                body=_("Freightcom shipment %s cancelled.", picking.freightcom_shipment_id)
            )
            picking.write(
                {
                    "freightcom_shipment_id": False,
                    "freightcom_tracking_url": False,
                    "freightcom_state": "cancelled",
                    "freightcom_last_event": False,
                    "freightcom_last_event_date": False,
                    "freightcom_label_done": False,
                }
            )
