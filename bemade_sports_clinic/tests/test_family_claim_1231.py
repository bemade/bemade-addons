"""Task 1231 — « Create my account » after a personal consent link (#1836
hook, flag ``bemade_sports_clinic.consent_account_claim``).

Acceptance criteria:

* UC-K1 Flag off: ``/consent/account`` answers the generic « link not
  valid » (404).
* UC-K2 Flag on, after a personal-link consent: the page asks the athlete's
  date of birth, an e-mail and a password; a wrong date is refused (three
  misses spend the claim).
* UC-K3 The right date creates the holder's account (the athlete 14+:
  player group, on the player's own partner) with the password; the claim
  is single use.
"""
import base64
import re

from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from odoo.addons.bemade_sports_clinic.controllers.family_invite_portal import claim_limiter

from .consent_common_1816 import PNG_1PX
from .family_common_1231 import Family1231Common


@tagged('post_install', '-at_install', 'bsc_1231')
class TestFamilyClaim1231(Family1231Common):

    def setUp(self):
        super().setUp()
        claim_limiter.reset()

    def _claim_token(self):
        self.env['ir.config_parameter'].sudo().set_param('bemade_sports_clinic.consent_account_claim', 'True')
        link, _token = self._personal_link(self.player, 'athlete', 'copy')
        self.env['sports.consent.link'].browse(link.id)._sc_submit({
            'holder_name': 'Pat One', 'holder_relationship': '', 'signature': base64.b64encode(PNG_1PX),
            'purposes': {p.id: True for p in self.player._sc_consent_purposes_asked()}})
        return link, link._sc_claim_issue()

    def _post(self, token, **data):
        page = self.url_open('/consent/account?claim=%s' % token)
        csrf = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
        data.update({'claim': token, 'csrf_token': csrf.group(1) if csrf else ''})
        return self.url_open('/consent/account', data=data, allow_redirects=False)

    @mute_logger('odoo.http')
    def test_flag_off(self):  # UC-K1
        link, token = self._claim_token()
        self.env['ir.config_parameter'].sudo().set_param('bemade_sports_clinic.consent_account_claim', 'False')
        self.assertEqual(self.url_open('/consent/account?claim=%s' % token).status_code, 404)

    def test_wrong_dob(self):  # UC-K2
        link, token = self._claim_token()
        page = self.url_open('/consent/account?claim=%s' % token)
        self.assertEqual(page.status_code, 200)
        self.assertIn('name="date_of_birth"', page.text)
        for _i in range(3):
            resp = self._post(token, date_of_birth='2000-01-01', email='fm.claim@example.com',
                              password='longenough', confirm_password='longenough')
            self.assertNotIn(resp.status_code, (302, 303))
        self.assertFalse(self.player.partner_id.user_ids)
        self.assertEqual(self.url_open('/consent/account?claim=%s' % token).status_code, 404)

    def test_claim_creates_player_account(self):  # UC-K3
        link, token = self._claim_token()
        resp = self._post(token, date_of_birth=str(self.player.date_of_birth), email='fm.claim@example.com',
                          password='longenough', confirm_password='longenough')
        self.assertIn(resp.status_code, (302, 303), resp.text[:500])
        user = self.player.partner_id.user_ids
        self.assertEqual(user.login, 'fm.claim@example.com')
        self.assertTrue(user.has_group('bemade_sports_clinic.group_portal_player'))
        self.assertTrue(link.claim_used_at)
        self.assertEqual(self.url_open('/consent/account?claim=%s' % token).status_code, 404)
        self.authenticate('fm.claim@example.com', 'longenough')
