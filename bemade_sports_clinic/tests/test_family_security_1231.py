"""Task 1231 — least privilege for player and parent accounts.

Acceptance criteria:

* UC-S1 A player / parent account calling JSON-RPC ``call_kw`` (search,
  read, search_count) on sports.patient, sports.patient.injury,
  sports.treatment.note, sports.injury.document, sports.patient.contact,
  sports.team, sports.team.staff and the consent models gets an
  AccessError, even on its own file.
* UC-S2 The ORM refuses the same as the account; a staff member who is also
  a parent keeps the staff access (only family-ONLY accounts lose it).
* UC-S3 The pages show only the account's players: a player cannot open
  another player's consents (``?player=`` or the action URLs, 404); a parent
  of a 15-year-old without the ``parents`` consent sees no child.
* UC-S4 No family page renders a clinical note, an injury, the training
  text or a contact.
"""
from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from .family_common_1231 import Family1231Common

CLINICAL_MODELS = (
    'sports.patient', 'sports.patient.injury', 'sports.treatment.note', 'sports.injury.document',
    'sports.patient.contact', 'sports.team', 'sports.team.staff', 'sports.consent.record',
    'sports.consent.link',
)


@tagged('post_install', '-at_install', 'bsc_1231')
class TestFamilySecurity1231(Family1231Common):

    def setUp(self):
        super().setUp()
        self._switch_on()

    def _switch_on(self):
        self.env['ir.config_parameter'].sudo().set_param('bemade_portal_kit.enabled', 'True')

    # -- UC-S1 -----------------------------------------------------------
    @mute_logger('odoo.http', 'odoo.addons.base.models.ir_model')
    def test_rpc_refused(self):
        player = self._player_account(self.player, 'fm.player@example.com')
        parent = self._parent_account(self.kid_mother, 'cn.mother@example.com')
        for user, own in ((player, self.player), (parent, self.kid)):
            self._login(user)
            for model in CLINICAL_MODELS:
                for method, args in (('search_read', [[]]), ('search_count', [[]])):
                    result, error = self._call_kw(model, method, args, {})
                    self.assertTrue(error, '%s %s %s -> %r' % (user.login, model, method, result))
                    self.assertIn('AccessError', error['data']['name'], (model, method))
            result, error = self._call_kw('sports.patient', 'read', [[own.id], ['name', 'training_recommendation']])
            self.assertTrue(error and 'AccessError' in error['data']['name'])
            result, error = self._call_kw('sports.patient.injury', 'read', [[self.injury.id], ['internal_notes']])
            self.assertTrue(error and 'AccessError' in error['data']['name'])

    # -- UC-S2 -----------------------------------------------------------
    @mute_logger('odoo.addons.base.models.ir_model')
    def test_orm_refused_staff_kept(self):
        player = self._player_account(self.player, 'fm.player@example.com')
        for model in CLINICAL_MODELS:
            with self.assertRaises(AccessError):
                self.env[model].with_user(player).search([], limit=1)
        # The TP's partner is linked as a parent somewhere: staff access stays.
        self.kid_mother.partner_id = self.tp.partner_id
        self.tp.write({'group_ids': [(4, self.env.ref('bemade_sports_clinic.group_portal_parent').id)]})
        self.assertTrue(self.env['sports.patient'].with_user(self.tp).search([('id', '=', self.player.id)]))

    # -- UC-S3 -----------------------------------------------------------
    def test_pages_scoped(self):
        player = self._player_account(self.player, 'fm.player@example.com')
        self._login(player)
        resp = self.url_open('/my/family/consents?player=%s' % self.kid.id)
        self.assertEqual(resp.status_code, 200)
        self.assertIn('data-sc-family-player="%s"' % self.player.id, resp.text)
        self.assertNotIn('Kid Three', resp.text)
        for url in ('/my/family/consents/%s/give' % self.kid.id,):
            self.assertEqual(self.url_open(url).status_code, 404)
        resp = self.url_open('/my/family/consents/%s/withdraw' % self.kid.id,
                             data={'confirm': '1', 'csrf_token': self._any_csrf()})
        self.assertEqual(resp.status_code, 404)

    def test_parent_without_consent_sees_nothing(self):
        parent = self._parent_account(self.teen_mother, 'fm.teenmother@example.com')
        self._login(parent)
        resp = self.url_open('/my/family/consents')
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn('Teen Four', resp.text)
        self.assertNotIn('data-sc-family-player=', resp.text)
        self.assertEqual(self.url_open('/my/family/consents/%s/give' % self.teen.id).status_code, 404)

    # -- UC-S4 -----------------------------------------------------------
    def test_no_clinical_content(self):
        player = self._player_account(self.player, 'fm.player@example.com')
        self._login(player)
        for url in ('/my/home', '/my/family/consents'):
            resp = self.url_open(url)
            self.assertEqual(resp.status_code, 200, url)
            for secret in ('FM1231 secret internal note', 'CN1816 no sprinting', 'Sprain', 'Parent One'):
                self.assertNotIn(secret, resp.text, (url, secret))

    def _csrf_home(self):
        import re
        page = self.url_open('/my/family/consents').text
        match = re.search(r'name="csrf_token" value="([^"]+)"', page)
        return match.group(1) if match else ''
