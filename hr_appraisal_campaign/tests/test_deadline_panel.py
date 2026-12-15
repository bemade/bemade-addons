"""Use case — the evaluation shows its period and deadlines, the next one standing out.

Acceptance criteria:
- The form shows the period the campaign covers and every deadline of the campaign,
  read-only; the steps already behind the evaluation are marked done.
- The next deadline stands out in a banner: « Your deadline … » for the person who must
  act now (employee at the self-evaluation, evaluator at the manager evaluation,
  calibrators at calibration), « Next deadline … in the hands of … » for the others.
- The banner says how far the deadline is (in N days / due today / overdue by N days)
  and turns red once overdue.
- The results show no empty « Rating » column before the final grades are visible.
"""

from freezegun import freeze_time

from odoo.tests import tagged

from .common import CampaignCase


@tagged("post_install", "-at_install")
class TestDeadlinePanel(CampaignCase):
    def _panel(self, appraisal, user):
        appraisal.invalidate_recordset(["campaign_deadline_html"])
        return str(appraisal.with_user(user).with_context(lang="en_US").campaign_deadline_html)

    @freeze_time("2026-11-26")
    def test_employee_sees_own_deadline(self):
        appraisal = self.launch()
        html = self._panel(appraisal, self.employee_user)
        self.assertIn("Your deadline: submit your self-evaluation by 12/01/2026", html)
        self.assertIn("In 5 days", html)
        self.assertIn("alert-primary", html)
        self.assertIn("Period evaluated:", html)
        self.assertIn("01/01/2026", html)
        self.assertIn("12/31/2026", html)
        for deadline in ("12/10/2026", "12/15/2026", "12/20/2026"):
            self.assertIn(deadline, html)

    @freeze_time("2026-12-03")
    def test_overdue_for_employee_and_shown_to_manager(self):
        appraisal = self.launch()
        html = self._panel(appraisal, self.employee_user)
        self.assertIn("Overdue by 2 day(s)", html)
        self.assertIn("alert-danger", html)
        html = self._panel(appraisal, self.manager_user)
        self.assertIn("Next deadline: Self-evaluation, 12/01/2026", html)
        self.assertIn("In the hands of Test Employee Alpha", html)
        self.assertNotIn("Your deadline", html)

    @freeze_time("2026-12-10")
    def test_manager_deadline_after_submission(self):
        appraisal = self.launch()
        self.set_self(appraisal, [3] * self.n_criteria)
        appraisal.with_user(self.employee_user).action_campaign_submit_self()
        if appraisal.campaign_step != "manager_eval":
            self.skipTest("a company module chains a step after the self-evaluation")
        html = self._panel(appraisal, self.manager_user)
        self.assertIn("Your deadline: submit your evaluation by 12/10/2026", html)
        self.assertIn("Due today", html)
        self.assertIn("alert-warning", html)
        self.assertIn("text-decoration-line-through", html)  # self-evaluation done
        html = self._panel(appraisal, self.employee_user)
        self.assertIn("In the hands of Test Manager Beta", html)

    def test_no_empty_rating_column_before_final(self):
        appraisal = self.launch()
        appraisal.invalidate_recordset(["campaign_results_html"])
        html = str(appraisal.with_user(self.employee_user).with_context(
            lang="en_US").campaign_results_html)
        self.assertIn("Self-evaluation", html)
        self.assertNotIn("<th>Rating</th>", html)
