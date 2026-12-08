"""Use case: get Freightcom quotes on a sales order and keep the chosen one.

Acceptance criteria
1. « Obtenir le tarif » in the « Ajouter une méthode d'expédition » dialog fills one
   quote line per rate returned (service, carrier, transit days, price), sorted by
   price, and preselects the cheapest; the dialog price is the selected quote's.
2. The rate request sends only the allowed services (`services[]`), the order's
   ship-from and ship-to addresses, and packages from the native package logic,
   in kg and cm.
3. The async rate is polled until `status.done`; a poll that never finishes within
   the time budget ends with a clear error, not a hang.
4. Price = base + surcharges (Freightcom's taxes excluded), cents → amount,
   converted from the quote currency to the order currency.
5. Choosing another quote line updates the dialog price; confirming writes the
   service, quoted price and transit days on the order and creates the delivery line.
6. Delivery line name: native when the transport product has a sales description;
   otherwise « <carrier name>: <carrier> <service> ».
7. Re-rating without the dialog (« Mettre à jour le prix d'expédition ») prices the
   stored service; if it is no longer offered, the cheapest allowed with a warning.
8. A destination outside Canada is refused with a clear message (domestic only).
9. An HTTP error or timeout returns an error message to the dialog, and the
   request is made with a timeout.
"""

from unittest.mock import patch

import requests

from .common import REQUEST_PATH, FakeResponse, FreightcomOrderCommon, rate


