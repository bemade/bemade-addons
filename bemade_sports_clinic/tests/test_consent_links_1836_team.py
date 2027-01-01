"""Task 1836 — the team consent link (QR code), a public page without account.

Acceptance criteria:

* UC-T1 A therapist of the team (or a clinic admin) opens « Consent link »
  from the team page: the URL and a QR code (no player data), a printable
  poster, « Renew » and « Disable ». A coach or a therapist of another team
  cannot.
* UC-T2 ``GET /consent/t/<token>`` (not logged in) renders French first
  (``?lang=en`` for English, per request): athlete first / last name, date
  of birth, the holder fields, the form text, one box per purpose, the
  signature pad. No player name or roster anywhere. Headers: no-store,
  no-cache, noindex. An unknown, renewed, disabled or expired token shows
  one generic « link not valid » page (404) — never a redirect to /<lang>/.
* UC-T3 A submission whose normalized name + date of birth match ONE player
  of the team records a consent (channel « Team QR code », signature, one
  decision per purpose asked, holder for the age, recorded by the link's
  issuer). The answer is a 303 to the same generic « Thank you » whether or
  not a player matched; no name is echoed.
* UC-T4 No match → a pending submission in the team's matching queue; no
  consent and no player created.
* UC-T5 Under 14: a parent / guardian name and relationship are required;
  « Parents » is recorded only for 14–17. A missing signature or field →
  back to the form with a generic hint, nothing recorded.
* UC-T6 Rate limit per IP: past the allowance, the page answers « Too many
  attempts » and records nothing.
"""
import re
from datetime import timedelta

from odoo import fields
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from .consent_links_common_1836 import ConsentLinks1836Common


