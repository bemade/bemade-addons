"""Task 1836 — the personal consent link (e-mail or copied), single use.

Acceptance criteria:

* UC-P1 « Send the form » on the player's consent card (therapist): by
  e-mail to the athlete (14 and over) or to a parent contact with an
  e-mail (under 14) — never anybody else. The e-mail carries a generic
  text and the button: no clinical content, no tracking pixel. The link is
  stored hashed, expires after 7 days (setting).
* UC-P2 « Copy the link »: the URL is shown once to the therapist (to text
  it themselves).
* UC-P3 ``GET /consent/p/<token>`` shows only the date-of-birth check (no
  name, no player data); every open is logged (who / when / IP hash).
  Three wrong dates lock the link for good. Headers: no-store, noindex.
* UC-P4 After the check, the same form as the team page with the holder
  prefilled; the consent is recorded (channel « Individual link », recorded
  by the issuer); the link is then used: a second visit is « not valid ».
* UC-P5 An expired, revoked or misdirected link is « not valid ».
  « Report a link sent by mistake » revokes it and logs it.
* UC-P6 After a successful submission, « Create my account » shows only
  when the account flag is on (#1231's hook); its claim token is single use
  and bound to the player and the holder.
* UC-P7 Bulk « Send the form » from the team page: the players whose
  consent is to collect and who have a usable e-mail, at most one active
  link each.
"""
from datetime import timedelta

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from .consent_links_common_1836 import ConsentLinks1836Common


