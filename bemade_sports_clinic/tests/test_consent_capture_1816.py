"""Task 1816 — recording consents from the app (therapists).

Acceptance criteria:

* UC-1 The player page's Info tab has a « Consent » card for the therapist (state per
  purpose, « Collect the consent », paper / verbal fallbacks), and the hero
  shows « Consent to collect » while none is valid; coaches get neither.
* UC-2 The hand-over view renders full screen: the form text in French and
  English, one box per purpose (« Parents » for a 14–17 athlete), the
  holder for the age, a signature pad, and no app navigation.
* UC-3 ``POST …/consent/save`` (mode collect, ajax): a signature is
  required; the record is created as the therapist with the holder for the
  age, one decision per purpose asked (unchecked = refused) and the
  signature. Paper needs a file; verbal needs the attestation.
* UC-4 Coaches, a therapist of another team and plain portal users cannot
  record (no record created) and hold no access to the consent models.
* UC-5 Withdrawal and third-party consent (record, withdraw) from the tab.
* UC-6 Counters: the team page (therapist) and the home « To do » line
  « Consents to collect ».
* UC-7 The former per-injury parental consent is read-only history: the
  app no longer saves it, the new-injury form no longer asks it.
"""
import json

from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from .consent_common_1816 import PNG_1PX, SIGNATURE, Consent1816Common


