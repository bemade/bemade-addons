"""Use case: follow and cancel a Freightcom shipment.

Acceptance criteria
1. « Mettre à jour le suivi » reads the shipment and its latest tracking event and
   shows state and last event on the delivery; a later change of state at
   Freightcom shows after the next refresh.
2. On a shipment that was still booking, the refresh completes it: tracking
   number, URL, label.
3. The delivery's tracking link is Freightcom's tracking URL.
4. « Annuler l'envoi » calls DELETE on the shipment, then clears shipment id,
   tracking URL and tracking reference, sets the state to cancelled, and notes it.
5. A failed cancel at Freightcom leaves the delivery's data untouched and says why.
"""

import copy
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import REQUEST_PATH, SHIPMENT_BOOKED, FakeResponse, FreightcomPickingCommon


def shipment_in_state(state):
    shipment = copy.deepcopy(SHIPMENT_BOOKED)
    shipment["shipment"]["state"] = state
    return shipment


EVENTS = {
    "events": [
        {
            "type": "picked-up",
            "when": "2026-12-08T14:00:00Z",
            "where": {"city": "Montréal", "region": "QC", "country": "CA"},
            "message": "Picked up",
        },
        {
            "type": "in-transit",
            "when": "2026-12-08T18:30:00Z",
            "where": {"city": "Laval", "region": "QC", "country": "CA"},
            "message": "Departed facility",
        },
    ]
}


@tagged("post_install", "-at_install")
class TestTrackingCancel(FreightcomPickingCommon):
    def book(self, pending=False):
        if pending:
            with self.fake_freightcom(self.booking_routes(pending=True)), patch(
                f"{REQUEST_PATH}.BOOKING_BUDGET", 0
            ):
                self.validate()
        else:
            with self.fake_freightcom(self.booking_routes()):
                self.validate()

    def test_refresh_shows_state_and_last_event(self):
        self.book()
        routes = {
            ("GET", "/shipment/shp-1"): FakeResponse(200, shipment_in_state("in-transit")),
            ("GET", "/shipment/shp-1/tracking-events"): FakeResponse(200, EVENTS),
        }
        with self.fake_freightcom(routes):
            self.picking.action_freightcom_refresh()
        self.assertEqual(self.picking.freightcom_state, "in-transit")
        self.assertIn("Departed facility", self.picking.freightcom_last_event)
        self.assertIn("Laval", self.picking.freightcom_last_event)
        self.assertEqual(str(self.picking.freightcom_last_event_date), "2026-12-08 18:30:00")
        routes[("GET", "/shipment/shp-1")] = FakeResponse(200, shipment_in_state("delivered"))
        with self.fake_freightcom(routes):
            self.picking.action_freightcom_refresh()
        self.assertEqual(self.picking.freightcom_state, "delivered")

    def test_refresh_completes_pending_booking(self):
        self.book(pending=True)
        self.assertFalse(self.picking.carrier_tracking_ref)
        routes = dict(self.booking_routes())
        routes[("GET", "/shipment/shp-1/tracking-events")] = FakeResponse(200, {"events": []})
        with self.fake_freightcom(routes):
            self.picking.action_freightcom_refresh()
        self.assertEqual(self.picking.carrier_tracking_ref, "PUR123456")
        self.assertEqual(self.picking.carrier_tracking_url, "https://track.example.com/PUR123456")
        labels = self.env["ir.attachment"].search(
            [("res_model", "=", "stock.picking"), ("res_id", "=", self.picking.id),
             ("name", "like", "LabelShipping-freightcom")]
        )
        self.assertEqual(len(labels), 1)

    def test_refresh_needs_a_shipment(self):
        with self.assertRaises(UserError):
            self.picking.action_freightcom_refresh()

    def test_cancel_clears_tracking_data(self):
        self.book()
        with self.fake_freightcom(
            {("DELETE", "/shipment/shp-1"): FakeResponse(200, None)}
        ) as fake:
            self.picking.cancel_shipment()
        self.assertEqual(len(fake.calls_to("DELETE", "/shipment/shp-1")), 1)
        self.assertFalse(self.picking.freightcom_shipment_id)
        self.assertFalse(self.picking.freightcom_tracking_url)
        self.assertFalse(self.picking.carrier_tracking_ref)
        self.assertFalse(self.picking.carrier_tracking_url)
        self.assertEqual(self.picking.freightcom_state, "cancelled")
        self.assertTrue(
            any("cancelled" in body for body in self.picking.message_ids.mapped("body"))
        )

    def test_failed_cancel_keeps_data(self):
        self.book()
        with self.fake_freightcom(
            {("DELETE", "/shipment/shp-1"): FakeResponse(400, {"message": "already picked up"})}
        ):
            with self.assertRaisesRegex(UserError, "already picked up"):
                self.picking.cancel_shipment()
        self.assertEqual(self.picking.freightcom_shipment_id, "shp-1")
        self.assertEqual(self.picking.carrier_tracking_ref, "PUR123456")