@tagged('post_install', '-at_install', 'bsc_1836')
class TestConsentPersonalLink1836(ConsentLinks1836Common):

    def _mails(self, email):
        return self.env['mail.mail'].sudo().search([('email_to', 'ilike', email)])

    def _verified(self, token, dob='2011-03-10'):
        """Pass the date-of-birth check (anonymous session)."""
        return self._public_post('/consent/p/%s' % token, '/consent/p/%s/verify' % token,
                                 date_of_birth=dob)

    # -- UC-P1 ----------------------------------------------------------------
    def test_recipients_by_age(self):
        Link = self.env['sports.consent.link']
        self.assertEqual([r[0] for r in Link._sc_recipients(self.player)], ['athlete'])
        kid_options = [r[0] for r in Link._sc_recipients(self.kid)]
        self.assertEqual(kid_options, ['contact_%s' % self.kid_mother.id])
        with self.assertRaises(ValidationError):
            Link._sc_issue(self.kid, 'athlete', 'email', self.tp)
        with self.assertRaises(ValidationError):
            Link._sc_issue(self.player, 'contact_%s' % self.kid_mother.id, 'email', self.tp)

    def test_send_by_email(self):
        self._login_tp()
        resp = self.url_open('/my/player?player_id=%s&tab=info' % self.player.id).text
        self.assertIn('data-sc-action="consent.link.email"', resp)
        self.url_open('/my/player/%s/consent/link' % self.player.id, data={
            'csrf_token': self._csrf(), 'channel': 'email', 'recipient': 'athlete'})
        link = self.env['sports.consent.link'].search([('patient_id', '=', self.player.id)])
        self.assertEqual(len(link), 1)
        self.assertEqual(link.channel, 'email')
        self.assertEqual(link.recipient_email, 'cn.patone@example.com')
        self.assertEqual(link.created_by_id, self.tp)
        delta = link.expires_at - fields.Datetime.now()
        self.assertTrue(timedelta(days=6, hours=23) < delta <= timedelta(days=7))
        mail = self._mails('cn.patone@example.com')
        self.assertEqual(len(mail), 1)
        body = mail.body_html
        self.assertIn('/consent/p/', body)
        for clinical in ('CN1816', 'Sprain', 'One', '2011'):
            self.assertNotIn(clinical, body)
        self.assertNotIn('<img', body)
        token = body.split('/consent/p/', 1)[1].split('"', 1)[0]
        self.assertNotIn(token, link.token_hash or '')
        self.assertEqual(self.env['sports.consent.link']._sc_find(token), link)

    def test_expiry_setting(self):
        self.env['ir.config_parameter'].sudo().set_param('bemade_sports_clinic.consent_link_days', '3')
        link, _token = self._personal_link()
        self.assertLessEqual(link.expires_at - fields.Datetime.now(), timedelta(days=3))

    def test_coach_cannot_send(self):
        self._login_coach()
        self.url_open('/my/player/%s/consent/link' % self.player.id, data={
            'csrf_token': self._csrf(), 'channel': 'email', 'recipient': 'athlete'})
        self.assertFalse(self.env['sports.consent.link'].search([('patient_id', '=', self.player.id)]))

    # -- UC-P2 ----------------------------------------------------------------
    def test_copy_link_shown_once(self):
        self._login_tp()
        resp = self.url_open('/my/player/%s/consent/link' % self.player.id, data={
            'csrf_token': self._csrf(), 'channel': 'copy', 'recipient': 'athlete'})
        self.assertIn('data-sc-consent-link-url="1"', resp.text)
        self.assertIn('/consent/p/', resp.text)
        link = self.env['sports.consent.link'].search([('patient_id', '=', self.player.id)])
        self.assertEqual(link.channel, 'copy')
        self.assertFalse(self._mails('cn.patone@example.com'))
        again = self.url_open(resp.url).text
        self.assertNotIn('data-sc-consent-link-url="1"', again)

    # -- UC-P3 ----------------------------------------------------------------
    def test_open_shows_dob_only_and_logs(self):
        link, token = self._personal_link()
        resp = self.url_open('/consent/p/%s' % token)
        self.assertEqual(resp.status_code, 200)
        self.assertIn('no-store', resp.headers.get('Cache-Control', ''))
        self.assertIn('noindex', resp.headers.get('X-Robots-Tag', ''))
        self.assertIn('name="date_of_birth"', resp.text)
        self.assertNotIn('data-sc-signature-pad', resp.text)
        for secret in ('Pat', 'One', 'CN1816', 'patone'):
            self.assertNotIn(secret, resp.text)
        access = link.access_ids
        self.assertEqual(access.filtered(lambda a: a.event == 'open').mapped('event'), ['open'])
        access = access.filtered(lambda a: a.event == 'open')
        self.assertTrue(access.ip_hash)
        self.assertNotIn('127.0.0.1', access.ip_hash)

    @mute_logger('odoo.addons.bemade_sports_clinic.controllers.consent_public')
    def test_dob_lockout(self):
        link, token = self._personal_link()
        for _i in range(3):
            resp = self._verified(token, dob='2011-03-11')
            self.assertEqual(resp.status_code, 303)
        self.assertTrue(link.locked_at)
        self.assertEqual(link.dob_failures, 3)
        page = self.url_open('/consent/p/%s' % token).text
        self.assertNotIn('data-sc-signature-pad', page)
        self.assertNotIn('name="date_of_birth"', page)
        self.assertIn('data-sc-consent-invalid="1"', page)
        self.assertIn('dob_locked', link.access_ids.mapped('event'))

    # -- UC-P4 ----------------------------------------------------------------
    def test_verified_submit_single_use(self):
        link, token = self._personal_link()
        resp = self._verified(token)
        self.assertEqual(resp.status_code, 303)
        form = self.url_open('/consent/p/%s' % token).text
        self.assertIn('data-sc-signature-pad="1"', form)
        self.assertIn('Pat One', form)  # the holder prefilled, after the check
        care = self.purposes['care']
        resp = self._public_post('/consent/p/%s' % token, holder_name='Pat One',
                                 signature=self._team_form()['signature'],
                                 **{'purpose_%s' % care.id: '1'})
        self.assertEqual(resp.status_code, 303)
        record = self.env['sports.consent.record'].search([('patient_id', '=', self.player.id)])
        self.assertEqual(record.channel, 'individual_link')
        self.assertEqual(record.recorded_by_id, self.tp)
        self.assertEqual(link.record_id, record)
        self.assertTrue(link.used_at)
        done = self.url_open(resp.headers['Location']).text
        self.assertIn('data-sc-consent-done="1"', done)
        again = self.url_open('/consent/p/%s' % token, allow_redirects=False)
        self.assertEqual(again.status_code, 404)
        self.assertIn('data-sc-consent-invalid="1"', again.text)

    def test_submit_without_check_refused(self):
        link, token = self._personal_link()
        page = self.url_open('/consent/p/%s' % token).text
        self.url_open('/consent/p/%s' % token, data={
            'csrf_token': self._page_csrf(page), 'holder_name': 'Pat One',
            'signature': self._team_form()['signature']}, allow_redirects=False)
        self.assertFalse(link.used_at)
        self.assertFalse(self.env['sports.consent.record'].search([('patient_id', '=', self.player.id)]))

    # -- UC-P5 ----------------------------------------------------------------
    def test_expired_revoked_misdirected(self):
        link, token = self._personal_link()
        link.sudo().write({'expires_at': fields.Datetime.now() - timedelta(minutes=1)})
        self.assertEqual(self.url_open('/consent/p/%s' % token).status_code, 404)
        link2, token2 = self._personal_link()
        self._login_tp()
        page = self.url_open('/my/player?player_id=%s&tab=info' % self.player.id).text
        self.assertIn('/my/consent/link/%s/revoke' % link2.id, page)
        self.url_open('/my/consent/link/%s/revoke' % link2.id, data={
            'csrf_token': self._csrf(), 'reason': 'misdirected'})
        self.assertTrue(link2.revoked_at)
        self.assertEqual(link2.revoke_reason, 'misdirected')
        self.assertIn('misdirected', link2.access_ids.mapped('event'))
        self.authenticate(None, None)
        self.assertEqual(self.url_open('/consent/p/%s' % token2).status_code, 404)

    # -- UC-P6 ----------------------------------------------------------------
    def _submit(self, token):
        self._verified(token)
        return self._public_post('/consent/p/%s' % token, holder_name='Pat One',
                                 signature=self._team_form()['signature'])

    def test_account_hook_off(self):
        _link, token = self._personal_link()
        resp = self._submit(token)
        done = self.url_open(resp.headers['Location']).text
        self.assertNotIn('data-sc-consent-claim', done)

    def test_account_hook_on(self):
        self.env['ir.config_parameter'].sudo().set_param('bemade_sports_clinic.consent_account_claim', 'True')
        link, token = self._personal_link()
        resp = self._submit(token)
        done = self.url_open(resp.headers['Location']).text
        self.assertIn('data-sc-consent-claim="1"', done)
        claim = done.split('?claim=', 1)[1].split('"', 1)[0]
        Link = self.env['sports.consent.link']
        self.assertEqual(Link._sc_claim_check(claim), link)
        self.assertEqual(link._sc_claim_holder(), ('athlete', 'Pat One'))
        self.assertEqual(Link._sc_claim_consume(claim), link)
        self.assertFalse(Link._sc_claim_check(claim))
        self.assertFalse(Link._sc_claim_consume(claim))

    # -- UC-P7 ----------------------------------------------------------------
    def test_bulk_send(self):
        # A third player without any e-mail: skipped.
        self.env['sports.patient'].create({
            'first_name': 'Noe', 'last_name': 'Mail', 'date_of_birth': '2009-01-01',
            'team_ids': [(6, 0, [self.team_a.id])]})
        self._login_tp()
        page = self.url_open('/my/team/%s/consent' % self.team_a.id).text
        self.assertIn('data-sc-action="consent.links.bulk"', page)
        self.url_open('/my/team/%s/consent/send' % self.team_a.id, data={'csrf_token': self._csrf()})
        links = self.env['sports.consent.link'].search([('patient_id.team_ids', 'in', self.team_a.ids)])
        self.assertEqual(set(links.mapped('recipient_email')), {'cn.patone@example.com', 'cn.mother@example.com'})
        # Twice: no second active link.
        self.url_open('/my/team/%s/consent/send' % self.team_a.id, data={'csrf_token': self._csrf()})
        self.assertEqual(self.env['sports.consent.link'].search_count(
            [('patient_id.team_ids', 'in', self.team_a.ids)]), 2)
