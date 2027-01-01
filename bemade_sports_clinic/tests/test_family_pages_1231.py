"""Task 1231 — the player's and parent's pages in the client app.

Acceptance criteria:

* UC-P1 A player's home shows « Mon statut » (availability only), the
  « Étape en cours » card as an empty extension point (#1534), « À faire »
  with the to-dos assigned to the account about that player, and the
  consent state linking to « Consentements ».
* UC-P2 A parent of two children gets a child switcher (home and consents);
  ``?player=`` switches; a child outside the account is ignored.
* UC-P3 « Consentements » shows the state per purpose. The holder (athlete
  14+, parent under 14) gives / renews it on the #1816 form, self-served:
  channel ``portal``, recorded by the account, signature required.
* UC-P4 Withdrawal needs the confirmation box; it applies at once.
* UC-P5 A parent of a 14–17 year-old (with the athlete's consent) only sees:
  no give / withdraw, and the routes refuse.
"""
import re

from odoo import fields
from odoo.tests import tagged

from .consent_common_1816 import SIGNATURE
from .family_common_1231 import Family1231Common


@tagged('post_install', '-at_install', 'bsc_1231')
class TestFamilyPages1231(Family1231Common):

    def setUp(self):
        super().setUp()
        self.env['ir.config_parameter'].sudo().set_param('bemade_portal_kit.enabled', 'True')

    def _csrf(self, html):
        match = re.search(r'name="csrf_token" value="([^"]+)"', html)
        return match.group(1) if match else ''

    # -- UC-P1 -----------------------------------------------------------
    def test_player_home(self):
        player = self._player_account(self.player, 'fm.player@example.com')
        self.env['mail.activity'].create({
            'res_model_id': self.env['ir.model']._get('sports.patient').id, 'res_id': self.player.id,
            'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
            'summary': 'FM1231 fill in the questionnaire', 'user_id': player.id,
            'date_deadline': fields.Date.today()})
        self._login(player)
        html = self.url_open('/my/home').text
        self.assertIn('data-pk-section="family.status"', html)
        self.assertIn('data-sc-family-availability="1"', html)
        self.assertIn('data-pk-section="family.step"', html)
        self.assertIn('data-pk-section="family.todo"', html)
        self.assertIn('FM1231 fill in the questionnaire', html)
        self.assertIn('data-sc-action="family.consents"', html)
        self.assertNotIn('Player task', html)   # the TP's own to-do on the player
        self.assertNotIn('data-pk-section="family.switcher"', html)

    # -- UC-P2 -----------------------------------------------------------
    def test_parent_switcher(self):
        parent = self._parent_account(self.kid_mother | self.sib_mother, 'cn.mother@example.com')
        self._login(parent)
        html = self.url_open('/my/home?player=%s' % self.sib.id).text
        self.assertIn('data-pk-section="family.switcher"', html)
        self.assertIn('data-sc-family-child="%s"' % self.kid.id, html)
        self.assertIn('Sib Six', html)
        html = self.url_open('/my/family/consents?player=%s' % self.kid.id).text
        self.assertIn('data-sc-family-player="%s"' % self.kid.id, html)
        html = self.url_open('/my/family/consents?player=%s' % self.player.id).text
        self.assertNotIn('data-sc-family-player="%s"' % self.player.id, html)

    # -- UC-P3 -----------------------------------------------------------
    def test_player_gives_consent(self):
        player = self._player_account(self.player, 'fm.player@example.com')
        self._login(player)
        html = self.url_open('/my/family/consents').text
        self.assertIn('data-sc-action="family.consent.give"', html)
        form = self.url_open('/my/family/consents/%s/give' % self.player.id)
        self.assertEqual(form.status_code, 200)
        self.assertIn('data-sc-consent-handover="1"', form.text)
        self.assertNotIn('Hand back to the therapist', form.text)
        purposes = self.player._sc_consent_purposes_asked()
        data = {'csrf_token': self._csrf(form.text), 'mode': 'collect', 'ajax': '1',
                'version_id': self.version.id}
        data.update({'purpose_%s' % p.id: '1' for p in purposes})
        # No signature: refused.
        resp = self.url_open('/my/family/consents/%s/save' % self.player.id, data=data)
        self.assertFalse(resp.json()['ok'])
        data['signature'] = SIGNATURE
        resp = self.url_open('/my/family/consents/%s/save' % self.player.id, data=data)
        self.assertTrue(resp.json()['ok'], resp.text)
        record = self.env['sports.consent.record'].search([('patient_id', '=', self.player.id)], limit=1)
        self.assertEqual(record.channel, 'portal')
        self.assertEqual(record.recorded_by_id, player)
        self.assertEqual(record.holder_type, 'athlete')
        self.assertTrue(record.signature)
        self.assertEqual(self.player._sc_consent_state_on(), 'valid')

    def test_parent_gives_consent_under_14(self):
        parent = self._parent_account(self.kid_mother, 'cn.mother@example.com')
        self._login(parent)
        form = self.url_open('/my/family/consents/%s/give' % self.kid.id)
        self.assertEqual(form.status_code, 200)
        data = {'csrf_token': self._csrf(form.text), 'mode': 'collect', 'ajax': '1',
                'version_id': self.version.id, 'signature': SIGNATURE,
                'holder_name': 'CN Mother', 'holder_relationship': 'Mother'}
        resp = self.url_open('/my/family/consents/%s/save' % self.kid.id, data=data)
        self.assertTrue(resp.json()['ok'], resp.text)
        record = self.env['sports.consent.record'].search([('patient_id', '=', self.kid.id)], limit=1)
        self.assertEqual(record.holder_type, 'parent_guardian')
        self.assertEqual(record.channel, 'portal')

    # -- UC-P4 -----------------------------------------------------------
    def test_withdraw_needs_confirmation(self):
        self._consent(self.player, fields.Datetime.now(), {
            'care': 'given', 'coaches': 'given', 'parents': 'given', 'school': 'given'})
        player = self._player_account(self.player, 'fm.player@example.com')
        self._login(player)
        html = self.url_open('/my/family/consents').text
        self.assertIn('data-pk-section="family.withdraw"', html)
        url = '/my/family/consents/%s/withdraw' % self.player.id
        coaches = str(self.purposes['coaches'].id)
        self.url_open(url, data={'csrf_token': self._csrf(html), 'purpose_id': coaches})
        self.assertEqual(self.player._sc_consent_status('coaches'), 'given')
        self.url_open(url, data={'csrf_token': self._csrf(html), 'purpose_id': coaches, 'confirm': '1'})
        self.assertEqual(self.player._sc_consent_status('coaches'), 'withdrawn')
        withdrawal = self.env['sports.consent.withdrawal'].search([('patient_id', '=', self.player.id)])
        self.assertEqual(withdrawal.channel, 'portal')
        self.assertEqual(withdrawal.recorded_by_id, player)

    # -- UC-P5 -----------------------------------------------------------
    def test_parent_of_teen_views_only(self):
        self._consent_parents(self.teen, 'given')
        parent = self._parent_account(self.teen_mother, 'fm.teenmother@example.com')
        self._login(parent)
        html = self.url_open('/my/family/consents').text
        self.assertIn('data-sc-family-player="%s"' % self.teen.id, html)
        self.assertIn('data-sc-family-view-only="1"', html)
        self.assertNotIn('data-sc-action="family.consent.give"', html)
        self.assertNotIn('data-pk-section="family.withdraw"', html)
        resp = self.url_open('/my/family/consents/%s/withdraw' % self.teen.id,
                             data={'csrf_token': self._any_csrf(), 'confirm': '1'})
        self.assertEqual(self.teen._sc_consent_status('parents'), 'given')
        self.assertEqual(resp.status_code, 200)
