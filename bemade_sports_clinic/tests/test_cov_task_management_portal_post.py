from datetime import date, timedelta

from odoo import fields
from odoo.tests import tagged

from .portal_cov_common import PortalCovCommon


@tagged('-at_install', 'post_install')
class TestCovTaskManagementPortalPost(PortalCovCommon):
    """POST-route sampling for the task/activity portal (activity actions).
    Task 1804: done / delete / reassign are the kit's routes (its suite)."""

    def test_reschedule_activity(self):
        # Task 1807: the kit's « Postpone » (the legacy route is gone).
        self._login_tp()
        resp = self.url_open('/my/app/activities/%s/postpone' % self.act_player.id, data={
            'csrf_token': self._csrf(), 'when': 'date', 'date': '2031-12-31',
        })
        self.assertEqual(resp.status_code, 200)
        self.act_player.invalidate_recordset(['date_deadline'])
        self.assertEqual(self.act_player.date_deadline, date(2031, 12, 31))

    def test_reschedule_activity_missing_deadline(self):
        self._login_tp()
        original = self.act_player.date_deadline
        self.url_open('/my/app/activities/%s/postpone' % self.act_player.id, data={
            'csrf_token': self._csrf(), 'when': 'date',
        })
        self.act_player.invalidate_recordset(['date_deadline'])
        self.assertEqual(self.act_player.date_deadline, original, "no deadline -> no change")

    def test_create_activity_submit_happy(self):
        self._login_tp()
        resp = self.url_open('/my/activity/save', data={
            'csrf_token': self._csrf(),
            'model': 'sports.patient', 'res_id': self.player.id,
            'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
            'summary': 'Created Activity', 'user_id': self.tp.id,
            'date_deadline': str(fields.Date.today() + timedelta(days=30)),  # always in the future
        })
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(self.env['mail.activity'].search([
            ('res_model', '=', 'sports.patient'), ('res_id', '=', self.player.id),
            ('summary', '=', 'Created Activity')]),
            "the activity should have been created")

    def test_create_activity_submit_missing_fields(self):
        self._login_tp()
        before = self.env['mail.activity'].search_count([
            ('res_model', '=', 'sports.patient'), ('res_id', '=', self.player.id)])
        resp = self.url_open('/my/activity/save', data={
            'csrf_token': self._csrf(),
            'model': 'sports.patient', 'res_id': self.player.id,
            'summary': 'No type/user/deadline',  # missing required fields
        })
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.env['mail.activity'].search_count([
            ('res_model', '=', 'sports.patient'), ('res_id', '=', self.player.id)]),
            before, "no activity should be created when required fields are missing")
