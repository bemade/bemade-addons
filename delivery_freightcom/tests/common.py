import json
from contextlib import contextmanager
from unittest.mock import patch

from odoo import fields
from odoo.fields import Command
from odoo.tests import TransactionCase

API_KEY = "fc-secret-key-123"
REQUEST_PATH = "odoo.addons.delivery_freightcom.models.freightcom_request"


class FakeResponse:
    def __init__(self, status_code=200, payload=None, content=None):
        self.status_code = status_code
        self._payload = payload
        if content is None:
            content = b"" if payload is None else json.dumps(payload).encode()
        self.content = content
        self.text = content.decode(errors="replace") if isinstance(content, bytes) else ""

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


class FakeFreightcom:
    """Routes requests.request calls to canned responses, keyed by (method, path).

    A route value is a FakeResponse, a list of FakeResponses (consumed in order,
    the last one repeats), or an exception instance to raise.
    """

    def __init__(self, routes=None):
        self.routes = dict(routes or {})
        self.calls = []

    def __call__(self, method, url, **kwargs):
        self.calls.append({"method": method, "url": url, **kwargs})
        path = url.split(".com", 1)[-1] if "freightcom.com" in url else url
        route = self.routes.get((method, path))
        if route is None:
            return FakeResponse(404, {"message": f"no route {method} {path}"})
        if isinstance(route, list):
            response = route.pop(0) if len(route) > 1 else route[0]
        else:
            response = route
        if isinstance(response, Exception):
            raise response
        return response

    def calls_to(self, method, path):
        return [c for c in self.calls if c["method"] == method and c["url"].endswith(path)]


