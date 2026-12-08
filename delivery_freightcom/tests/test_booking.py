"""Use case: book the shipment when the delivery is validated.

Acceptance criteria
1. Validating a Freightcom delivery (operation type prints labels, carrier « Obtenir
   le tarif et créer l'expédition ») books through the native send flow with the
   order's stored service and the carrier's payment method.
2. `unique_id` is fixed per delivery (database uuid + picking id): a retry after a
   rollback sends the same id, and a `previously_created` answer reuses the
   shipment (no second booking).
3. When the booked shipment is ready, its primary tracking number fills the native
   tracking reference, the tracking URL and state are stored, and the PDF label is
   attached to the delivery.
4. When it is still booking after the time budget (202), the shipment id is stored,
   the tracking reference stays empty, and a note says to use « Mettre à jour le suivi ».
5. The API key never appears in the log, including with the carrier's debug
   logging on, nor in the chatter.
6. Test host unless the carrier is in production mode; production mode uses the
   live host.
"""

import logging
from unittest.mock import patch

from odoo.tests import tagged

from .common import API_KEY, REQUEST_PATH, FakeResponse, FreightcomPickingCommon


@tagged("post_install", "-at_install")
class TestBooking(FreightcomPickingCommon):
    def test_validate_books_stored_service(self):
        with self.fake_freightcom(self.booking_routes()) as fake:
            self.validate()
        self.assertEqual(self.picking.state, "done")
        body = fake.calls_to("POST", "/shipment")[0]["json"]
        self.assertEqual(body["service_id"], "purolator.ground")
        self.assertEqual(body["payment_method_id"], "pm-1")
        uuid = self.env["ir.config_parameter"].sudo().get_param("database.uuid")
        self.assertEqual(body["unique_id"], f"odoo-{uuid}-picking-{self.picking.id}")
        self.assertEqual(body["details"]["destination"]["address"]["postal_code"], "H2X1L1")
        package = body["details"]["packaging_properties"]["packages"][0]
        self.assertEqual(package["measurements"]["weight"]["value"], 2.0)

    def test_booked_shipment_stored_with_label(self):
        with self.fake_freightcom(self.booking_routes()) as fake:
            self.validate()
        picking = self.picking
        self.assertEqual(picking.carrier_tracking_ref, "PUR123456")
        self.assertEqual(picking.freightcom_shipment_id, "shp-1")
        self.assertEqual(picking.freightcom_state, "waiting-for-transit")
        self.assertEqual(picking.carrier_tracking_url, "https://track.example.com/PUR123456")
        self.assertAlmostEqual(picking.carrier_price, 28.0)
        labels = self.env["ir.attachment"].search(
            [("res_model", "=", "stock.picking"), ("res_id", "=", picking.id),
             ("name", "like", "LabelShipping-freightcom")]
        )
        self.assertEqual(len(labels), 1)
        self.assertEqual(labels.raw, b"%PDF-1.4 letter")
        # The label host gets no API key.
        label_call = fake.calls_to("GET", "label-letter.pdf")[0]
        self.assertNotIn("Authorization", label_call.get("headers") or {})

    def test_label_size_a6(self):
        self.carrier.freightcom_label_size = "a6"
        with self.fake_freightcom(self.booking_routes()):
            self.validate()
        labels = self.env["ir.attachment"].search(
            [("res_model", "=", "stock.picking"), ("res_id", "=", self.picking.id),
             ("name", "like", "LabelShipping-freightcom")]
        )
        self.assertEqual(labels.raw, b"%PDF-1.4 a6")

    def test_retry_after_rollback_reuses_shipment(self):
        class Boom(Exception):
            pass

        with self.fake_freightcom(self.booking_routes()) as fake:
            with self.assertRaises(Boom), self.env.cr.savepoint():
                self.validate()
                raise Boom()
        self.env.invalidate_all()
        self.assertFalse(self.picking.freightcom_shipment_id)
        first_unique_id = fake.calls_to("POST", "/shipment")[0]["json"]["unique_id"]
        with self.fake_freightcom(self.booking_routes(previously_created=True)) as fake:
            self.validate()
        self.assertEqual(fake.calls_to("POST", "/shipment")[0]["json"]["unique_id"], first_unique_id)
        self.assertEqual(self.picking.freightcom_shipment_id, "shp-1")
        self.assertEqual(self.picking.carrier_tracking_ref, "PUR123456")

    def test_still_booking(self):
        with self.fake_freightcom(self.booking_routes(pending=True)), patch(
            f"{REQUEST_PATH}.BOOKING_BUDGET", 0
        ):
            self.validate()
        self.assertEqual(self.picking.state, "done")
        self.assertEqual(self.picking.freightcom_shipment_id, "shp-1")
        self.assertFalse(self.picking.carrier_tracking_ref)
        self.assertTrue(
            any("Update tracking" in body for body in self.picking.message_ids.mapped("body"))
        )

    def test_key_never_logged(self):
        self.carrier.debug_logging = True
        logged = []
        with patch.object(
            type(self.carrier), "log_xml", lambda rec, text, func: logged.append(text)
        ), self.assertLogs("odoo.addons.delivery_freightcom", level=logging.DEBUG) as logs:
            logging.getLogger("odoo.addons.delivery_freightcom").debug("start")
            with self.fake_freightcom(self.booking_routes()):
                self.validate()
        self.assertTrue(logged)
        everything = "\n".join(logged + logs.output + self.picking.message_ids.mapped("body"))
        self.assertIn("/shipment", everything)
        self.assertNotIn(API_KEY, everything)

    def test_hosts(self):
        routes = {("GET", "/services"): FakeResponse(200, {"services": []})}
        with self.fake_freightcom(routes) as fake:
            self.carrier._freightcom().services()
        self.assertTrue(fake.calls[0]["url"].startswith("https://customer-external-api.ssd-test"))
        self.carrier.prod_environment = True
        with self.fake_freightcom(routes) as fake:
            self.carrier._freightcom().services()
        self.assertTrue(fake.calls[0]["url"].startswith("https://external-api.freightcom.com"))

    def test_test_host_override_ignored_in_production(self):
        self.env["ir.config_parameter"].sudo().set_param(
            "delivery_freightcom.test_url", "https://sandbox.example.com/"
        )
        routes = {("GET", "https://sandbox.example.com/services"): FakeResponse(200, {"services": []})}
        with self.fake_freightcom(routes) as fake:
            self.carrier._freightcom().services()
        self.assertEqual(fake.calls[0]["url"], "https://sandbox.example.com/services")
        self.carrier.prod_environment = True
        with self.fake_freightcom({("GET", "/services"): FakeResponse(200, {"services": []})}) as fake:
            self.carrier._freightcom().services()
        self.assertEqual(fake.calls[0]["url"], "https://external-api.freightcom.com/services")
