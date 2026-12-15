# Copyright 2026 Bemade Inc. (Marc Durepos <marc@bemade.org>, https://www.bemade.org)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""
Tests for sales orders, or order lines, with no delivery date promised to the customer.

Acceptance criteria:
1. The order's flag reads ticked only when every product line is ticked. Sections and
   notes don't count, and an order with no product line reads unticked.
2. Ticking or unticking the order's flag does the same to every product line, on a
   saved order and on the form before saving. On the form, unticking one line of a
   ticked order leaves the other lines ticked once saved.
3. A line added to a ticked order starts ticked, from the form or from code. Otherwise
   it starts unticked. A duplicated order starts unticked.
4. A ticked line is never late, in the compute and in the search, for every supported
   operator. A service line is never late either way.
5. The daily run creates no reminder when all late lines are ticked, and still creates
   one when an unticked line is past the threshold.
6. Ticking that leaves no late line removes the open late reminder, also for a user who
   isn't its owner. Other activities stay, and so does the reminder while another line
   is late.
7. Unticking makes the order late again without recreating the reminder at once; the
   daily run does it once the re-reminder delay has elapsed.
8. Each change leaves one note in the chatter, naming the lines.
"""

from datetime import timedelta

from odoo import fields
from odoo.tests import Form, TransactionCase, new_test_user, tagged

PARAM = "sale_purchase_late_notification.sale_%s"


@tagged("post_install", "-at_install")
class TestSaleNoDatePromised(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.SaleOrder = cls.env["sale.order"]
        cls.customer = cls.env["res.partner"].create({"name": "No Promise Customer"})
        cls.product_a, cls.product_b = cls.env["product.product"].create(
            [
                {"name": "No Promise A", "type": "consu", "list_price": 10},
                {"name": "No Promise B", "type": "consu", "list_price": 10},
            ]
        )
        cls.service = cls.env["product.product"].create(
            {"name": "No Promise Fee", "type": "service", "list_price": 10}
        )
        cls.responsible = new_test_user(
            cls.env, "test_so_no_promise_responsible", "sales_team.group_sale_manager"
        )
        cls.salesperson = new_test_user(
            cls.env,
            "test_so_no_promise_seller",
            "sales_team.group_sale_salesman_all_leads",
        )
        for suffix, value in (
            ("enabled", "True"),
            ("late_days_threshold", "5"),
            ("default_user_id", str(cls.responsible.id)),
            ("renotify_cooldown_days", "7"),
        ):
            cls.env["ir.config_parameter"].sudo().set_param(PARAM % suffix, value)

    @classmethod
    def _create_order(cls, products=None, confirm=True, **vals):
        """An order with one line per product, 10 days past its expected ship date."""
        products = products or [cls.product_a, cls.product_b]
        order = cls.SaleOrder.create(
            {
                "partner_id": cls.customer.id,
                "client_order_ref": "no-promise",
                "order_line": [
                    fields.Command.create({"product_id": product.id})
                    for product in products
                ],
                **vals,
            }
        )
        if confirm:
            order.with_context(
                skip_tax_warning=True, tracking_disable=True
            ).action_confirm()
            order.order_line.expected_ship_date = fields.Date.today() - timedelta(
                days=10
            )
        return order

    def _run_cron(self):
        self.SaleOrder._cron_create_late_activities()

    def _add_section(self, order):
        return self.env["sale.order.line"].create(
            {"order_id": order.id, "display_type": "line_section", "name": "Section"}
        )

    # -- order flag ---------------------------------------------------------------

    def test_order_flag_reads_its_product_lines(self):
        order = self._create_order(confirm=False)
        self._add_section(order)
        line_a, line_b = order.order_line.filtered("product_id")
        self.assertFalse(order.no_date_promised)
        line_a.no_date_promised = True
        self.assertFalse(order.no_date_promised)
        line_b.no_date_promised = True
        self.assertTrue(order.no_date_promised)
        line_a.no_date_promised = False
        self.assertFalse(order.no_date_promised)

    def test_order_without_product_line_reads_unticked(self):
        order = self.SaleOrder.create({"partner_id": self.customer.id})
        section = self._add_section(order)
        self.assertFalse(order.no_date_promised)
        section.no_date_promised = True
        self.assertFalse(order.no_date_promised)

    def test_order_flag_writes_through(self):
        order = self._create_order()
        order.order_line[0].no_date_promised = True
        order.no_date_promised = True
        self.assertEqual(order.order_line.mapped("no_date_promised"), [True, True])
        self.assertTrue(order.no_date_promised)
        order.no_date_promised = False
        self.assertEqual(order.order_line.mapped("no_date_promised"), [False, False])
        self.assertFalse(order.no_date_promised)

    def test_form_order_flag_updates_lines_before_saving(self):
        order = self._create_order()
        with Form(order) as form:
            form.no_date_promised = True
            for index in range(2):
                with form.order_line.edit(index) as line:
                    self.assertTrue(line.no_date_promised)
        self.assertEqual(order.order_line.mapped("no_date_promised"), [True, True])
        with Form(order) as form:
            form.no_date_promised = False
            with form.order_line.edit(0) as line:
                self.assertFalse(line.no_date_promised)
        self.assertEqual(order.order_line.mapped("no_date_promised"), [False, False])

    def test_form_untick_one_line_of_a_ticked_order(self):
        """The order's flag is saved as unticked, which must not clear the others."""
        order = self._create_order()
        with Form(order) as form:
            form.no_date_promised = True
            with form.order_line.edit(0) as line:
                line.no_date_promised = False
            self.assertFalse(form.no_date_promised)
        self.assertEqual(order.order_line.mapped("no_date_promised"), [False, True])
        self.assertFalse(order.no_date_promised)

    def test_write_unticked_order_flag_with_mixed_lines(self):
        order = self._create_order()
        order.write(
            {
                "no_date_promised": False,
                "order_line": [
                    fields.Command.update(
                        order.order_line[0].id, {"no_date_promised": True}
                    )
                ],
            }
        )
        self.assertEqual(order.order_line.mapped("no_date_promised"), [True, False])

    # -- new lines ----------------------------------------------------------------

    def test_new_line_inherits_the_order_flag(self):
        order = self._create_order()
        vals = {"order_id": order.id, "product_id": self.product_a.id}
        Line = self.env["sale.order.line"]
        self.assertFalse(Line.create(vals).no_date_promised)
        order.no_date_promised = True
        self.assertTrue(Line.create(vals).no_date_promised)
        self.assertFalse(Line.create({**vals, "no_date_promised": False}).no_date_promised)
        # The order now has an unticked line.
        self.assertFalse(Line.create(vals).no_date_promised)

    def test_form_new_line_inherits_the_order_flag(self):
        order = self._create_order(confirm=False)
        order.no_date_promised = True
        with Form(order) as form:
            with form.order_line.new() as line:
                line.product_id = self.product_a
                self.assertTrue(line.no_date_promised)
            self.assertTrue(form.no_date_promised)
        self.assertEqual(order.order_line.mapped("no_date_promised"), [True] * 3)

    def test_duplicate_starts_unticked(self):
        order = self._create_order()
        order.no_date_promised = True
        copy = order.copy()
        self.assertFalse(copy.no_date_promised)
        self.assertFalse(any(copy.order_line.mapped("no_date_promised")))

    # -- lateness -----------------------------------------------------------------

    def test_ticked_line_is_never_late(self):
        order = self._create_order([self.product_a, self.product_b, self.service])
        line_a, line_b, line_service = order.order_line
        self.assertEqual(order.order_line.mapped("is_late"), [True, True, False])
        dates = order.order_line.mapped("expected_ship_date")
        line_a.no_date_promised = True
        self.assertEqual(order.order_line.mapped("is_late"), [False, True, False])
        self.assertTrue(order.is_late and order.is_past_threshold)
        Line = self.env["sale.order.line"]
        late, not_late = line_b, line_a | line_service
        for operator, value, expected in (
            ("=", True, late),
            ("=", False, not_late),
            ("!=", True, not_late),
            ("!=", False, late),
            ("in", [True], late),
            ("in", [False], not_late),
            ("not in", [True], not_late),
            ("not in", [False], late),
        ):
            with self.subTest(operator=operator, value=value):
                found = Line.search(
                    [("order_id", "=", order.id), ("is_late", operator, value)]
                )
                self.assertEqual(found, expected)
        line_b.no_date_promised = True
        self.assertFalse(order.is_late or order.is_past_threshold)
        self.assertNotIn(order, self.SaleOrder.search([("is_late", "=", True)]))
        self.assertEqual(order.order_line.mapped("expected_ship_date"), dates)

    # -- reminders ----------------------------------------------------------------

    def test_daily_run_follows_unticked_lines(self):
        ticked, mixed = self._create_order(), self._create_order()
        ticked.no_date_promised = True
        mixed.order_line[0].no_date_promised = True
        self._run_cron()
        self.assertFalse(ticked.activity_ids)
        self.assertEqual(len(mixed.activity_ids), 1)

    def test_unticked_line_under_threshold_is_not_reminded(self):
        """A ticked line's old date must not push the order past its threshold."""
        order = self._create_order()
        order.order_line[0].no_date_promised = True
        order.order_line[1].expected_ship_date = fields.Date.today() - timedelta(days=2)
        self.assertTrue(order.is_late)
        self._run_cron()
        self.assertFalse(order.activity_ids)

    def test_ticking_removes_the_open_reminder(self):
        order = self._create_order()
        self._run_cron()
        reminder = order.activity_ids
        self.assertEqual(reminder.user_id, self.responsible)
        other = order.activity_schedule(
            "mail.mail_activity_data_todo",
            summary="Call the customer",
            user_id=self.responsible.id,
        )
        messages = order.message_ids
        order = order.with_user(self.salesperson)
        order.order_line[0].no_date_promised = True
        self.assertTrue(reminder.exists())
        order.order_line[1].no_date_promised = True
        self.assertFalse(reminder.exists())
        self.assertTrue(other.exists())
        done = (order.message_ids - messages).filtered("mail_activity_type_id")
        self.assertFalse(done, "The reminder is removed, not marked done")

    def test_unticking_resumes_reminders(self):
        order = self._create_order()
        self._run_cron()
        order.no_date_promised = True
        self.assertFalse(order.activity_ids)
        order.no_date_promised = False
        self.assertTrue(order.is_late)
        self.assertFalse(order.activity_ids)
        self._run_cron()
        self.assertFalse(order.activity_ids, "Still within the re-reminder delay")
        order.late_notification_date -= timedelta(days=8)
        self._run_cron()
        self.assertEqual(len(order.activity_ids), 1)

    # -- chatter ------------------------------------------------------------------

    def _bodies(self, order, known):
        return [str(body) for body in (order.message_ids - known).mapped("body")]

    def test_changes_are_logged_once(self):
        order = self._create_order().with_user(self.salesperson)
        line_a = order.order_line[0]
        known = order.message_ids

        line_a.no_date_promised = True
        (body,) = self._bodies(order, known)
        self.assertIn("No Promise A", body)
        self.assertNotIn("No Promise B", body)
        self.assertEqual(
            (order.message_ids - known).author_id, self.salesperson.partner_id
        )

        known = order.message_ids
        line_a.no_date_promised = True
        self.assertFalse(order.message_ids - known, "Nothing changed")

        order.no_date_promised = False
        self.assertFalse(order.message_ids - known, "The order was already unticked")

        with Form(order) as form:
            form.no_date_promised = True
        (body,) = self._bodies(order, known)
        self.assertIn("No Promise B", body)

        known = order.message_ids
        with Form(order) as form:
            form.no_date_promised = False
        self.assertEqual(len(self._bodies(order, known)), 1)
