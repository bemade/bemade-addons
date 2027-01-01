"""Task 1816 — what coaches see, following the consents (owner rule
2026-12-19: the « coaches » purpose gates INJURY DETAIL only).

Acceptance criteria:

* UC-1 Before the organization's ``consent_coach_deadline``, a coach of the
  team keeps today's view of a player without any consent: Match / Practice
  pills, training recommendation, return date, medical alerts, injuries,
  documents and note history.
* UC-2 « Care » given and « Coaches » refused (or withdrawn), whatever the
  deadline: the coach still sees the BASICS — the normal Match / Practice
  pills, the training recommendation and its stamp, the predicted / actual
  return date and the medical-alert pills (page, cards and RPC) — but no
  injury DETAIL: no injury (list, diagnosis), document, note history, change
  feed, recent change, digest line or new-injury scan; the therapist keeps
  everything; a coach of another team never saw it.
* UC-3 After the deadline, « Care » given and « Coaches » not given: the
  same as UC-2 (basics, no detail); both given: the full view.
* UC-4 After the deadline, NO consent recorded (or « Care » not validly
  given): the coach sees the player's NAME only — no availability pill, no
  training text, no return date, no medical alert, no injury detail (page,
  cards, row detail, RPC, critical items); the Info tab's identity, teams
  and emergency contacts stay. The therapist's page is unchanged.
* UC-5 A coach may still report an injury for a restricted player (care is
  never blocked).
* UC-6 (owner decision 2026-12-20) « Care » explicitly REFUSED or WITHDRAWN
  restricts the coach exactly like the deadline passing, at once, even
  BEFORE the deadline: name only (UC-4), on the ORM, RPC and page paths.
  Before the deadline, « Care » simply not recorded keeps the normal view.
  « Coaches » refused / withdrawn hides the injury detail at once (UC-2).
"""
from datetime import date, datetime, timedelta

from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from .consent_common_1816 import Consent1816Common

TRAINING = 'CN1816 no sprinting'
CRITICAL = 'CN1816 synthetic allergen'


