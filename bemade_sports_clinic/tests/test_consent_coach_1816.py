"""Task 1816 — what coaches see, following the consent to share with them.

Acceptance criteria:

* UC-1 Before the organization's ``consent_coach_deadline``, a coach of the
  team keeps today's view of a player without any consent (injuries,
  documents, note history).
* UC-2 A recorded refusal, or a withdrawal, of ``coaches`` hides the
  details AT ONCE, whatever the deadline: the coach (ORM and JSON-RPC)
  no longer finds the player's injuries, documents or note history; the
  therapist still does; a coach of another team never did.
* UC-3 After the deadline, a player without a valid ``coaches`` consent is
  restricted; one with a given consent is not.
* UC-4 A restricted player's page, for the coach, shows « Unavailable » /
  « Available » only (no Match / Practice pills, no training
  recommendation, no return date); the therapist's page is unchanged; over
  RPC the coach reads the restrictions text and return dates as empty.
* UC-5 The coach's change feed has nothing for a restricted player.
* UC-6 A coach may still report an injury for a restricted player (care is
  never blocked).
"""
from datetime import date, datetime, timedelta

from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from .consent_common_1816 import Consent1816Common


@tagged('post_install', '-at_install', 'bsc_1816')
class TestConsentCoach1816(Consent1816Common):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.document = cls.env['sports.injury.document'].create({
            'patient_id': cls.player.id, 'injury_id': cls.injury.id, 'name': 'CN doc',
            'file_name': 'cn.txt', 'file_content': 'Y24='})
        cls.injury.write({'external_notes': 'CN external note'})

    def _coach_sees(self, user=None):
        user = user or self.coach
        env = self.env(user=user)
        return {
            'injury': bool(env['sports.patient.injury'].search([('id', '=', self.injury.id)])),
            'document': bool(env['sports.injury.document'].search([('id', '=', self.document.id)])),
            'history': bool(env['sports.injury.note.history'].search([('injury_id', '=', self.injury.id)])),
        }

    def _withdraw_after_deadline(self):
        self.org.consent_coach_deadline = date.today() - timedelta(days=1)
        self.env.invalidate_all()

    # -- UC-1 ---------------------------------------------------------------
    def test_before_deadline_today_view(self):
        self.assertFalse(self.player.sc_coach_restricted)
        self.assertEqual(self._coach_sees(), {'injury': True, 'document': True, 'history': True})

    # -- UC-2 ---------------------------------------------------------------
    def test_refusal_hides_at_once(self):
        self._consent(self.player, datetime.now(), {'care': 'given', 'coaches': 'refused'})
        self.assertTrue(self.player.sc_coach_restricted)
        self.assertEqual(self._coach_sees(), {'injury': False, 'document': False, 'history': False})
        with mute_logger('odoo.addons.base.models.ir_rule'), self.assertRaises(AccessError):
            self.injury.with_user(self.coach).read(['diagnosis'])
        # The therapist keeps everything.
        self.assertEqual(self._coach_sees(self.tp), {'injury': True, 'document': True, 'history': True})
        # Internal users are not limited.
        self.assertTrue(self.env['sports.patient.injury'].search([('id', '=', self.injury.id)]))

    def test_withdrawal_hides_at_once(self):
        rec = self._consent(self.player, datetime.now() - timedelta(days=1), {'care': 'given', 'coaches': 'given'})
        self.assertTrue(self._coach_sees()['injury'])
        self.env['sports.consent.withdrawal'].create({
            'record_id': rec.id, 'purpose_id': self.purposes['coaches'].id})
        self.assertEqual(self._coach_sees(), {'injury': False, 'document': False, 'history': False})

    def test_rpc_probe(self):
        self._consent(self.player, datetime.now(), {'care': 'given', 'coaches': 'refused'})
        self._login_coach()
        found = self._jsonrpc('/web/dataset/call_kw/sports.patient.injury/search_count',
                              model='sports.patient.injury', method='search_count',
                              args=[[('patient_id', '=', self.player.id)]], kwargs={})
        self.assertEqual(found, 0)
        rows = self._jsonrpc('/web/dataset/call_kw/sports.patient/read',
                             model='sports.patient', method='read', args=[[self.player.id]],
                             kwargs={'fields': ['training_recommendation', 'predicted_return_date', 'match_status']})
        self.assertFalse(rows[0]['training_recommendation'])
        self.assertEqual(rows[0]['match_status'], 'no')

    # -- UC-3 ---------------------------------------------------------------
    def test_after_deadline(self):
        self._withdraw_after_deadline()
        self.assertTrue(self.player.sc_coach_restricted)
        self.assertFalse(self._coach_sees()['injury'])
        self.assertIn(self.player.id, self.env['sports.patient']._sc_coach_restricted_ids())
        self.assertEqual(self.env['sports.patient'].search(
            [('sc_coach_restricted', '=', True), ('id', '=', self.player.id)]), self.player)
        self._consent(self.player, datetime.now(), {'care': 'given', 'coaches': 'given'})
        self.player.invalidate_recordset(['sc_coach_restricted'])
        self.assertFalse(self.player.sc_coach_restricted)
        self.assertTrue(self._coach_sees()['injury'])
        # A coach of another team never saw it.
        self.assertFalse(self._coach_sees(self.coach_b)['injury'])

    # -- UC-4 ---------------------------------------------------------------
    def test_player_page_availability_only(self):
        self._withdraw_after_deadline()
        self._login_coach()
        page = self.url_open('/my/player?player_id=%s' % self.player.id).text
        self.assertIn('Unavailable', page)
        self.assertNotIn('CN1816 no sprinting', page)
        self.assertNotIn('data-pk-pill-key="match"', page)
        row = self.player.with_user(self.coach)._sc_row_status()
        self.assertEqual(len(row['pills']), 1)
        self.assertEqual(row['injuries'], 0)
        self._login_tp()
        page = self.url_open('/my/player?player_id=%s' % self.player.id).text
        self.assertIn('CN1816 no sprinting', page)
        self.assertIn('data-pk-pill-key="match"', page)

    def test_available_label(self):
        self._withdraw_after_deadline()
        self.player.write({'match_status': 'yes', 'practice_status': 'yes'})
        pills = self.player.with_user(self.coach)._sc_status_pills()
        self.assertEqual([p['text'] for p in pills], ['Available to play'])

    # -- UC-5 ---------------------------------------------------------------
    def test_change_feed_empty(self):
        self._withdraw_after_deadline()
        self.assertEqual(self.player._dashboard_change_items('coach'), [])
        self.assertFalse(self.env['sports.patient']._dashboard_visible_injuries(self.player, 'coach'))
        self.assertTrue(self.env['sports.patient']._dashboard_visible_injuries(self.player, 'tp'))

    # -- UC-6 ---------------------------------------------------------------
    def test_coach_still_reports(self):
        self._consent(self.player, datetime.now(), {'care': 'given', 'coaches': 'refused'})
        injury = self.env['sports.patient.injury'].with_user(self.coach).create({
            'patient_id': self.player.id, 'diagnosis': 'CN new report'})
        self.assertTrue(injury.sudo().exists())
