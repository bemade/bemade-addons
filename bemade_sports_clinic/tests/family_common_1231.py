"""Task 1231 — shared fixtures (synthetic only: this repository is public).

On top of ConsentLinks1836Common (« PC Org »: team A + team B; ``tp`` a
portal therapist and ``head`` a head therapist of team A, ``coach`` a
coach of team A; « Pat One » on team A, 15, with an e-mail; « Kid Three »
on team A, 10, with a mother contact that has an e-mail; « Pat Two » on
team B), relative to TODAY so the age rule never drifts:

* ``teen``: « Teen Four », 15, team A, a mother contact with an e-mail;
* ``adult``: « Adult Five », 18 since yesterday, team A, a father contact;
* ``sib``: « Sib Six », 8, team B, whose mother is the same person as Kid
  Three's (same e-mail: one parent account, two children);
* helpers that make the player / parent accounts directly (the invitation
  itself is covered by test_family_invite_1231).
"""
import json
import re

from dateutil.relativedelta import relativedelta

from odoo import Command, fields

from .consent_links_common_1836 import ConsentLinks1836Common

PASSWORD = 'family-1231-pw'


class Family1231Common(ConsentLinks1836Common):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        today = fields.Date.context_today(env['res.users'])
        cls.today = today
        Patient = env['sports.patient']
        Contact = env['sports.patient.contact']
        # Pat One: 15 today (the 1816 fixture's fixed date would drift).
        cls.player.date_of_birth = today - relativedelta(years=15, days=30)
        cls.kid.date_of_birth = today - relativedelta(years=10)
        cls.teen = Patient.create({'first_name': 'Teen', 'last_name': 'Four',
                                   'date_of_birth': today - relativedelta(years=15, days=10),
                                   'match_status': 'no'})
        cls.teen.team_ids = [Command.set([cls.team_a.id])]
        cls.teen_mother = Contact.create({'patient_id': cls.teen.id, 'name': 'FM Teen Mother',
                                          'contact_type': 'mother', 'email': 'fm.teenmother@example.com'})
        cls.adult = Patient.create({'first_name': 'Adult', 'last_name': 'Five',
                                    'date_of_birth': today - relativedelta(years=18, days=1)})
        cls.adult.team_ids = [Command.set([cls.team_a.id])]
        cls.adult_father = Contact.create({'patient_id': cls.adult.id, 'name': 'FM Adult Father',
                                           'contact_type': 'father', 'email': 'fm.adultfather@example.com'})
        cls.sib = Patient.create({'first_name': 'Sib', 'last_name': 'Six',
                                  'date_of_birth': today - relativedelta(years=8)})
        cls.sib.team_ids = [Command.set([cls.team_b.id])]
        cls.sib_mother = Contact.create({'patient_id': cls.sib.id, 'name': 'CN Mother',
                                         'contact_type': 'mother', 'email': 'cn.mother@example.com'})
        # A clinical note on Pat One (must never reach a family account).
        cls.injury.internal_notes = 'FM1231 secret internal note'

    # -- accounts --------------------------------------------------------------
    def _player_account(self, patient, login):
        patient.email = login
        user = self.env['res.users']._sc_family_account(patient.partner_id, 'player', login)
        user.password = PASSWORD
        return user

    def _parent_account(self, contacts, login):
        partner = self.env['sc.family.portal']._sc_parent_partner(contacts[:1])
        contacts.partner_id = partner
        user = self.env['res.users']._sc_family_account(partner, 'parent', login)
        user.password = PASSWORD
        return user

    def _login(self, user):
        self.authenticate(user.login, PASSWORD)

    def _call_kw(self, model, method, args=None, kwargs=None):
        """JSON-RPC call_kw as the logged-in user: ``(result, error)``."""
        resp = self.url_open(
            '/web/dataset/call_kw/%s/%s' % (model, method),
            data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'params': {
                'model': model, 'method': method, 'args': args or [], 'kwargs': kwargs or {}}}),
            headers={'Content-Type': 'application/json'})
        payload = resp.json()
        return payload.get('result'), payload.get('error')

    def _consent_parents(self, patient, decision='given'):
        """A consent for ``patient`` (14–17) answering ``parents``."""
        return self._consent(patient, fields.Datetime.now(), {
            'care': 'given', 'coaches': 'given', 'parents': decision, 'school': 'given'})

    def _any_csrf(self, url='/my/home'):
        """A CSRF token of the logged-in session (a form's, or the page's
        session value)."""
        html = self.url_open(url).text
        match = (re.search(r'name="csrf_token" value="([^"]+)"', html)
                 or re.search(r'csrf_token["\']?\s*[:=]\s*["\']([^"\']+)', html))
        return match.group(1) if match else ''
