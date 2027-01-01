"""Task 1836 — the matching queue and the reminders.

Acceptance criteria:

* UC-Q1 The team's « Consents to match » (therapists of the team, clinic
  admins) lists the pending submissions with the typed identity; the home
  « To do » has a « Consents to match » line per team. Coaches see neither.
* UC-Q2 « Match with … » (a player of the team) records the consent with
  the submission's original time, signature and decisions (channel « Team
  QR code », recorded by the therapist who matched). A player of another
  team is refused.
* UC-Q3 « Reject » (with a reason) closes the submission; nothing recorded.
* UC-Q4 Pending submissions older than 60 days are purged by the daily cron
  (logged, ids only); newer ones stay.
* UC-R1 The daily reminder e-mails the team's head therapist 30 and 7 days
  before the organization's renewal day and its coach deadline: the counts
  of consents missing / to renew and a reminder to share the team link.
  Other days: nothing. No e-mail to families.
"""
from datetime import date, timedelta

from odoo import fields
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

import base64

from .consent_common_1816 import PNG_1PX
from .consent_links_common_1836 import ConsentLinks1836Common


@tagged('post_install', '-at_install', 'bsc_1836')
class TestConsentQueue1836(ConsentLinks1836Common):

    def _submission(self, first='Pat', last='Onne', dob='2011-03-10', **extra):
        link, _token = self._team_link()
        vals = {
            'first_name': first, 'last_name': last, 'date_of_birth': dob,
            'holder_name': '%s %s' % (first, last),
            'purposes': {self.purposes['care'].id: True, self.purposes['coaches'].id: False},
            'signature': base64.b64encode(PNG_1PX),
            'ip': '10.0.0.1',
        }
        vals.update(extra)
        matched = link._sc_submit(vals)
        self.assertFalse(matched)
        return self.env['sports.consent.submission'].search(
            [('team_id', '=', self.team_a.id)], order='id desc', limit=1)

    # -- UC-Q1 ----------------------------------------------------------------
    def test_queue_listed(self):
        sub = self._submission()
        self._login_tp()
        page = self.url_open('/my/team/%s/consent' % self.team_a.id).text
        self.assertIn('data-sc-consent-submission="%s"' % sub.id, page)
        self.assertIn('Onne', page)
        # The home « To do » line (data level: /my/home differs with website).
        Dash = self.env['portal.kit.dashboard']
        data = Dash.with_user(self.tp)._sc_data_todo(self.team_a, ['consent_match'])
        self.assertEqual(data['consent_match'], [(self.team_a, 1)])
        self.assertNotIn('consent_match', Dash.with_user(self.coach)._sc_data_todo(self.team_a, ['consent_match']))
        self._login_coach()
        page = self.url_open('/my/team/%s/consent' % self.team_a.id).text
        self.assertNotIn('data-sc-consent-submission', page)

    # -- UC-Q2 ----------------------------------------------------------------
    def test_match(self):
        sub = self._submission()
        submitted_at = sub.submitted_at
        self._login_tp()
        self.url_open('/my/consent/submission/%s/match' % sub.id, data={
            'csrf_token': self._csrf(), 'player_id': self.player_b.id})
        self.assertEqual(sub.state, 'pending')
        self.url_open('/my/consent/submission/%s/match' % sub.id, data={
            'csrf_token': self._csrf(), 'player_id': self.player.id})
        self.assertEqual(sub.state, 'matched')
        record = sub.record_id
        self.assertEqual(record.patient_id, self.player)
        self.assertEqual(record.given_at, submitted_at)
        self.assertEqual(record.channel, 'team_qr')
        self.assertEqual(record.recorded_by_id, self.tp)
        self.assertEqual(record.signature, sub.signature)
        decisions = {line.purpose_id.code: line.decision for line in record.line_ids}
        self.assertEqual(decisions['care'], 'given')
        self.assertEqual(decisions['coaches'], 'refused')
        self.assertEqual(sub.resolved_by_id, self.tp)

    def test_coach_cannot_match(self):
        sub = self._submission()
        self._login_coach()
        self.url_open('/my/consent/submission/%s/match' % sub.id, data={
            'csrf_token': self._csrf(), 'player_id': self.player.id})
        self.assertEqual(sub.state, 'pending')

    # -- UC-Q3 ----------------------------------------------------------------
    def test_reject(self):
        sub = self._submission()
        self._login_tp()
        self.url_open('/my/consent/submission/%s/reject' % sub.id, data={
            'csrf_token': self._csrf(), 'reason': 'CN not our athlete'})
        self.assertEqual(sub.state, 'rejected')
        self.assertEqual(sub.reject_reason, 'CN not our athlete')
        self.assertFalse(sub.record_id)

    # -- UC-Q4 ----------------------------------------------------------------
    @mute_logger('odoo.addons.bemade_sports_clinic.models.consent_link')
    def test_purge(self):
        old = self._submission(first='Old')
        new = self._submission(first='New')
        self.env.cr.execute("UPDATE sports_consent_submission SET submitted_at = %s WHERE id = %s",
                            [fields.Datetime.now() - timedelta(days=61), old.id])
        self.env['sports.consent.submission'].invalidate_model()
        self.env['sports.consent.submission']._cron_sc_purge()
        self.assertFalse(old.exists())
        self.assertTrue(new.exists())

    # -- UC-R1 ----------------------------------------------------------------
    def _reminder_mails(self):
        return self.env['mail.mail'].sudo().search([('email_to', 'ilike', 'cn.head@example.com')])

    def test_reminders(self):
        Team = self.env['sports.team']
        self.org.write({'consent_renewal_month': 8, 'consent_renewal_day': 1,
                        'consent_coach_deadline': date(2027, 9, 15)})
        Team._cron_sc_consent_reminders(today=date(2027, 5, 1))
        self.assertFalse(self._reminder_mails())
        Team._cron_sc_consent_reminders(today=date(2027, 7, 2))   # 30 days before 08-01
        mails = self._reminder_mails()
        self.assertEqual(len(mails), 1)
        body = mails.body_html
        self.assertIn('PC Team A', body)
        self.assertIn('/my/team/%s/consent' % self.team_a.id, body)
        self.assertIn('data-sc-reminder-missing="2"', body)
        for name in (r'\bPat\b', r'\bKid\b', r'\bThree\b'):
            self.assertNotRegex(body, name)
        Team._cron_sc_consent_reminders(today=date(2027, 7, 25))  # 7 days before
        Team._cron_sc_consent_reminders(today=date(2027, 9, 8))   # 7 days before the deadline
        self.assertEqual(len(self._reminder_mails()), 3)
        self.assertFalse(self.env['mail.mail'].sudo().search([('email_to', 'ilike', 'cn.mother@example.com')]))
        self.assertFalse(self.env['mail.mail'].sudo().search([('email_to', 'ilike', 'cn.patone@example.com')]))