class TestRating(FreightcomOrderCommon):
    def test_wizard_lists_quotes_cheapest_preselected(self):
        wizard = self.open_wizard()
        with self.fake_freightcom(self.rate_routes()):
            wizard.update_price()
        lines = wizard.freightcom_rate_line_ids
        self.assertEqual(
            lines.mapped("service_id.service_code"),
            ["canpar.ground", "purolator.ground", "purolator.express"],
        )
        cheapest = lines[0]
        self.assertTrue(cheapest.selected)
        self.assertFalse(any(lines[1:].mapped("selected")))
        self.assertEqual(wizard.freightcom_service_id, self.service("canpar.ground"))
        self.assertAlmostEqual(cheapest.price, 21.50)  # 2000 + 150 cents, taxes excluded
        self.assertEqual(cheapest.transit_days, 4)
        self.assertAlmostEqual(wizard.delivery_price, 21.50)

    def test_request_payload(self):
        wizard = self.open_wizard()
        with self.fake_freightcom(self.rate_routes()) as fake:
            wizard.update_price()
        body = fake.calls_to("POST", "/rate")[0]["json"]
        self.assertEqual(
            sorted(body["services"]), ["canpar.ground", "purolator.express", "purolator.ground"]
        )
        details = body["details"]
        self.assertEqual(details["packaging_type"], "package")
        destination = details["destination"]
        self.assertEqual(destination["address"]["city"], "Montréal")
        self.assertEqual(destination["address"]["region"], "QC")
        self.assertEqual(destination["address"]["country"], "CA")
        self.assertEqual(destination["address"]["postal_code"], "H2X1L1")
        self.assertEqual(details["origin"]["address"]["city"], "Montreal")
        package = details["packaging_properties"]["packages"][0]
        self.assertEqual(package["measurements"]["weight"], {"unit": "kg", "value": 2.0})
        self.assertEqual(
            package["measurements"]["cuboid"], {"unit": "mm", "l": 200.0, "w": 200.0, "h": 200.0}
        )

    def test_poll_never_done(self):
        wizard = self.open_wizard()
        with self.fake_freightcom(self.rate_routes(done=False)), patch(
            f"{REQUEST_PATH}.RATE_BUDGET", 0
        ):
            with self.assertRaisesRegex(Exception, "Freightcom"):
                wizard.update_price()

    def test_price_converted_to_order_currency(self):
        foreign = self.env.ref("base.EUR")
        if foreign == self.company.currency_id:
            foreign = self.env.ref("base.USD")
        foreign.active = True
        self.env["res.currency.rate"].search([("currency_id", "=", foreign.id)]).unlink()
        self.env["res.currency.rate"].create(
            {"currency_id": foreign.id, "rate": 0.5, "name": "2000-01-01", "company_id": self.company.id}
        )
        # 0.5 foreign per company unit: a 10.00 foreign quote costs 20.00 on the order.
        self.assertEqual(self.order.currency_id, self.company.currency_id)
        quotes = [rate("canpar.ground", "Canpar", "Ground", 1000, currency=foreign.name)]
        wizard = self.open_wizard()
        with self.fake_freightcom(self.rate_routes(quotes)):
            wizard.update_price()
        self.assertAlmostEqual(wizard.freightcom_rate_line_ids.price, 20.0)

    def test_choose_other_quote_and_confirm(self):
        wizard = self.open_wizard()
        with self.fake_freightcom(self.rate_routes()):
            wizard.update_price()
        express = wizard.freightcom_rate_line_ids.filtered(
            lambda line: line.service_id.service_code == "purolator.express"
        )
        express.action_select()
        self.assertTrue(express.selected)
        self.assertEqual(wizard.freightcom_rate_line_ids.filtered("selected"), express)
        self.assertAlmostEqual(wizard.delivery_price, 53.0)
        wizard.button_confirm()
        self.assertEqual(self.order.freightcom_service_id, self.service("purolator.express"))
        self.assertAlmostEqual(self.order.freightcom_quoted_price, 53.0)
        self.assertEqual(self.order.freightcom_transit_days, 1)
        line = self.order.order_line.filtered("is_delivery")
        self.assertAlmostEqual(line.price_unit, 53.0)
        self.assertEqual(line.name, "Freightcom: Purolator Express")

    def test_line_name_native_with_sales_description(self):
        self.delivery_product.description_sale = "Transport par messagerie"
        wizard = self.open_wizard()
        with self.fake_freightcom(self.rate_routes()):
            wizard.update_price()
        wizard.button_confirm()
        line = self.order.order_line.filtered("is_delivery")
        self.assertEqual(line.name, "Freightcom: Transport par messagerie")

    def test_rerate_keeps_stored_service(self):
        self.order.freightcom_service_id = self.service("purolator.ground")
        with self.fake_freightcom(self.rate_routes()):
            res = self.carrier.rate_shipment(self.order)
        self.assertTrue(res["success"])
        self.assertAlmostEqual(res["price"], 28.0)
        self.assertFalse(res["warning_message"])

    def test_rerate_falls_back_when_service_gone(self):
        self.order.freightcom_service_id = self.service("purolator.ground")
        quotes = [r for r in self.rates() if r["service_id"] != "purolator.ground"]
        with self.fake_freightcom(self.rate_routes(quotes)):
            res = self.carrier.rate_shipment(self.order)
        self.assertTrue(res["success"])
        self.assertAlmostEqual(res["price"], 21.5)
        self.assertIn("Purolator Ground", res["warning_message"])

    def test_non_canadian_destination_refused(self):
        self.customer.write(
            {"country_id": self.env.ref("base.us").id, "state_id": self.env.ref("base.state_us_5").id}
        )
        with self.fake_freightcom(self.rate_routes()) as fake:
            res = self.carrier.rate_shipment(self.order)
        self.assertFalse(res["success"])
        self.assertIn("Canada", res["error_message"])
        self.assertFalse(fake.calls)

    def test_http_error_and_timeout(self):
        routes = {("POST", "/rate"): FakeResponse(400, {"message": "postal code invalid"})}
        with self.fake_freightcom(routes) as fake:
            res = self.carrier.rate_shipment(self.order)
        self.assertFalse(res["success"])
        self.assertIn("postal code invalid", res["error_message"])
        self.assertTrue(fake.calls[0]["timeout"])
        routes = {("POST", "/rate"): requests.exceptions.Timeout()}
        with self.fake_freightcom(routes):
            res = self.carrier.rate_shipment(self.order)
        self.assertFalse(res["success"])
        self.assertIn("did not answer", res["error_message"])

    def test_dialog_form_shows_quotes(self):
        """View-build smoke test: the dialog form carries the quote list."""
        from odoo.tests import Form

        form = Form(self.env["choose.delivery.carrier"].with_context(default_order_id=self.order.id))
        form.carrier_id = self.carrier
        wizard = form.save()
        with self.fake_freightcom(self.rate_routes()):
            wizard.update_price()
        form = Form(wizard)
        self.assertEqual(len(form.freightcom_rate_line_ids), 3)
        self.assertEqual(form.freightcom_service_id, self.service("canpar.ground"))
