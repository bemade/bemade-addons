# Copyright 2026 Bemade Inc.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl.html).
"""Thin client for Freightcom's Customer API v2 (https://developer.freightcom.com).

Every call has a timeout. The API key is sent in the ``Authorization`` header and
never written to a log, an exception message or the chatter.
"""

import json
import logging
import time

import requests


from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

LIVE_URL = "https://external-api.freightcom.com"
TEST_URL = "https://customer-external-api.ssd-test.freightcom.com"
# Freightcom does not publish its test host; an admin can set it here (test mode only).
TEST_URL_PARAM = "delivery_freightcom.test_url"
TIMEOUT = 20  # seconds, per HTTP call
POLL_INTERVAL = 1  # seconds between polls of an async request
RATE_BUDGET = 25  # seconds to wait for all rates
BOOKING_BUDGET = 10  # seconds to wait for a booking to complete


class FreightcomRequest:
    def __init__(self, carrier):
        self.carrier = carrier
        self.env = carrier.env
        if carrier.prod_environment:
            self.base_url = LIVE_URL
        else:
            override = carrier.env["ir.config_parameter"].sudo().get_param(TEST_URL_PARAM)
            self.base_url = (override or TEST_URL).rstrip("/")
        self.api_key = carrier.sudo().freightcom_api_key or ""

    # -- transport -------------------------------------------------------

    def _log(self, label, method, path, payload=None, status=None, body=None):
        """Debug logging through the carrier's native log, key never included."""
        lines = [f"{method} {self.base_url}{path}"]
        if status is not None:
            lines.append(f"HTTP {status}")
        if payload is not None:
            lines.append(json.dumps(payload, indent=1, default=str))
        if body:
            lines.append(body[:4000])
        self.carrier.log_xml("\n".join(lines), label)

    def call(self, method, path, payload=None, ok=(200,)):
        """Call the API; return (status, parsed json or None).

        Raises UserError on transport errors and on statuses outside ``ok``.
        """
        if not self.api_key:
            raise UserError(self.env._("The Freightcom API key is not set on carrier %s.", self.carrier.name))
        headers = {"Authorization": self.api_key, "Accept": "application/json"}
        self._log("freightcom_request", method, path, payload)
        try:
            response = requests.request(
                method,
                self.base_url + path,
                headers=headers,
                json=payload,
                timeout=TIMEOUT,
            )
        except requests.exceptions.Timeout as err:
            raise UserError(
                self.env._("Freightcom did not answer within %(seconds)s seconds (%(path)s).",
                  seconds=TIMEOUT, path=path)
            ) from err
        except requests.exceptions.RequestException as err:
            raise UserError(
                self.env._("Could not reach Freightcom (%(path)s): %(error)s",
                  path=path, error=err.__class__.__name__)
            ) from err
        self._log("freightcom_response", method, path, status=response.status_code,
                  body=response.text)
        data = None
        if response.content:
            try:
                data = response.json()
            except ValueError:
                data = None
        if response.status_code not in ok:
            raise UserError(self._error_message(response.status_code, data, path))
        return response.status_code, data

    def _error_message(self, status, data, path):
        detail = ""
        if isinstance(data, dict):
            detail = data.get("message") or ""
            if data.get("data"):
                detail = f"{detail} {json.dumps(data['data'], default=str)}".strip()
        if status == 401:
            detail = detail or self.env._("the API key is missing or invalid")
        return self.env._("Freightcom error %(status)s on %(path)s: %(detail)s",
                 status=status, path=path, detail=detail or self.env._("no details"))

    def poll(self, path, is_done, budget):
        """GET ``path`` until ``is_done(status, data)`` or the budget runs out.

        Returns (status, data, done).
        """
        deadline = time.monotonic() + budget
        while True:
            status, data = self.call("GET", path, ok=(200, 202))
            if is_done(status, data):
                return status, data, True
            if time.monotonic() >= deadline:
                return status, data, False
            time.sleep(POLL_INTERVAL)

    # -- endpoints -------------------------------------------------------

    def services(self):
        return (self.call("GET", "/services")[1] or {}).get("services", [])

    def payment_methods(self):
        return self.call("GET", "/finance/payment-methods")[1] or []

    def rate(self, payload):
        """Submit a rate request and poll it until every carrier has answered."""
        _status, data = self.call("POST", "/rate", payload, ok=(200, 202))
        request_id = (data or {}).get("request_id")
        if not request_id:
            raise UserError(self.env._("Freightcom returned no rate request id."))
        _status, data, done = self.poll(
            f"/rate/{request_id}",
            lambda status, data: status == 200 and ((data or {}).get("status") or {}).get("done"),
            RATE_BUDGET,
        )
        if not done:
            raise UserError(
                self.env._("Freightcom did not finish quoting within %s seconds. Try again.", RATE_BUDGET)
            )
        return data.get("rates") or []

    def book(self, payload):
        _status, data = self.call("POST", "/shipment", payload, ok=(200, 202))
        shipment_id = (data or {}).get("id")
        if not shipment_id:
            raise UserError(self.env._("Freightcom returned no shipment id."))
        return shipment_id, bool((data or {}).get("previously_created"))

    def shipment(self, shipment_id, budget=0):
        """The shipment, or None while Freightcom is still booking it."""
        status, data, done = self.poll(
            f"/shipment/{shipment_id}", lambda status, data: status == 200, budget
        )
        return (data or {}).get("shipment") if done else None

    def tracking_events(self, shipment_id):
        return (self.call("GET", f"/shipment/{shipment_id}/tracking-events")[1] or {}).get("events") or []

    def cancel(self, shipment_id):
        self.call("DELETE", f"/shipment/{shipment_id}", ok=(200, 202, 204))

    def download(self, url):
        """Fetch a document Freightcom links to (label). No API key is sent."""
        try:
            response = requests.request("GET", url, timeout=TIMEOUT)
        except requests.exceptions.RequestException as err:
            raise UserError(
                self.env._("Could not download the Freightcom document: %s", err.__class__.__name__)
            ) from err
        if response.status_code != 200:
            raise UserError(
                self.env._("Could not download the Freightcom document (HTTP %s).", response.status_code)
            )
        return response.content