@tagged('post_install', '-at_install', 'bsc_1836')
class TestConsentTeamLink1836(ConsentLinks1836Common):

    def _records(self, patient=None):
        return self.env['sports.consent.record'].search(
            [('patient_id', '=', (patient or self.player).id)])

    def _queue(self):
        return self.env['sports.consent.submission'].search([('team_id', '=', self.team_a.id)])

    # -- UC-T1 ----------------------------------------------------------------
    def test_team_page_link_card(self):
        self._login_tp()
        page = self.url_open('/my/team?team_id=%s&tab=players' % self.team_a.id).text
        self.assertIn('/my/team/%s/consent' % self.team_a.id, page)
        resp = self.url_open('/my/team/%s/consent' % self.team_a.id)
        self.assertEqual(resp.status_code, 200)
        self.assertIn('data-sc-action="consent.team_link.create"', resp.text)
        resp = self.url_open('/my/team/%s/consent/link' % self.team_a.id,
                             data={'csrf_token': self._csrf(), 'action': 'create'})
        link = self.env['sports.consent.team.link'].search([('team_id', '=', self.team_a.id)])
        self.assertEqual(len(link), 1)
        self.assertEqual(link.created_by_id, self.tp)
        page = self.url_open('/my/team/%s/consent' % self.team_a.id).text
        self.assertIn(link._sc_url(), page)
        self.assertIn('data-sc-consent-qr="1"', page)
        self.assertIn('data:image/png;base64,', page)
        poster = self.url_open('/my/team/%s/consent/poster' % self.team_a.id).text
        self.assertIn('PC Team A', poster)
        self.assertIn(link._sc_url(), poster)
        for name in (r'\bPat\b', r'\bKid\b', r'\bThree\b'):
            self.assertNotRegex(poster, name)
        # Renew: a new token, the old one dead; disable: none left.
        old_url = link._sc_url()
        self.url_open('/my/team/%s/consent/link' % self.team_a.id,
                      data={'csrf_token': self._csrf(), 'action': 'rotate'})
        current = self.env['sports.consent.team.link']._sc_current_for(self.team_a)
        self.assertTrue(current)
        self.assertNotEqual(current._sc_url(), old_url)
        self.assertFalse(link.active)
        self.url_open('/my/team/%s/consent/link' % self.team_a.id,
                      data={'csrf_token': self._csrf(), 'action': 'disable'})
        self.assertFalse(self.env['sports.consent.team.link']._sc_current_for(self.team_a))

    def test_team_link_refused(self):
        for login in (self._login_coach, self._login_plain):
            login()
            resp = self.url_open('/my/team/%s/consent' % self.team_a.id)
            self.assertNotIn('data-sc-action="consent.team_link.create"', resp.text)
            self.url_open('/my/team/%s/consent/link' % self.team_a.id,
                          data={'csrf_token': self._csrf(), 'action': 'create'})
        self.assertFalse(self.env['sports.consent.team.link'].search([('team_id', '=', self.team_a.id)]))
        # The TP of team A is not staff on team B.
        self._login_tp()
        self.url_open('/my/team/%s/consent/link' % self.team_b.id,
                      data={'csrf_token': self._csrf(), 'action': 'create'})
        self.assertFalse(self.env['sports.consent.team.link'].search([('team_id', '=', self.team_b.id)]))

    def test_token_stored_hashed(self):
        link, token = self._team_link()
        self.assertNotIn(token, (link.token_hash or ''))
        self.assertEqual(self.env['sports.consent.team.link']._sc_find(token), link)
        self.assertFalse(self.env['sports.consent.team.link']._sc_find(token[:-1] + 'x'))

    # -- UC-T2 ----------------------------------------------------------------
    def test_public_page(self):
        _link, token = self._team_link()
        resp = self.url_open('/consent/t/%s' % token, allow_redirects=False)
        self.assertEqual(resp.status_code, 200)
        page = resp.text
        self.assertIn('no-store', resp.headers.get('Cache-Control', ''))
        self.assertIn('noindex', resp.headers.get('X-Robots-Tag', ''))
        self.assertIn('lang="fr', page)
        self.assertIn('name="first_name"', page)
        self.assertIn('name="date_of_birth"', page)
        self.assertIn('data-sc-signature-pad="1"', page)
        self.assertIn('name="purpose_%s"' % self.purposes['care'].id, page)
        self.assertIn('PC Team A', page)
        for secret in (r'\bPat\b', r'\bKid\b', r'\bThree\b', 'CN1816', 'Sprain'):
            self.assertNotRegex(page, secret)
        self.assertNotIn('localStorage', page)
        resp = self.url_open('/consent/t/%s?lang=en' % token)
        self.assertIn('lang="en', resp.text)

    def test_invalid_tokens_generic(self):
        link, token = self._team_link()
        bad = self.url_open('/consent/t/%s' % ('x' * 32), allow_redirects=False)
        self.assertEqual(bad.status_code, 404)
        self.assertIn('data-sc-consent-invalid="1"', bad.text)
        self.assertIn('no-store', bad.headers.get('Cache-Control', ''))
        link.sudo().write({'valid_until': fields.Date.today() - timedelta(days=1)})
        expired = self.url_open('/consent/t/%s' % token, allow_redirects=False)
        self.assertEqual(expired.status_code, 404)
        strip = lambda html: re.sub(r'csrf_token: "[^"]*"', '', html)  # noqa: E731
        self.assertEqual(strip(expired.text), strip(bad.text))

    # -- UC-T3 / UC-T4 ----------------------------------------------------------
    def test_match_and_non_match_same_answer(self):
        _link, token = self._team_link()
        url = '/consent/t/%s' % token
        care, coaches = self.purposes['care'], self.purposes['coaches']
        matched = self._public_post(url, **self._team_form(
            first='  PAT ', last='óne', **{'purpose_%s' % care.id: '1', 'purpose_%s' % coaches.id: '1'}))
        self.assertEqual(matched.status_code, 303)
        record = self._records()
        self.assertEqual(len(record), 1)
        self.assertEqual(record.channel, 'team_qr')
        self.assertEqual(record.holder_type, 'athlete')
        self.assertEqual(record.recorded_by_id, self.tp)
        self.assertTrue(record.signature)
        decisions = {line.purpose_id.code: line.decision for line in record.line_ids}
        self.assertEqual(decisions['care'], 'given')
        self.assertEqual(decisions['coaches'], 'given')
        self.assertEqual(decisions['school'], 'refused')
        self.assertIn('parents', decisions)
        self.assertFalse(self._queue())

        players_before = self.env['sports.patient'].search_count([])
        unmatched = self._public_post(url, **self._team_form(
            first='Nobody', last='Known', dob='2010-01-01', **{'purpose_%s' % care.id: '1'}))
        self.assertEqual(unmatched.status_code, 303)
        self.assertEqual(unmatched.headers['Location'], matched.headers['Location'])
        self.assertEqual(self.env['sports.patient'].search_count([]), players_before)
        queued = self._queue()
        self.assertEqual(len(queued), 1)
        self.assertEqual(queued.state, 'pending')
        self.assertEqual(queued.first_name, 'Nobody')
        self.assertEqual(queued.given_purpose_ids, care)
        self.assertTrue(queued.signature)
        # Right name, wrong date of birth: queued, not recorded.
        self._public_post(url, **self._team_form(dob='2011-03-11'))
        self.assertEqual(len(self._records()), 1)
        self.assertEqual(len(self._queue()), 2)

        done_a = self.url_open(matched.headers['Location']).text
        self.assertIn('data-sc-consent-done="1"', done_a)
        self.assertNotIn('Pat', done_a)
        self.assertNotIn('Nobody', done_a)

    # -- UC-T5 ----------------------------------------------------------------
    def test_under_14_needs_parent(self):
        _link, token = self._team_link()
        url = '/consent/t/%s' % token
        care, parents = self.purposes['care'], self.purposes['parents']
        resp = self._public_post(url, **self._team_form(
            first='Kid', last='Three', dob='2016-05-05', **{'purpose_%s' % care.id: '1'}))
        self.assertEqual(resp.status_code, 303)
        self.assertIn('error=', resp.headers['Location'])
        self.assertFalse(self._records(self.kid))
        self.assertFalse(self._queue())
        self._public_post(url, **self._team_form(
            first='Kid', last='Three', dob='2016-05-05', holder_name='CN Mother',
            holder_relationship='mother',
            **{'purpose_%s' % care.id: '1', 'purpose_%s' % parents.id: '1'}))
        record = self._records(self.kid)
        self.assertEqual(record.holder_type, 'parent_guardian')
        self.assertEqual(record.holder_name, 'CN Mother')
        self.assertNotIn('parents', record.line_ids.purpose_id.mapped('code'))

    def test_signature_required(self):
        _link, token = self._team_link()
        resp = self._public_post('/consent/t/%s' % token, **self._team_form(signature=''))
        self.assertIn('error=', resp.headers['Location'])
        self.assertFalse(self._records())
        self.assertFalse(self._queue())

    # -- UC-T6 ----------------------------------------------------------------
    @mute_logger('odoo.addons.bemade_sports_clinic.controllers.consent_public')
    def test_rate_limit_per_ip(self):
        _link, token = self._team_link()
        url = '/consent/t/%s' % token
        location = None
        for _i in range(12):
            resp = self._public_post(url, **self._team_form(first='Nobody', last='Known', dob='2010-01-01'))
            location = resp.headers['Location']
        self.assertIn('locked', location)
        self.assertLessEqual(len(self._queue()), 10)
