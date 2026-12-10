"""Visit completion and the delivery of its sale order lines.

Acceptance criteria:
  1. A visit shows Completed only when every product line of its section is
     delivered, and Invoiced only when every one is also invoiced. Lines of
     the next visit's section, notes and subsections do not count; a visit
     without any product line is not Completed.
  2. Marking a visit done delivers the lines of its open subtasks (closed as
     done) and of its subtasks already done; the line of a cancelled subtask
     is not delivered.
  3. Reopening a visit whose lines are not invoiced puts their delivered
     quantity back to 0 and makes « Mark as done » available again on the
     visit and its subtasks; marking it done again delivers them again.
  4. Reopening a visit whose lines are already invoiced leaves them delivered
     and posts a bilingual warning (French first) on the visit.
  5. A validated visit moved to Work Executed keeps its deliveries (even with
     its status set back to open, as Durpro does); it is reopened when it
     leaves that column for another open one, not for a folded (Done) column.
  6. Cancelling a validated visit (Done → Cancelled) undoes its delivery like
     a reopen: uninvoiced lines go back to 0 delivered and « Mark as done » is
     cleared; invoiced lines stay delivered and the bilingual warning (French
     first) is posted on the visit.
  7. Cancelling or reopening a visit that was never validated changes no
     delivered quantity.
"""

from odoo.tests import tagged

from .test_bemade_fsm_common import BemadeFSMBaseTest


