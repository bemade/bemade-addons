"""Use case: keep credentials and other companies' shipments safe.

Acceptance criteria
1. A user outside Inventory administrators cannot read or write the API key or
   the payment method.
2. A user of company B cannot rate, book, refresh or cancel for a delivery or
   order of company A (refused before any HTTP call).
3. `neutralize.sql` blanks the API key and turns production mode off.
"""

from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged
from odoo.tools import file_open, mute_logger

from .common import API_KEY, FreightcomPickingCommon


@tagged("post_install", "-at_install")
class TestSecurity(FreightcomPickingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # A shipper who sees every order, as warehouse staff do: modules that
        # notify the customer on validation read the order as this user.
        cls.stock_user = new_test_user(
            cls.env,
            "fc_stock_user",
            groups="stock.group_stock_user,sales_team.group_sale_salesman_all_leads",
        )
        cls.stock_admin = new_test_user(
            cls.env, "fc_stock_admin", groups="stock.group_stock_manager,sales_team.group_sale_salesman"
        )
        cls.company_b = cls.env["res.company"].create(
            {"name": "Company B", "currency_id": cls.company.currency_id.id}
        )
        cls.user_b = new_test_user(
            cls.env,
            "fc_user_b",
            groups="stock.group_stock_manager,sales_team.group_sale_salesman_all_leads",
            company_id=cls.company_b.id,
            company_ids=[(6, 0, cls.company_b.ids)],
        )

    def test_key_hidden_from_non_admins(self):
        carrier = self.carrier.with_user(self.stock_user)
        with self.assertRaises(AccessError):
            carrier.read(["freightcom_api_key"])
        with self.assertRaises(AccessError):
            carrier.read(["freightcom_payment_method_id"])
        with self.assertRaises(AccessError):
            carrier.write({"freightcom_api_key": "stolen"})
        self.assertEqual(
            self.carrier.with_user(self.stock_admin).read(["freightcom_api_key"])[0]["freightcom_api_key"],
            API_KEY,
        )

    def test_stock_user_can_still_rate_and_book(self):
        """Hiding the key must not stop ordinary users from shipping."""
        with self.fake_freightcom(self.booking_routes()) as fake:
            self.picking.with_user(self.stock_user).with_context(
                freightcom_pickup_confirmed=True
            ).button_validate()
        self.assertEqual(fake.calls_to("POST", "/shipment")[0]["headers"]["Authorization"], API_KEY)
        self.assertEqual(self.picking.carrier_tracking_ref, "PUR123456")

    @mute_logger("odoo.models", "odoo.addons.base.models.ir_rule")
    def test_other_company_refused_before_any_call(self):
        with self.fake_freightcom(self.booking_routes()) as fake:
            with self.assertRaises(AccessError):
                wizard = self.env["choose.delivery.carrier"].with_user(self.user_b).create(
                    {"order_id": self.order.id, "carrier_id": self.carrier.id}
                )
                wizard.update_price()
            with self.assertRaises(AccessError):
                self.picking.with_user(self.user_b).with_context(
                    freightcom_pickup_confirmed=True
                ).button_validate()
        self.assertFalse(fake.calls)
        with self.fake_freightcom(self.booking_routes()):
            self.validate()
        with self.fake_freightcom(self.booking_routes()) as fake:
            with self.assertRaises(AccessError):
                self.picking.with_user(self.user_b).action_freightcom_refresh()
            with self.assertRaises(AccessError):
                self.picking.with_user(self.user_b).cancel_shipment()
        self.assertFalse(fake.calls)

    def test_neutralize(self):
        self.carrier.prod_environment = True
        self.env.flush_all()
        with file_open("delivery_freightcom/data/neutralize.sql") as sql:
            self.env.cr.execute(sql.read())
        self.env.invalidate_all()
        self.assertFalse(self.carrier.prod_environment)
        self.assertFalse(self.carrier.freightcom_api_key)
