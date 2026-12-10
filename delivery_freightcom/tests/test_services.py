"""Use case: synchronise the account's Freightcom services and narrow them.

Acceptance criteria
1. « Synchroniser les services » (GET /services) creates one service row per
   Freightcom service on the carrier, keyed by Freightcom's service id.
2. A second sync updates names in place, keeps each row's « Autorisé » flag, and
   archives rows Freightcom no longer returns.
3. New rows arrive not allowed, so nothing is quoted until an admin allows it.
4. « Tester la connexion » succeeds on a 200 from /services and fails with a clear
   message on 401 (bad key), without the key in the message.
5. With exactly one payment method on the account, the test fills the carrier's
   payment method; with several, it lists them and leaves the field alone.
"""

from odoo.exceptions import UserError

from .common import API_KEY, FakeResponse, FreightcomCommon

SERVICES = {
    "services": [
        {"id": "purolator.ground", "carrier_name": "Purolator", "service_name": "Ground"},
        {"id": "canpar.ground", "carrier_name": "Canpar", "service_name": "Ground"},
    ]
}


class TestServices(FreightcomCommon):
    def test_sync_creates_rows_not_allowed(self):
        with self.fake_freightcom({("GET", "/services"): FakeResponse(200, SERVICES)}):
            self.carrier.action_freightcom_sync_services()
        services = self.carrier.freightcom_service_ids
        self.assertEqual(
            sorted(services.mapped("service_code")), ["canpar.ground", "purolator.ground"]
        )
        puro = services.filtered(lambda s: s.service_code == "purolator.ground")
        self.assertEqual(puro.carrier_name, "Purolator")
        self.assertEqual(puro.service_name, "Ground")
        self.assertFalse(any(services.mapped("allowed")))

    def test_resync_keeps_allowed_updates_and_archives(self):
        with self.fake_freightcom({("GET", "/services"): FakeResponse(200, SERVICES)}):
            self.carrier.action_freightcom_sync_services()
        puro = self.carrier.freightcom_service_ids.filtered(
            lambda s: s.service_code == "purolator.ground"
        )
        canpar = self.carrier.freightcom_service_ids - puro
        puro.allowed = True
        renamed = {
            "services": [
                {
                    "id": "purolator.ground",
                    "carrier_name": "Purolator",
                    "service_name": "Ground (new name)",
                }
            ]
        }
        with self.fake_freightcom({("GET", "/services"): FakeResponse(200, renamed)}):
            self.carrier.action_freightcom_sync_services()
        self.assertTrue(puro.active)
        self.assertTrue(puro.allowed)
        self.assertEqual(puro.service_name, "Ground (new name)")
        self.assertFalse(canpar.active)

    def test_connection_ok_sets_single_payment_method(self):
        self.carrier.freightcom_payment_method_id = False
        routes = {
            ("GET", "/services"): FakeResponse(200, SERVICES),
            ("GET", "/finance/payment-methods"): FakeResponse(
                200, [{"id": "pm-9", "type": "net-terms", "label": "Net 30"}]
            ),
        }
        with self.fake_freightcom(routes) as fake:
            action = self.carrier.action_freightcom_test_connection()
        self.assertEqual(self.carrier.freightcom_payment_method_id, "pm-9")
        self.assertEqual(action["params"]["type"], "success")
        call = fake.calls_to("GET", "/services")[0]
        self.assertEqual(call["headers"]["Authorization"], API_KEY)
        self.assertTrue(call["timeout"])

    def test_connection_lists_several_payment_methods(self):
        routes = {
            ("GET", "/services"): FakeResponse(200, SERVICES),
            ("GET", "/finance/payment-methods"): FakeResponse(
                200,
                [
                    {"id": "pm-a", "type": "credit-card", "label": "Visa"},
                    {"id": "pm-b", "type": "net-terms", "label": "Net 30"},
                ],
            ),
        }
        with self.fake_freightcom(routes):
            action = self.carrier.action_freightcom_test_connection()
        self.assertEqual(self.carrier.freightcom_payment_method_id, "pm-1")
        message = action["params"]["message"]
        self.assertIn("pm-a", message)
        self.assertIn("Net 30", message)

    def test_connection_bad_key(self):
        with self.fake_freightcom({("GET", "/services"): FakeResponse(401, content=b"")}):
            with self.assertRaises(UserError) as err:
                self.carrier.action_freightcom_test_connection()
        self.assertIn("401", str(err.exception))
        self.assertNotIn(API_KEY, str(err.exception))

    def test_carrier_form_allows_services(self):
        """View-build smoke test: an admin allows a synced service from the carrier form."""
        from odoo.tests import Form

        with self.fake_freightcom({("GET", "/services"): FakeResponse(200, SERVICES)}):
            self.carrier.action_freightcom_sync_services()
        with Form(self.carrier) as form:
            with form.freightcom_service_ids.edit(0) as line:
                line.allowed = True
        self.assertEqual(len(self.carrier.freightcom_service_ids.filtered("allowed")), 1)
