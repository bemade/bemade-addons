"""Task 1836 — shared fixtures (synthetic only: this repository is public).

On top of Consent1816Common (« PC Org »: team A + team B; the TP is a
therapist on team A; « Pat One », born 2011-03-10, on team A):

* « Pat One » has an e-mail (the athlete, 14 and over, receives their link);
* « Kid Three », born 2016-05-05 (under 14), on team A, with a mother
  contact that has an e-mail and an « other » contact without one;
* ``head``: a portal therapist, head therapist of team A (the reminders).
"""
import re

from odoo import Command

from odoo.addons.bemade_sports_clinic.controllers.consent_public import (
    consent_dob_limiter, consent_submit_limiter)

from .consent_common_1816 import SIGNATURE, Consent1816Common

__all__ = ['ConsentLinks1836Common', 'SIGNATURE']


class ConsentLinks1836Common(Consent1816Common):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        # The public pages render fr_CA by default (kiosk parity).
        env['res.lang']._activate_lang('fr_CA')
        cls.player.partner_id.email = 'cn.patone@example.com'
        cls.kid = env['sports.patient'].create({
            'first_name': 'Kid', 'last_name': 'Three', 'date_of_birth': '2016-05-05'})
        cls.kid.team_ids = [Command.set([cls.team_a.id])]
        cls.kid_mother = env['sports.patient.contact'].create({
            'patient_id': cls.kid.id, 'name': 'CN Mother', 'contact_type': 'mother',
            'email': 'cn.mother@example.com'})
        cls.kid_other = env['sports.patient.contact'].create({
            'patient_id': cls.kid.id, 'name': 'CN Other', 'contact_type': 'other'})
        portal = env.ref('base.group_portal').id
        tp_g = env.ref('bemade_sports_clinic.group_portal_treatment_professional').id
        cls.head = env['res.users'].with_context(no_reset_password=True).create({
            'name': 'CN Head', 'login': 'cn.head@example.com', 'password': 'cn-head',
            'email': 'cn.head@example.com',
            'group_ids': [Command.set([portal, tp_g])],
        })
        env['sports.team.staff'].create({
            'team_id': cls.team_a.id, 'partner_id': cls.head.partner_id.id, 'role': 'head_therapist'})

    def setUp(self):
        super().setUp()
        consent_submit_limiter.reset()
        consent_dob_limiter.reset()

    # -- helpers --------------------------------------------------------------
    def _team_link(self, team=None, user=None):
        """Issue the team's link; returns (link, raw token)."""
        link = self.env['sports.consent.team.link']._sc_issue(team or self.team_a, user or self.tp)
        return link, link._sc_token()

    def _personal_link(self, patient=None, recipient='athlete', channel='copy', user=None):
        """Issue a personal link; returns (link, raw token)."""
        return self.env['sports.consent.link']._sc_issue(
            patient or self.player, recipient, channel, user or self.tp)

    def _page_csrf(self, html):
        match = re.search(r'name="csrf_token" value="([^"]+)"', html)
        return match.group(1) if match else ''

    def _public_post(self, get_url, post_url=None, **data):
        """GET the public form (as whoever is logged in), then POST it with
        its CSRF token. No redirect followed."""
        page = self.url_open(get_url).text
        data.setdefault('csrf_token', self._page_csrf(page))
        return self.url_open(post_url or get_url, data=data, allow_redirects=False)

    def _team_form(self, first='Pat', last='One', dob='2011-03-10', **extra):
        data = {'first_name': first, 'last_name': last, 'date_of_birth': dob,
                'signature': SIGNATURE}
        data.update(extra)
        return data