class FreightcomCommon(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.partner_id.write(
            {
                "street": "1 Main St",
                "city": "Montreal",
                "zip": "H2X 1Y4",
                "country_id": cls.env.ref("base.ca").id,
                "state_id": cls.env.ref("base.state_ca_qc").id,
                "phone": "514 555 0100",
            }
        )
        cls.delivery_product = cls.env["product.product"].create(
            {"name": "Freightcom transport", "type": "service"}
        )
        cls.carrier = cls.env["delivery.carrier"].create(
            {
                "name": "Freightcom",
                "delivery_type": "freightcom",
                "integration_level": "rate_and_ship",
                "product_id": cls.delivery_product.id,
                "freightcom_api_key": API_KEY,
                "freightcom_payment_method_id": "pm-1",
            }
        )
        cls.box = cls.env["stock.package.type"].create(
            {
                "name": "Box 20 cm",
                "packaging_length": 200,
                "width": 200,
                "height": 200,
                "package_carrier_type": "none",
            }
        )
        cls.carrier.freightcom_package_type_id = cls.box

    @contextmanager
    def fake_freightcom(self, routes=None):
        fake = FakeFreightcom(routes)
        with patch(f"{REQUEST_PATH}.requests.request", side_effect=fake), patch(
            f"{REQUEST_PATH}.time.sleep"
        ):
            yield fake


def money(cents, currency="CAD"):
    return {"currency": currency, "value": str(cents)}


def rate(code, carrier, service, base, surcharges=0, taxes=0, days=2, currency="CAD"):
    return {
        "service_id": code,
        "carrier_name": carrier,
        "service_name": service,
        "base": money(base, currency),
        "surcharges": [{"type": "fuel", "amount": money(surcharges, currency)}] if surcharges else [],
        "taxes": [{"type": "gst", "amount": money(taxes, currency)}] if taxes else [],
        "total": money(base + surcharges + taxes, currency),
        "transit_time_days": days,
        "transit_time_not_available": False,
    }


def standard_rates(currency):
    return [
        rate("purolator.ground", "Purolator", "Ground", 2500, 300, 140, days=3, currency=currency),
        rate("canpar.ground", "Canpar", "Ground", 2000, 150, 110, days=4, currency=currency),
        rate("purolator.express", "Purolator", "Express", 4800, 500, 260, days=1, currency=currency),
    ]


class FreightcomOrderCommon(FreightcomCommon):
    """A Montreal customer, a 2 kg product in a 20 x 20 x 20 cm box, quantity 1."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.config_parameter"].sudo().set_param("product.weight_in_lbs", "0")
        cls.env["ir.config_parameter"].sudo().set_param("product.volume_in_cubic_feet", "0")
        for code, carrier_name, service_name in [
            ("purolator.ground", "Purolator", "Ground"),
            ("canpar.ground", "Canpar", "Ground"),
            ("purolator.express", "Purolator", "Express"),
            ("dayross.ltl", "Day & Ross", "LTL"),
        ]:
            cls.env["delivery.freightcom.service"].create(
                {
                    "carrier_id": cls.carrier.id,
                    "service_code": code,
                    "carrier_name": carrier_name,
                    "service_name": service_name,
                    "allowed": code != "dayross.ltl",
                }
            )
        cls.customer = cls.env["res.partner"].create(
            {
                "name": "Client Montréal",
                "is_company": True,
                "street": "200 rue Sainte-Catherine Ouest",
                "city": "Montréal",
                "zip": "H2X 1L1",
                "state_id": cls.env.ref("base.state_ca_qc").id,
                "country_id": cls.env.ref("base.ca").id,
                "phone": "514 555 0199",
                "email": "client@example.com",
            }
        )
        cls.product = cls.env["product.product"].create(
            {"name": "Valve", "is_storable": True, "weight": 2.0, "list_price": 100}
        )
        cls.order = cls.env["sale.order"].create(
            {
                "partner_id": cls.customer.id,
                "order_line": [Command.create({"product_id": cls.product.id, "product_uom_qty": 1})],
            }
        )

    def rates(self):
        """Quotes in the company currency (the order's), so prices need no conversion."""
        return standard_rates(self.company.currency_id.name)

    def service(self, code):
        return self.carrier.freightcom_service_ids.filtered(lambda s: s.service_code == code)

    def rate_routes(self, rates=None, done=True):
        return {
            ("POST", "/rate"): FakeResponse(202, {"request_id": "rate-1"}),
            ("GET", "/rate/rate-1"): FakeResponse(
                200,
                {
                    "status": {"done": done, "total": 3, "complete": 3 if done else 1},
                    "rates": self.rates() if rates is None else rates,
                },
            ),
        }

    def open_wizard(self):
        action = self.order.action_open_delivery_wizard()
        return self.env["choose.delivery.carrier"].with_context(**action["context"]).create(
            {"order_id": self.order.id, "carrier_id": self.carrier.id}
        )


SHIPMENT_BOOKED = {
    "shipment": {
        "id": "shp-1",
        "state": "waiting-for-transit",
        "primary_tracking_number": "PUR123456",
        "tracking_numbers": ["PUR123456"],
        "tracking_url": "https://track.example.com/PUR123456",
        "labels": [
            {"size": "a6", "format": "zpl", "url": "https://files.example.com/label.zpl"},
            {"size": "letter", "format": "pdf", "url": "https://files.example.com/label-letter.pdf"},
            {"size": "a6", "format": "pdf", "url": "https://files.example.com/label-a6.pdf"},
        ],
        "rate": {
            "service_id": "purolator.ground",
            "base": {"currency": "CAD", "value": "2500"},
            "surcharges": [{"type": "fuel", "amount": {"currency": "CAD", "value": "300"}}],
        },
    }
}


class FreightcomPickingCommon(FreightcomOrderCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.order.warehouse_id.out_type_id.print_label = True
        cls.order.freightcom_service_id = cls.carrier.freightcom_service_ids.filtered(
            lambda s: s.service_code == "purolator.ground"
        )
        cls.order.set_delivery_line(cls.carrier, 28.0)
        cls.order.action_confirm()
        cls.picking = cls.order.picking_ids
        cls.picking.move_ids.write({"quantity": 1, "picked": True})

    def booking_routes(self, shipment=None, pending=False, previously_created=False):
        shipment = shipment or SHIPMENT_BOOKED
        shipment["shipment"]["rate"]["base"]["currency"] = self.company.currency_id.name
        shipment["shipment"]["rate"]["surcharges"][0]["amount"]["currency"] = self.company.currency_id.name
        return {
            ("POST", "/shipment"): FakeResponse(
                202, {"id": "shp-1", "previously_created": previously_created}
            ),
            ("GET", "/shipment/shp-1"): FakeResponse(202, None)
            if pending
            else FakeResponse(200, shipment),
            ("GET", "https://files.example.com/label-letter.pdf"): FakeResponse(
                200, content=b"%PDF-1.4 letter"
            ),
            ("GET", "https://files.example.com/label-a6.pdf"): FakeResponse(200, content=b"%PDF-1.4 a6"),
        }

    def validate(self, picking=None):
        picking = picking or self.picking
        return picking.with_context(freightcom_pickup_confirmed=True).button_validate()

    @classmethod
    def make_booked_picking(cls, service_code, pickup_mode="requested", state="waiting-for-transit", company=None):
        """Another delivery already booked through Freightcom today."""
        company = company or cls.company
        env = cls.env(context=dict(cls.env.context, allowed_company_ids=[company.id]))
        order = env["sale.order"].with_company(company).create(
            {
                "partner_id": cls.customer.id,
                "company_id": company.id,
                "order_line": [Command.create({"product_id": cls.product.id, "product_uom_qty": 1})],
            }
        )
        order.freightcom_service_id = cls.carrier.freightcom_service_ids.filtered(
            lambda s: s.service_code == service_code
        )
        order.action_confirm()
        picking = order.picking_ids
        picking.write(
            {
                "carrier_id": cls.carrier.id,
                "freightcom_shipment_id": f"shp-{picking.id}",
                "freightcom_booked_date": fields.Date.context_today(picking),
                "freightcom_state": state,
                "freightcom_pickup_mode": pickup_mode,
            }
        )
        return picking
