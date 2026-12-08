import json
from contextlib import contextmanager
from unittest.mock import patch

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

    @contextmanager
    def fake_freightcom(self, routes=None):
        fake = FakeFreightcom(routes)
        with patch(f"{REQUEST_PATH}.requests.request", side_effect=fake), patch(
            f"{REQUEST_PATH}.time.sleep"
        ):
            yield fake