@tagged("-at_install", "post_install")
class TestVisitDelivery(BemadeFSMBaseTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls._generate_partner(name="Delivery Customer")
        immediate_term = cls.env.ref(
            "account.account_payment_term_immediate", raise_if_not_found=False
        )
        if immediate_term:
            cls.customer.property_payment_term_id = immediate_term

    def _order_with_visit(self, line_count=3):
        so = self._generate_sale_order(partner=self.customer)
        visit = self._generate_visit(so, label="Visit A")
        visit.so_section_id.sequence = 1
        lines = self.env["sale.order.line"]
        for seq in range(line_count):
            line = self._generate_sale_order_line(so)
            line.sequence = 2 + seq
            lines |= line
        return so, visit, lines

    # 1. Indicators -------------------------------------------------------

    def test_completed_only_when_all_lines_delivered(self):
        so, visit, (sol1, sol2) = self._order_with_visit(2)
        so.action_confirm()
        self.assertFalse(visit.is_completed)
        sol1.qty_delivered = sol1.product_uom_qty
        self.assertFalse(visit.is_completed)
        sol2.qty_delivered = sol2.product_uom_qty
        self.assertTrue(visit.is_completed)
        self.assertFalse(visit.is_invoiced)

    def test_next_visit_lines_do_not_count(self):
        so, visit, (sol1,) = self._order_with_visit(1)
        visit_b = self._generate_visit(so, label="Visit B")
        visit_b.so_section_id.sequence = 10
        sol_b = self._generate_sale_order_line(so)
        sol_b.sequence = 11
        so.action_confirm()
        sol1.qty_delivered = sol1.product_uom_qty
        self.assertTrue(visit.is_completed)
        self.assertFalse(visit_b.is_completed)
        sol_b.qty_delivered = sol_b.product_uom_qty
        self.assertTrue(visit_b.is_completed)

    def test_notes_and_subsections_ignored(self):
        so, visit, (sol1,) = self._order_with_visit(1)
        self.env["sale.order.line"].create(
            [
                {
                    "order_id": so.id,
                    "display_type": "line_note",
                    "name": "Synthetic note",
                    "sequence": 5,
                },
                {
                    "order_id": so.id,
                    "display_type": "line_subsection",
                    "name": "Synthetic subsection",
                    "sequence": 6,
                },
            ]
        )
        so.action_confirm()
        sol1.qty_delivered = sol1.product_uom_qty
        self.assertTrue(visit.is_completed)

    def test_visit_without_lines_not_completed(self):
        so = self._generate_sale_order(partner=self.customer)
        visit = self._generate_visit(so, label="Empty visit")
        self.assertFalse(visit.is_completed)
        self.assertFalse(visit.is_invoiced)

    def test_invoiced_only_when_all_lines_invoiced(self):
        so, visit, lines = self._order_with_visit(2)
        so.action_confirm()
        visit.task_id.action_fsm_validate()
        self.assertTrue(visit.is_completed)
        self.assertFalse(visit.is_invoiced)
        self._invoice_sale_order(so)
        self.assertTrue(visit.is_invoiced)

    # 2. Partial visit ----------------------------------------------------

    def test_partial_visit_delivers_done_not_cancelled(self):
        so, visit, (sol_open, sol_done, sol_cancel) = self._order_with_visit(3)
        so.action_confirm()
        sol_done.task_id.state = "1_done"
        sol_cancel.task_id.state = "1_canceled"
        self.assertEqual(sol_done.qty_delivered, 0)

        visit.task_id.action_fsm_validate()

        self.assertEqual(sol_open.task_id.state, "1_done")
        self.assertEqual(sol_open.qty_delivered, sol_open.product_uom_qty)
        self.assertEqual(sol_done.qty_delivered, sol_done.product_uom_qty)
        self.assertTrue(sol_done.task_id.fsm_done)
        self.assertEqual(sol_cancel.task_id.state, "1_canceled")
        self.assertEqual(sol_cancel.qty_delivered, 0)
        self.assertFalse(sol_cancel.task_id.fsm_done)
        # The cancelled line is not delivered: the visit is not Completed.
        self.assertFalse(visit.is_completed)

    # 3. Reopen, not invoiced -----------------------------------------------

    def test_reopen_uninvoiced_visit_undelivers_lines(self):
        so, visit, lines = self._order_with_visit(2)
        so.action_confirm()
        visit_task = visit.task_id
        visit_task.action_fsm_validate()
        self.assertTrue(all(l.qty_delivered == l.product_uom_qty for l in lines))
        self.assertFalse(visit_task.display_mark_as_done_primary)
        self.assertFalse(visit_task.display_mark_as_done_secondary)

        visit_task.state = "01_in_progress"

        self.assertEqual(lines.mapped("qty_delivered"), [0.0, 0.0])
        self.assertFalse(visit_task.fsm_done)
        self.assertFalse(any(lines.task_id.mapped("fsm_done")))
        self.assertTrue(
            visit_task.display_mark_as_done_primary
            or visit_task.display_mark_as_done_secondary
        )
        self.assertFalse(visit.is_completed)

        # Marking it done again delivers the lines again.
        visit_task.action_fsm_validate()
        self.assertTrue(all(l.qty_delivered == l.product_uom_qty for l in lines))
        self.assertTrue(visit.is_completed)

    def test_reopen_keeps_cancelled_line_undelivered(self):
        so, visit, (sol_ok, sol_cancel) = self._order_with_visit(2)
        so.action_confirm()
        sol_cancel.task_id.state = "1_canceled"
        visit.task_id.action_fsm_validate()
        visit.task_id.state = "01_in_progress"
        self.assertEqual(sol_ok.qty_delivered, 0)
        self.assertEqual(sol_cancel.qty_delivered, 0)
        self.assertEqual(sol_cancel.task_id.state, "1_canceled")

    # 4. Reopen, invoiced ---------------------------------------------------

    def test_reopen_invoiced_visit_keeps_lines_and_warns(self):
        so, visit, lines = self._order_with_visit(2)
        so.action_confirm()
        visit_task = visit.task_id
        visit_task.action_fsm_validate()
        self._invoice_sale_order(so)
        messages_before = visit_task.message_ids

        visit_task.state = "01_in_progress"

        self.assertTrue(all(l.qty_delivered == l.product_uom_qty for l in lines))
        self.assertFalse(visit_task.fsm_done)
        new_messages = visit_task.message_ids - messages_before
        warning = new_messages.filtered(lambda m: "déjà facturée" in (m.body or ""))
        self.assertEqual(len(warning), 1)
        body = warning.body
        self.assertIn("already invoiced", body)
        self.assertLess(body.index("déjà facturée"), body.index("already invoiced"))
        for line in lines:
            self.assertIn(line.task_id.name, body)

    # 5. Work Executed column -------------------------------------------------

    def _validated_in_work_executed(self):
        so, visit, lines = self._order_with_visit(1)
        so.action_confirm()
        visit_task = visit.task_id
        visit_task.action_fsm_validate()
        work_executed = self.env.ref("bemade_fsm.planning_project_stage_work_completed")
        # What Durpro does on « Mark as done »: Work Executed, status open.
        visit_task.write({"stage_id": work_executed.id, "state": "01_in_progress"})
        self.assertEqual(lines.qty_delivered, lines.product_uom_qty)
        self.assertTrue(visit_task.fsm_done)
        return visit_task, lines

    def test_leaving_work_executed_reopens(self):
        visit_task, lines = self._validated_in_work_executed()
        open_stage = self.env["project.task.type"].create(
            {"name": "Synthetic open column", "fold": False,
             "project_ids": [(4, visit_task.project_id.id)]}
        )
        visit_task.stage_id = open_stage
        self.assertEqual(lines.qty_delivered, 0)
        self.assertFalse(visit_task.fsm_done)

    def test_work_executed_to_folded_column_keeps_delivery(self):
        visit_task, lines = self._validated_in_work_executed()
        folded = self.env["project.task.type"].create(
            {"name": "Synthetic folded column", "fold": True,
             "project_ids": [(4, visit_task.project_id.id)]}
        )
        visit_task.stage_id = folded
        self.assertEqual(lines.qty_delivered, lines.product_uom_qty)
        self.assertTrue(visit_task.fsm_done)

    # 6. Cancel a validated visit -----------------------------------------

    def test_cancel_uninvoiced_visit_undelivers_lines(self):
        so, visit, lines = self._order_with_visit(2)
        so.action_confirm()
        visit_task = visit.task_id
        visit_task.action_fsm_validate()
        self.assertEqual(visit_task.state, "1_done")
        self.assertTrue(all(l.qty_delivered == l.product_uom_qty for l in lines))

        visit_task.state = "1_canceled"

        self.assertEqual(visit_task.state, "1_canceled")
        self.assertEqual(lines.mapped("qty_delivered"), [0.0, 0.0])
        self.assertFalse(visit_task.fsm_done)
        self.assertFalse(any(lines.task_id.mapped("fsm_done")))
        self.assertFalse(visit.is_completed)

    def test_cancel_invoiced_visit_keeps_lines_and_warns(self):
        so, visit, lines = self._order_with_visit(2)
        so.action_confirm()
        visit_task = visit.task_id
        visit_task.action_fsm_validate()
        self._invoice_sale_order(so)
        messages_before = visit_task.message_ids

        visit_task.state = "1_canceled"

        self.assertTrue(all(l.qty_delivered == l.product_uom_qty for l in lines))
        self.assertFalse(visit_task.fsm_done)
        new_messages = visit_task.message_ids - messages_before
        warning = new_messages.filtered(lambda m: "déjà facturée" in (m.body or ""))
        self.assertEqual(len(warning), 1)
        body = warning.body
        self.assertIn("already invoiced", body)
        self.assertLess(body.index("déjà facturée"), body.index("already invoiced"))
        for line in lines:
            self.assertIn(line.task_id.name, body)

    # 7. No-ops -------------------------------------------------------------

    def test_cancel_never_validated_visit_changes_nothing(self):
        so, visit, (sol1,) = self._order_with_visit(1)
        so.action_confirm()
        sol1.qty_delivered = 1.0  # set by hand
        visit.task_id.state = "1_canceled"
        self.assertEqual(sol1.qty_delivered, 1.0)

    def test_reopen_never_validated_visit_changes_nothing(self):
        so, visit, (sol1,) = self._order_with_visit(1)
        so.action_confirm()
        sol1.qty_delivered = 1.0  # set by hand
        visit.task_id.state = "1_canceled"
        visit.task_id.state = "01_in_progress"
        self.assertEqual(sol1.qty_delivered, 1.0)