@tagged('post_install', '-at_install', 'bsc_1816')
class TestConsentCapture1816(Consent1816Common):

    def _post(self, url, files=None, **data):
        data.setdefault('csrf_token', self._csrf())
        return self.url_open(url, data=data, files=files)

    def _records(self):
        return self.env['sports.consent.record'].search([('patient_id', '=', self.player.id)])

    # -- UC-1 ---------------------------------------------------------------
    def test_tab_and_badge(self):
        self._login_tp()
        page = self.url_open('/my/player?player_id=%s&tab=consent' % self.player.id).text
        self.assertIn('data-pk-section="player.consent"', page)
        self.assertIn('data-sc-consent-badge="1"', page)
        self.assertIn('/my/player/%s/consent/collect' % self.player.id, page)
        self.assertIn('data-sc-action="consent.paper"', page)
        self._login_coach()
        page = self.url_open('/my/player?player_id=%s' % self.player.id).text
        self.assertNotIn('data-pk-section="player.consent"', page)
        self.assertNotIn('data-sc-consent-badge', page)

    # -- UC-2 ---------------------------------------------------------------
    def test_handover_view(self):
        self._login_tp()
        resp = self.url_open('/my/player/%s/consent/collect' % self.player.id)
        self.assertEqual(resp.status_code, 200)
        page = resp.text
        self.assertIn('data-sc-consent-handover="1"', page)
        self.assertIn('data-sc-consent-text="fr"', page)
        self.assertIn('data-sc-consent-text="en"', page)
        self.assertIn('data-sc-signature-pad="1"', page)
        self.assertIn('name="purpose_%s"' % self.purposes['parents'].id, page)
        self.assertIn('data-sc-holder-type="athlete"', page)
        self.assertNotIn('o_pk_rail', page)
        self.assertNotIn('CN1816 no sprinting', page)
        self._login_coach()
        resp = self.url_open('/my/player/%s/consent/collect' % self.player.id)
        self.assertNotIn('data-sc-consent-handover', resp.text)

    # -- UC-3 ---------------------------------------------------------------
    def test_collect_save(self):
        self._login_tp()
        url = '/my/player/%s/consent/save' % self.player.id
        resp = self._post(url, mode='collect', ajax='1', holder_name='CN Athlete',
                          **{'purpose_%s' % self.purposes['care'].id: '1'})
        self.assertFalse(resp.json()['ok'])
        self.assertFalse(self._records())
        resp = self._post(url, mode='collect', ajax='1', holder_name='CN Athlete', signature=SIGNATURE,
                          version_id=str(self.version.id),
                          **{'purpose_%s' % self.purposes['care'].id: '1',
                             'purpose_%s' % self.purposes['coaches'].id: '1'})
        self.assertTrue(resp.json()['ok'], resp.text)
        rec = self._records()
        self.assertEqual(len(rec), 1)
        self.assertEqual(rec.holder_type, 'athlete')
        self.assertEqual(rec.channel, 'therapist_device')
        self.assertEqual(rec.recorded_by_id, self.tp)
        self.assertTrue(rec.signature)
        decisions = {line.purpose_id.code: line.decision for line in rec.line_ids}
        self.assertEqual(decisions, {'care': 'given', 'coaches': 'given',
                                     'parents': 'refused', 'school': 'refused'})

    def test_paper_and_verbal(self):
        self._login_tp()
        url = '/my/player/%s/consent/save' % self.player.id
        self.assertEqual(self.url_open('/my/player/%s/consent/paper' % self.player.id).status_code, 200)
        self._post(url, mode='paper', holder_name='CN Athlete')
        self.assertFalse(self._records())
        self._post(url, files={'document': ('form.png', PNG_1PX, 'image/png')},
                   mode='paper', holder_name='CN Athlete',
                   **{'purpose_%s' % self.purposes['care'].id: '1'})
        self.assertEqual(self._records().channel, 'paper_scan')
        self.assertTrue(self._records().document)
        self._post(url, mode='verbal', holder_name='CN Athlete')
        self.assertEqual(len(self._records()), 1)
        self._post(url, mode='verbal', holder_name='CN Athlete', attest='1',
                   **{'purpose_%s' % self.purposes['care'].id: '1'})
        verbal = self._records()[:1]
        self.assertEqual(verbal.channel, 'verbal_attested')
        self.assertIn('PC TP', verbal.attestation)

    # -- UC-4 ---------------------------------------------------------------
    def test_refused_to_others(self):
        data = dict(mode='collect', ajax='1', holder_name='X', signature=SIGNATURE)
        for login in (self._login_coach, self._login_plain):
            login()
            self._post('/my/player/%s/consent/save' % self.player.id, **data)
        # The TP of team A cannot record for team B's player.
        self.player_b.date_of_birth = '2010-01-01'
        self._login_tp()
        self._post('/my/player/%s/consent/save' % self.player_b.id, **data)
        self.assertFalse(self.env['sports.consent.record'].search(
            [('patient_id', 'in', (self.player | self.player_b).ids)]))
        rec = self._consent(self.player, '2026-09-10 12:00:00', {'care': 'given'})
        for model in ('sports.consent.record', 'sports.consent.record.line',
                      'sports.consent.withdrawal', 'sports.consent.third_party'):
            with self.subTest(model=model), mute_logger('odoo.addons.base.models.ir_model'), \
                    self.assertRaises(AccessError):
                self.env[model].with_user(self.coach).search([])
        Record = self.env['sports.consent.record']
        self.assertEqual(Record.with_user(self.tp).search([('id', '=', rec.id)]), rec)
        tp_b = self.env['res.users'].create({
            'name': 'CN TP B', 'login': 'cn.tpb@example.com',
            'group_ids': [(6, 0, [self.env.ref('base.group_portal').id,
                                  self.env.ref('bemade_sports_clinic.group_portal_treatment_professional').id])]})
        self.env['sports.team.staff'].create({
            'team_id': self.team_b.id, 'partner_id': tp_b.partner_id.id, 'role': 'therapist'})
        self.assertFalse(Record.with_user(tp_b).search([('id', '=', rec.id)]))

    # -- UC-5 ---------------------------------------------------------------
    def test_withdraw_and_third_party(self):
        self._consent(self.player, '2026-09-10 12:00:00', {'care': 'given', 'school': 'given'})
        self._login_tp()
        self._post('/my/player/%s/consent/withdraw' % self.player.id,
                   purpose_id=str(self.purposes['school'].id), channel='verbal_attested', note='CN note')
        withdrawal = self.env['sports.consent.withdrawal'].search([('patient_id', '=', self.player.id)])
        self.assertEqual(withdrawal.purpose_id, self.purposes['school'])
        self.assertEqual(withdrawal.recorded_by_id, self.tp)
        self.assertEqual(self.url_open('/my/player/%s/consent/third-party' % self.player.id).status_code, 200)
        self._post('/my/player/%s/consent/third-party/save' % self.player.id,
                   recipient_name='CN Doctor', recipient_profession='Physician',
                   shared_info='CN summary', purpose='CN follow-up', holder_name='CN Athlete',
                   injury_id=str(self.injury.id), channel='therapist_device')
        tp = self.env['sports.consent.third_party'].search([('patient_id', '=', self.player.id)])
        self.assertEqual(tp.state, 'active')
        self.assertEqual(tp.injury_id, self.injury)
        page = self.url_open('/my/player?player_id=%s&tab=consent' % self.player.id).text
        self.assertIn('CN Doctor', page)
        self._post('/my/consent/third-party/%s/withdraw' % tp.id)
        tp.invalidate_recordset()
        self.assertEqual(tp.state, 'withdrawn')
        self.assertEqual(tp.withdrawn_by_id, self.tp)
        self._login_coach()
        self.assertFalse(self.env['sports.consent.third_party'].search(
            [('patient_id', '=', self.player.id), ('id', '!=', tp.id)]))

    # -- UC-6 ---------------------------------------------------------------
    def test_counters(self):
        self._login_tp()
        page = self.url_open('/my/team?team_id=%s&tab=players' % self.team_a.id).text
        self.assertIn('data-sc-team-consent-count="1"', page)
        data = self.env['portal.kit.dashboard'].with_user(self.tp)._sc_data_todo(self.team_a, ['consent'])
        self.assertEqual(data['consent'][0][0], self.team_a)
        self._login_coach()
        page = self.url_open('/my/team?team_id=%s&tab=players' % self.team_a.id).text
        self.assertNotIn('data-sc-team-consent-count', page)

    # -- UC-7 ---------------------------------------------------------------
    def test_old_parental_consent_read_only(self):
        field = self.env['sports.patient.injury']._fields['parental_consent']
        self.assertTrue(field.readonly)
        self.assertEqual(field.string, 'Former parent consent')
        from ..controllers.app_shell import sc_save_specs
        self.assertNotIn('parental_consent', sc_save_specs()['sports.patient.injury']['fields'])
        self._login_tp()
        page = self.url_open('/my/patient/injury/new?patient_id=%s' % self.player.id).text
        self.assertNotIn("parental_consent", page)
