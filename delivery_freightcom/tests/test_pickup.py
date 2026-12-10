"""Use case: decide the pickup before booking, from the day's Freightcom shipments.

Acceptance criteria
1. Validating a Freightcom delivery that will book opens the pickup dialog first
   (native pre-validation hook); confirming it completes the validation and books.
2. The dialog lists the company's other Freightcom shipments booked today, with
   carrier, service, pickup mode and state.
3. Default: « Ramassage déjà planifié » when another shipment with the same
   underlying carrier was booked today (not cancelled) with a pickup requested
   or marked pre-scheduled; otherwise « Demander un ramassage » with the
   carrier's default window.
4. The shipper's override is what gets sent (`pre_scheduled_pickup`, or
   `pickup_details` with date and window) and is stored on the delivery.
5. Another company's shipments never count toward the default or show in the list.
6. Native « Envoyer au transporteur » books with the deduced default, no dialog.
"""

from odoo.tests import Form, tagged

from .common import FreightcomPickingCommon


@tagged("post_install", "-at_install")
class TestPickup(FreightcomPickingCommon):
    def open_dialog(self, picking=None):
        picking = picking or self.picking
        with self.fake_freightcom() as fake:
            action = picking.button_validate()
        self.assertFalse(fake.calls, "nothing is booked before the dialog is confirmed")
        self.assertEqual(action["res_model"], "freightcom.pickup.wizard")
        self.assertNotEqual(picking.state, "done")
        return Form(self.env["freightcom.pickup.wizard"].with_context(**action["context"]))

    def test_dialog_then_book(self):
        form = self.open_dialog()
        wizard = form.save()
        with self.fake_freightcom(self.booking_routes()) as fake:
            wizard.action_confirm()
        self.assertEqual(self.picking.state, "done")
        self.assertEqual(len(fake.calls_to("POST", "/shipment")), 1)
        self.assertEqual(self.picking.carrier_tracking_ref, "PUR123456")

    def test_lists_todays_shipments(self):
        canpar = self.make_booked_picking("canpar.ground")
        cancelled = self.make_booked_picking("purolator.express", state="cancelled")
        wizard = self.open_dialog().save()
        self.assertEqual(wizard.today_picking_ids, canpar | cancelled)

    def test_default_pre_scheduled_with_same_carrier(self):
        self.make_booked_picking("purolator.express", pickup_mode="requested")
        line = self.open_dialog().save().line_ids
        self.assertEqual(line.picking_id, self.picking)
        self.assertEqual(line.pickup_mode, "pre_scheduled")

    def test_default_request_when_other_carrier_or_cancelled(self):
        self.make_booked_picking("canpar.ground")
        self.make_booked_picking("purolator.express", state="cancelled")
        self.carrier.write({"freightcom_pickup_from": 10.5, "freightcom_pickup_until": 15.0})
        line = self.open_dialog().save().line_ids
        self.assertEqual(line.pickup_mode, "requested")
        self.assertEqual(line.pickup_from, 10.5)
        self.assertEqual(line.pickup_until, 15.0)

    def test_override_is_sent_and_stored(self):
        self.make_booked_picking("purolator.express")
        form = self.open_dialog()
        with form.line_ids.edit(0) as line:
            line.pickup_mode = "requested"
            line.pickup_from = 13.0
            line.pickup_until = 15.5
        wizard = form.save()
        with self.fake_freightcom(self.booking_routes()) as fake:
            wizard.action_confirm()
        pickup = fake.calls_to("POST", "/shipment")[0]["json"]["pickup_details"]
        self.assertFalse(pickup["pre_scheduled_pickup"])
        self.assertEqual(pickup["ready_at"], {"hour": 13, "minute": 0})
        self.assertEqual(pickup["ready_until"], {"hour": 15, "minute": 30})
        self.assertEqual(self.picking.freightcom_pickup_mode, "requested")
        self.assertEqual(self.picking.freightcom_pickup_from, 13.0)

    def test_pre_scheduled_payload(self):
        self.make_booked_picking("purolator.ground")
        wizard = self.open_dialog().save()
        with self.fake_freightcom(self.booking_routes()) as fake:
            wizard.action_confirm()
        pickup = fake.calls_to("POST", "/shipment")[0]["json"]["pickup_details"]
        self.assertEqual(pickup, {"pre_scheduled_pickup": True})

    def test_other_company_ignored(self):
        other = self.env["res.company"].create(
            {"name": "Other Co", "currency_id": self.company.currency_id.id}
        )
        self.env.user.company_ids |= other
        foreign = self.make_booked_picking("purolator.express", company=other)
        self.assertEqual(foreign.company_id, other)
        wizard = self.open_dialog().save()
        self.assertFalse(wizard.today_picking_ids)
        self.assertEqual(wizard.line_ids.pickup_mode, "requested")

    def test_send_to_shipper_uses_default_without_dialog(self):
        self.order.warehouse_id.out_type_id.print_label = False
        with self.fake_freightcom() as fake:
            self.picking.button_validate()
        self.assertEqual(self.picking.state, "done")
        self.assertFalse(fake.calls)
        self.make_booked_picking("purolator.express")
        with self.fake_freightcom(self.booking_routes()) as fake:
            self.picking.send_to_shipper()
        pickup = fake.calls_to("POST", "/shipment")[0]["json"]["pickup_details"]
        self.assertEqual(pickup, {"pre_scheduled_pickup": True})
        self.assertEqual(self.picking.carrier_tracking_ref, "PUR123456")
