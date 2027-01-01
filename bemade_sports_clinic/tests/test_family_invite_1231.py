"""Task 1231 — the therapist invites a player or a parent.

Acceptance criteria:

* UC-I1 The player page's Infos tab shows « Portal access » to a therapist
  (not to a coach): the athlete and the mother / father contacts, allowed
  or not by the age rule.
* UC-I2 « Invite by e-mail » (athlete 14+) creates the portal account in the
  player group, e-mails a sign-up link (generic, no clinical content, no
  image) and logs it on the player's chatter.
* UC-I3 A parent invitation creates the parent's partner, links it to the
  contact and reuses it for a sibling (one account, two children).
* UC-I4 « Copy the sign-up link » shows the URL once.
* UC-I5 Refused: an athlete under 14, a parent of an 18-year-old, a coach
  calling the route.
* UC-I6 « Revoke » removes the access (a parent keeps the role while linked
  to another child; an account without any role is archived).
"""
import re

from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from .family_common_1231 import Family1231Common


@tagged('post_install', '-at_install', 'bsc_1231')
class TestFamilyInvite1231(Family1231Common):

    def setUp(self):
        super().setUp()
        self.env['ir.config_parameter'].sudo().set_param('bemade_portal_kit.enabled', 'True')

    def _page(self, patient):
        return self.url_open('/my/player?player_id=%s&tab=info' % patient.id)

    def _invite(self, patient, key, channel='email'):
        html = self._page(patient).text
        csrf = re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)
        return self.url_open('/my/player/%s/portal/invite' % patient.id,
                             data={'csrf_token': csrf, 'key': key, 'channel': channel},
                             allow_redirects=False)

    # -- UC-I1 -----------------------------------------------------------
    def test_card_for_therapist_only(self):
        self.authenticate('pc.tp@example.com', 'pc-tp')
        html = self._page(self.kid).text
        self.assertIn('data-pk-section="player.family_portal"', html)
        self.assertIn('data-sc-family-candidate="contact_%s"' % self.kid_mother.id, html)
        self.authenticate('pc.coach@example.com', 'pc-coach')
        self.assertNotIn('data-pk-section="player.family_portal"', self._page(self.kid).text)

    # -- UC-I2 -----------------------------------------------------------
    def test_invite_athlete_by_email(self):
        self.authenticate('pc.tp@example.com', 'pc-tp')
        mails_before = self.env['mail.mail'].search([])
        resp = self._invite(self.player, 'athlete')
        self.assertIn(resp.status_code, (302, 303))
        user = self.player.partner_id.user_ids
        self.assertEqual(len(user), 1)
        self.assertTrue(user.has_group('bemade_sports_clinic.group_portal_player'))
        self.assertTrue(user.share)
        mail = self.env['mail.mail'].search([]) - mails_before
        self.assertEqual(len(mail), 1)
        self.assertIn('/web/signup?', mail.body_html)
        self.assertNotIn('<img', mail.body_html)
        self.assertNotIn('Sprain', mail.body_html)
        self.assertTrue(self.player.message_ids.filtered(lambda m: 'Portal invitation' in (m.body or '')
                                                         or 'Invitation au portail' in (m.body or '')))

    # -- UC-I3 -----------------------------------------------------------
    def test_invite_parent_and_sibling(self):
        family = self.env['sc.family.portal']
        user, url = family._sc_invite(self.kid, 'contact_%s' % self.kid_mother.id, 'copy', self.tp)
        self.assertTrue(user.has_group('bemade_sports_clinic.group_portal_parent'))
        self.assertEqual(self.kid_mother.partner_id, user.partner_id)
        user2, _url = family._sc_invite(self.sib, 'contact_%s' % self.sib_mother.id, 'copy', self.tp)
        self.assertEqual(user2, user)
        self.assertEqual(self.sib_mother.partner_id, user.partner_id)
        self.assertEqual(set(user._sc_family_player_ids().ids), {self.kid.id, self.sib.id})

    # -- UC-I4 -----------------------------------------------------------
    def test_copy_link_once(self):
        self.authenticate('pc.tp@example.com', 'pc-tp')
        resp = self._invite(self.kid, 'contact_%s' % self.kid_mother.id, 'copy')
        self.assertIn('/portal/link', resp.headers['Location'])
        html = self.url_open('/my/player/%s/portal/link' % self.kid.id).text
        self.assertIn('data-sc-family-invite-url="1"', html)
        self.assertIn('/web/signup?', html)
        html = self.url_open('/my/player/%s/portal/link' % self.kid.id).text
        self.assertNotIn('data-sc-family-invite-url="1"', html)

    # -- UC-I5 -----------------------------------------------------------
    def test_refusals(self):
        family = self.env['sc.family.portal']
        with self.assertRaises(Exception):
            family._sc_invite(self.kid, 'athlete', 'email', self.tp)          # 10
        with self.assertRaises(Exception):
            family._sc_invite(self.adult, 'contact_%s' % self.adult_father.id, 'email', self.tp)  # 18
        with self.assertRaises(Exception):
            family._sc_invite(self.teen, 'contact_%s' % self.teen_mother.id, 'email', self.tp)  # no consent
        self.assertFalse(self.kid.partner_id.user_ids)

    @mute_logger('odoo.http')
    def test_coach_route_refused(self):
        self.authenticate('pc.coach@example.com', 'pc-coach')
        resp = self._invite(self.player, 'athlete')
        self.assertNotIn(resp.status_code, (302, 303))
        self.assertFalse(self.player.partner_id.user_ids)

    # -- UC-I6 -----------------------------------------------------------
    def test_revoke(self):
        family = self.env['sc.family.portal']
        player_user, _url = family._sc_invite(self.player, 'athlete', 'copy', self.tp)
        family._sc_revoke(self.player, player_user, self.tp)
        self.assertFalse(player_user.has_group('bemade_sports_clinic.group_portal_player'))
        self.assertFalse(player_user.active)
        parent, _url = family._sc_invite(self.kid, 'contact_%s' % self.kid_mother.id, 'copy', self.tp)
        family._sc_invite(self.sib, 'contact_%s' % self.sib_mother.id, 'copy', self.tp)
        family._sc_revoke(self.kid, parent, self.tp)
        self.assertTrue(parent.active)
        self.assertEqual(parent._sc_family_player_ids(), self.sib)
        family._sc_revoke(self.sib, parent, self.tp)
        self.assertFalse(parent.active)