@tagged('post_install', '-at_install', 'bsc_1816')
class TestConsentCoach1816(Consent1816Common):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.document = cls.env['sports.injury.document'].create({
            'patient_id': cls.player.id, 'injury_id': cls.injury.id, 'name': 'CN doc',
            'file_name': 'cn.txt', 'file_content': 'Y24='})
        cls.injury.write({'external_notes': 'CN external note'})
        cls.player.write({
            'predicted_return_date': date.today() + timedelta(days=20),
            'medical_alert_level': 'urgent',
        })
        cls.critical = cls.env['sports.patient.critical.item'].create({
            'patient_id': cls.player.id, 'family': 'medical_alert', 'name': CRITICAL,
            'life_threatening': True})

    # -- helpers -------------------------------------------------------------
    def _coach_sees(self, user=None):
        """The injury DETAIL the user finds (ORM, as the user)."""
        user = user or self.coach
        env = self.env(user=user)
        return {
            'injury': bool(env['sports.patient.injury'].search([('id', '=', self.injury.id)])),
            'document': bool(env['sports.injury.document'].search([('id', '=', self.document.id)])),
            'history': bool(env['sports.injury.note.history'].search([('injury_id', '=', self.injury.id)])),
        }

    def _pass_deadline(self):
        self.org.consent_coach_deadline = date.today() - timedelta(days=1)
        self.env.invalidate_all()

    def _pill_keys(self, user=None):
        return [p['key'] for p in self.player.with_user(user or self.coach)._sc_status_pills()]

    def _medical_keys(self, user=None):
        return [p['key'] for p in self.player.with_user(user or self.coach)._sc_medical_pills(tp=False)]

    def _assert_basics(self):
        self.assertEqual(self._pill_keys(), ['match', 'practice'])
        row = self.player.with_user(self.coach)._sc_row_status()
        self.assertEqual(len(row['pills']), 2)
        self.assertEqual(self._medical_keys(), ['medical_alert'])
        self.assertTrue(self.player.with_user(self.coach)._sc_card_medical_pills(tp=False).get(self.player.id))

    def _assert_no_detail(self):
        self.assertEqual(self._coach_sees(), {'injury': False, 'document': False, 'history': False})
        self.assertEqual(self.player._dashboard_change_items('coach'), [])
        self.assertFalse(self.env['sports.patient']._dashboard_visible_injuries(self.player, 'coach'))
        self.assertEqual(self.player.with_user(self.coach)._sc_row_status()['injuries'], 0)

    def _rpc_read(self, fnames):
        self._login_coach()
        return self._jsonrpc('/web/dataset/call_kw/sports.patient/read',
                             model='sports.patient', method='read', args=[[self.player.id]],
                             kwargs={'fields': fnames})[0]

    # -- UC-1 ---------------------------------------------------------------
    def test_before_deadline_today_view(self):
        self.assertFalse(self.player.sc_coach_restricted)
        self.assertFalse(self.player.sc_coach_name_only)
        self.assertEqual(self._coach_sees(), {'injury': True, 'document': True, 'history': True})
        self._assert_basics()
        self.assertEqual(self.player.with_user(self.coach)._sc_row_status()['injuries'], 1)

    # -- UC-2 ---------------------------------------------------------------
    def test_coaches_refused_basics_without_detail(self):
        self._consent(self.player, datetime.now(), {'care': 'given', 'coaches': 'refused'})
        self.assertTrue(self.player.sc_coach_restricted)
        self.assertFalse(self.player.sc_coach_name_only)
        self._assert_no_detail()
        self._assert_basics()
        with mute_logger('odoo.addons.base.models.ir_rule'), self.assertRaises(AccessError):
            self.injury.with_user(self.coach).read(['diagnosis'])
        # The therapist keeps everything; internal users are not limited.
        self.assertEqual(self._coach_sees(self.tp), {'injury': True, 'document': True, 'history': True})
        self.assertTrue(self.env['sports.patient.injury'].search([('id', '=', self.injury.id)]))
        # A coach of another team never saw it.
        self.assertFalse(self._coach_sees(self.coach_b)['injury'])

    def test_coaches_withdrawn_hides_detail_at_once(self):
        rec = self._consent(self.player, datetime.now() - timedelta(days=1),
                            {'care': 'given', 'coaches': 'given'})
        self.assertTrue(self._coach_sees()['injury'])
        self.env['sports.consent.withdrawal'].create({
            'record_id': rec.id, 'purpose_id': self.purposes['coaches'].id})
        self._assert_no_detail()
        self._assert_basics()

    def test_coaches_refused_rpc(self):
        self._consent(self.player, datetime.now(), {'care': 'given', 'coaches': 'refused'})
        row = self._rpc_read(['training_recommendation', 'predicted_return_date', 'match_status',
                              'practice_status', 'medical_alert_level', 'injury_ids',
                              'active_injury_count'])
        self.assertEqual(row['training_recommendation'], TRAINING)
        self.assertTrue(row['predicted_return_date'])
        self.assertEqual(row['match_status'], 'no')
        self.assertEqual(row['medical_alert_level'], 'urgent')
        self.assertEqual(row['injury_ids'], [])
        self.assertFalse(row['active_injury_count'])
        found = self._jsonrpc('/web/dataset/call_kw/sports.patient.injury/search_count',
                              model='sports.patient.injury', method='search_count',
                              args=[[('patient_id', '=', self.player.id)]], kwargs={})
        self.assertEqual(found, 0)

    def test_coaches_refused_page(self):
        self._consent(self.player, datetime.now(), {'care': 'given', 'coaches': 'refused'})
        self._login_coach()
        page = self.url_open('/my/player?player_id=%s' % self.player.id).text
        self.assertIn(TRAINING, page)
        self.assertIn('data-pk-pill-key="match"', page)
        self.assertIn('data-pk-pill-key="practice"', page)
        self.assertIn('data-sc-return-kind', page)
        self.assertNotIn('Sprain', page)

    # -- UC-3 ---------------------------------------------------------------
    def test_after_deadline_care_only(self):
        self._pass_deadline()
        self._consent(self.player, datetime.now(), {'care': 'given'})
        self.env.invalidate_all()
        self.assertTrue(self.player.sc_coach_restricted)
        self.assertFalse(self.player.sc_coach_name_only)
        self._assert_no_detail()
        self._assert_basics()

    def test_after_deadline_both_given(self):
        self._pass_deadline()
        self._consent(self.player, datetime.now(), {'care': 'given', 'coaches': 'given'})
        self.env.invalidate_all()
        self.assertFalse(self.player.sc_coach_restricted)
        self.assertFalse(self.player.sc_coach_name_only)
        self.assertEqual(self._coach_sees(), {'injury': True, 'document': True, 'history': True})
        self._assert_basics()

    # -- UC-4 ---------------------------------------------------------------
    def _assert_name_only(self):
        self.assertTrue(self.player.sc_coach_name_only)
        self.assertIn(self.player.id, self.env['sports.patient']._sc_coach_name_only_ids())
        self.assertEqual(self.env['sports.patient'].search(
            [('sc_coach_name_only', '=', True), ('id', '=', self.player.id)]), self.player)
        self._assert_no_detail()
        self.assertEqual(self._pill_keys(), [])
        self.assertEqual(self.player.with_user(self.coach)._sc_row_status()['pills'], [])
        self.assertEqual(self._medical_keys(), [])
        self.assertFalse(self.player.with_user(self.coach)._sc_card_medical_pills(tp=False).get(self.player.id))
        self.assertFalse(self.env['sports.patient.critical.item'].with_user(self.coach).search(
            [('id', '=', self.critical.id)]))
        # The therapist keeps everything.
        self.assertEqual(self._pill_keys(self.tp), ['match', 'practice'])
        self.assertEqual(self._coach_sees(self.tp), {'injury': True, 'document': True, 'history': True})
        self.assertTrue(self.env['sports.patient.critical.item'].with_user(self.tp).search(
            [('id', '=', self.critical.id)]))

    def test_after_deadline_no_consent_name_only(self):
        self._pass_deadline()
        self._assert_name_only()

    def test_after_deadline_care_refused_name_only(self):
        self._pass_deadline()
        self._consent(self.player, datetime.now(), {'care': 'refused', 'coaches': 'given'})
        self.env.invalidate_all()
        self._assert_name_only()

    def test_name_only_rpc(self):
        self._pass_deadline()
        row = self._rpc_read(['name', 'training_recommendation', 'last_training_recommendation_info',
                              'predicted_return_date', 'match_status', 'practice_status',
                              'medical_alert_level', 'allergy_level', 'injury_ids'])
        self.assertTrue(row['name'])
        for fname in ('training_recommendation', 'last_training_recommendation_info',
                      'predicted_return_date', 'match_status', 'practice_status',
                      'medical_alert_level', 'allergy_level'):
            self.assertFalse(row[fname], fname)
        self.assertEqual(row['injury_ids'], [])

    def test_name_only_pages(self):
        self._pass_deadline()
        self._login_coach()
        page = self.url_open('/my/player?player_id=%s' % self.player.id).text
        self.assertIn('Pat', page)
        self.assertNotIn(TRAINING, page)
        self.assertNotIn('data-pk-pill-key="match"', page)
        self.assertNotIn('data-sc-return-kind', page)
        self.assertNotIn('data-pk-section="player.medical"', page)
        # The emergency contacts / teams of Info stay.
        self.assertIn('data-pk-section="player.info.teams"', page)
        detail = self.url_open('/my/player/%s/row-detail' % self.player.id).text
        self.assertNotIn(TRAINING, detail)
        self.assertNotIn('Sprain', detail)
        history = self.url_open('/my/player/%s/training-history' % self.player.id).text
        self.assertNotIn(TRAINING, history)
        self._login_tp()
        page = self.url_open('/my/player?player_id=%s' % self.player.id).text
        self.assertIn(TRAINING, page)
        self.assertIn('data-pk-pill-key="match"', page)

    # -- UC-6 ---------------------------------------------------------------
    def _future_deadline(self):
        self.org.consent_coach_deadline = date.today() + timedelta(days=30)
        self.env.invalidate_all()

    def test_care_refused_before_deadline_name_only(self):
        self._future_deadline()
        self._consent(self.player, datetime.now(), {'care': 'refused', 'coaches': 'given'})
        self.env.invalidate_all()
        self.assertTrue(self.player.sc_coach_restricted)
        self.assertIn(self.player.id, self.env['sports.patient']._sc_coach_restricted_ids())
        self._assert_name_only()

    def test_care_refused_before_deadline_rpc(self):
        self._future_deadline()
        self._consent(self.player, datetime.now(), {'care': 'refused', 'coaches': 'given'})
        row = self._rpc_read(['name', 'training_recommendation', 'predicted_return_date',
                              'match_status', 'practice_status', 'medical_alert_level', 'injury_ids'])
        self.assertTrue(row['name'])
        for fname in ('training_recommendation', 'predicted_return_date', 'match_status',
                      'practice_status', 'medical_alert_level'):
            self.assertFalse(row[fname], fname)
        self.assertEqual(row['injury_ids'], [])
        found = self._jsonrpc('/web/dataset/call_kw/sports.patient.injury/search_count',
                              model='sports.patient.injury', method='search_count',
                              args=[[('patient_id', '=', self.player.id)]], kwargs={})
        self.assertEqual(found, 0)

    def test_care_refused_before_deadline_page(self):
        self._future_deadline()
        self._consent(self.player, datetime.now(), {'care': 'refused', 'coaches': 'given'})
        self._login_coach()
        page = self.url_open('/my/player?player_id=%s' % self.player.id).text
        self.assertIn('Pat', page)
        self.assertNotIn(TRAINING, page)
        self.assertNotIn('data-pk-pill-key="match"', page)
        self.assertNotIn('data-sc-return-kind', page)
        self.assertIn('data-pk-section="player.info.teams"', page)
        detail = self.url_open('/my/player/%s/row-detail' % self.player.id).text
        self.assertNotIn(TRAINING, detail)

    def test_care_withdrawn_before_deadline_name_only(self):
        self._future_deadline()
        rec = self._consent(self.player, datetime.now() - timedelta(days=1),
                            {'care': 'given', 'coaches': 'given'})
        self.assertFalse(self.player.sc_coach_name_only)
        self.assertTrue(self._coach_sees()['injury'])
        self.env['sports.consent.withdrawal'].create({
            'record_id': rec.id, 'purpose_id': self.purposes['care'].id})
        self.env.invalidate_all()
        self._assert_name_only()

    def test_care_not_recorded_before_deadline_normal(self):
        self._future_deadline()
        # A record holding only « coaches »: « care » has no decision yet.
        self._consent(self.player, datetime.now(), {'coaches': 'given'})
        self.env.invalidate_all()
        self.assertFalse(self.player.sc_coach_name_only)
        self.assertFalse(self.player.sc_coach_restricted)
        self.assertEqual(self._coach_sees(), {'injury': True, 'document': True, 'history': True})
        self._assert_basics()

    def test_coaches_refused_before_deadline_at_once(self):
        self._future_deadline()
        self._consent(self.player, datetime.now(), {'care': 'given', 'coaches': 'refused'})
        self.env.invalidate_all()
        self.assertTrue(self.player.sc_coach_restricted)
        self.assertFalse(self.player.sc_coach_name_only)
        self._assert_no_detail()
        self._assert_basics()

    # -- UC-5 ---------------------------------------------------------------
    def test_coach_still_reports(self):
        self._pass_deadline()
        injury = self.env['sports.patient.injury'].with_user(self.coach).create({
            'patient_id': self.player.id, 'diagnosis': 'CN new report'})
        self.assertTrue(injury.sudo().exists())
