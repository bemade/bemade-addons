# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1796 — who may START a chat (``portal.kit._pk_chat_contacts``).
Synthetic people only (``chat_common_1796``).

Acceptance criteria:

* UC-K1 A coach's contacts are the therapists and the head therapist of the
  coach's teams (with an account) and the Fit Crew office; never another
  team's therapist, never a coach, never a client.
* UC-K2 A therapist's contacts are the coaches of their teams, every other
  therapist and the office; never another team's coach, never a client.
* UC-K3 A head therapist is a therapist (same rule).
* UC-K4 A client with no booking has the office only (the bookings addon
  adds the staff of their bookings).
* UC-K5 A user who is also office staff still gets their own role's
  contacts, and never themself.
* UC-K6 Temporary coverage gives no chat contact (permanent rows only).
* UC-K7 The routes: a coach gets 403 starting a chat with another team's
  therapist, 200 with their own team's therapist; a client gets 403 with a
  therapist (no booking).
* UC-K8 The chat is on in both Fit Crew apps.
"""
import json

from odoo.tests import HttpCase, TransactionCase, tagged

from odoo.addons.bemade_sports_clinic.models.sc_app_nav import SC_APP, SC_CLIENT_APP
from odoo.addons.bemade_sports_clinic.tests.chat_common_1796 import chat_people


def contacts(env, user):
    return env['portal.kit'].with_user(user).pk_chat_contacts(user)


@tagged('post_install', '-at_install')
class TestChatContacts1796(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        chat_people(cls)
        # The office: Oscar and any clinic administrator of the database
        # (the admin user holds every group).
        cls.office = cls.env['portal.kit']._sc_chat_office()

    def test_coach(self):  # UC-K1
        got = contacts(self.env, self.cora)
        self.assertEqual(got, (self.tess | self.hana).partner_id | self.office)

    def test_head_coach(self):  # UC-K1
        got = contacts(self.env, self.hugo)
        self.assertEqual(got, (self.tess | self.hana).partner_id | self.office)

    def test_therapist(self):  # UC-K2
        got = contacts(self.env, self.tess)
        expected = (self.cora | self.hugo | self.hana | self.theo).partner_id | self.office
        # Every other therapist (the therapist groups: office admins hold
        # the internal one through their group) — no other team's coach.
        self.assertEqual(got, expected)
        self.assertNotIn(self.ben.partner_id, got)
        self.assertNotIn(self.cleo.partner_id, got)

    def test_head_therapist(self):  # UC-K3
        got = contacts(self.env, self.hana)
        self.assertEqual(got, (self.cora | self.hugo | self.tess | self.theo).partner_id | self.office)

    def test_client_without_booking(self):  # UC-K4
        self.assertEqual(contacts(self.env, self.cleo), self.office)

    def test_office_never_themself(self):  # UC-K5
        got = contacts(self.env, self.oscar)
        self.assertNotIn(self.oscar.partner_id, got)
        # The office is a therapist through its group: every therapist.
        self.assertTrue((self.tess | self.hana | self.theo).partner_id <= got)

    def test_office_also_team_staff(self):  # UC-K5
        self.env['sports.team.staff'].create({
            'team_id': self.team_b.id, 'partner_id': self.oscar.partner_id.id, 'role': 'therapist'})
        got = contacts(self.env, self.oscar)
        self.assertIn(self.ben.partner_id, got, "their team's coach")
        self.assertNotIn(self.cora.partner_id, got)
        self.assertNotIn(self.oscar.partner_id, got)

    def test_temporary_coverage_is_no_contact(self):  # UC-K6
        self.env['sports.team.staff'].create({
            'team_id': self.team_a.id, 'partner_id': self.theo.partner_id.id, 'role': 'therapist',
            'source': 'event', 'is_auto_created': True})
        self.assertNotIn(self.theo.partner_id, contacts(self.env, self.cora))

    def test_chat_on_in_both_apps(self):  # UC-K8
        kit = self.env['portal.kit']
        self.assertTrue(kit._pk_chat_enabled(SC_APP))
        self.assertTrue(kit._pk_chat_enabled(SC_CLIENT_APP))


@tagged('post_install', '-at_install')
class TestChatStartRoute1796(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        chat_people(cls)

    def _start(self, login, partner):
        self.authenticate(login, login + '-pw-1796')
        page = self.url_open('/my/app/conversations')
        self.assertEqual(page.status_code, 200)
        token = page.text.split('csrf_token: "')[1].split('"')[0] if 'csrf_token: "' in page.text else ''
        return self.url_open('/my/app/chat/start', data={'partner_id': partner.id, 'csrf_token': token})

    def test_coach_other_team_therapist_refused(self):  # UC-K7
        resp = self._start('sc1796.cora', self.theo.partner_id)
        self.assertEqual(resp.status_code, 403)

    def test_coach_own_therapist_allowed(self):  # UC-K7
        resp = self._start('sc1796.cora', self.tess.partner_id)
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertTrue(json.loads(resp.text).get('id'))

    def test_client_therapist_refused(self):  # UC-K7
        resp = self._start('sc1796.cleo', self.tess.partner_id)
        self.assertEqual(resp.status_code, 403)
