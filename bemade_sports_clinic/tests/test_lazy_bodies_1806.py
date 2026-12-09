"""Task 1806 — lighter pages: the heavy, rarely opened parts load on open
(the kit's « Lazy sheet bodies », toolkit #5654). Synthetic fixtures only.

Acceptance criteria covered here (the tours: test_card_med_pills_1652,
test_medical_alerts_1630; the home's injury cards: test_dashboard_round1_1624;
the calendars' first view: test_events_calendar_first_view_1806 and the
bookings' test_bookings_first_view_1806):

* UC-1 ``GET /my/player/<id>/medical/<family>/body`` answers the card popup's
  body (no layout, ``no-store``) for a therapist (editable) and a coach (read
  only) on their players; 403 for a player outside their teams or a user
  without the clinic's medical-alert access, 404 for an unknown player, an
  unknown family or a family the viewer gets no pill for (a coach and a
  « none » level).
* UC-2 ``GET /my/injury/<id>/card/body`` answers an injury card's body (its
  sections, islands, delete sheet) for the viewer of the injury's player;
  403 outside the viewer's teams, 404 for an unknown injury.
* UC-2b (tour ``sc_1806_lazy_injury_card``, phone) a home injury card comes
  folded with an empty body; its pencil unfolds it, the body comes in with
  its island mounted, a diagnosis edit saves and the card's title follows.
* UC-3 Joueurs (/my/players) renders no medical popup body and runs no
  per-player medical query: ``_sc_medical_pills`` is never called while the
  page renders, and the page's query count stays flat as the number of
  players with medical items grows.
"""
from unittest.mock import patch

from lxml import html as lxml_html

from odoo import Command
from odoo.tests import tagged

from odoo.addons.bemade_sports_clinic.tests.dashboard_common_1624 import Dashboard1624Common
from odoo.addons.bemade_sports_clinic.tests.medical_common_1677 import set_medical
from odoo.addons.bemade_sports_clinic.tests.test_dashboard_verify_player_1748 import _Player1748
from odoo.addons.bemade_sports_clinic.tests.test_medical_card_pills_1630 import MedicalCards1630Common


@tagged('post_install', '-at_install')
class TestLazyBodies1806(MedicalCards1630Common):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # A player of a team neither the coach nor the therapist staffs.
        set_medical(cls.player_b, allergies=[('Synthetic latex', True)], conditions=[], epipen=False)
        cls.injury_b = cls.env['sports.patient.injury'].create({
            'patient_id': cls.player_b.id, 'diagnosis': 'Synthetic out of scope'})

    def setUp(self):
        super().setUp()
        self._switch(True)

    def _status(self, url):
        return self.url_open(url).status_code

    @staticmethod
    def _medical_url(player_id, family):
        return '/my/player/%s/medical/%s/body' % (player_id, family)

    # -- UC-1 ----------------------------------------------------------------
    def test_medical_body_therapist(self):
        self._login_tp()
        for family in ('allergy', 'medical_alert'):
            resp = self.url_open(self._medical_url(self.player.id, family))
            self.assertEqual(resp.status_code, 200, family)
            self.assertIn('no-store', resp.headers.get('Cache-Control', ''))
            self.assertNotIn('<html', resp.text)
            body = lxml_html.fromstring('<div>%s</div>' % resp.text)
            sheet = body.xpath('//*[contains(@class, "o_sc_med_sheet")]')
            self.assertEqual(len(sheet), 1, family)
            self.assertEqual(sheet[0].get('data-sc-med-family'), family)
            self.assertEqual(sheet[0].get('data-sc-med-editable'), '1')
            # The head pill comes with the body (a body fragment).
            head = body.xpath('//*[@data-sc-med-head-src]')
            self.assertEqual(len(head), 1, family)
            self.assertEqual(head[0].get('data-pk-fragment'),
                             'sports.patient:%s:medical-%s-head' % (self.player.id, family))
        self.assertIn('Synthetic peanut', self.url_open(self._medical_url(self.player.id, 'allergy')).text)
        # Outside the therapist's teams, unknown player / family.
        self.assertEqual(self._status(self._medical_url(self.player_b.id, 'allergy')), 403)
        self.assertEqual(self._status(self._medical_url(999999999, 'allergy')), 404)
        self.assertEqual(self._status(self._medical_url(self.player.id, 'nope')), 404)

    def test_medical_body_coach(self):
        self._login_coach()
        resp = self.url_open(self._medical_url(self.player.id, 'allergy'))
        self.assertEqual(resp.status_code, 200)
        body = lxml_html.fromstring('<div>%s</div>' % resp.text)
        self.assertTrue(body.xpath('//*[contains(@class, "o_sc_med_sheet")]'))
        self.assertFalse(body.xpath('//*[@data-sc-med-editable] | //button[@data-pk-edit-toggle] | //form'))
        # A coach gets no pill for a « none » level: no body either.
        self.assertEqual(self._status(self._medical_url(self.other.id, 'medical_alert')), 404)
        self.assertEqual(self._status(self._medical_url(self.player_b.id, 'allergy')), 403)

    def test_medical_body_without_clinic_role(self):
        self._login_plain()
        self.assertEqual(self._status(self._medical_url(self.player.id, 'allergy')), 403)

    # -- UC-2 ----------------------------------------------------------------
    def test_injury_body_access(self):
        url = '/my/injury/%s/card/body'
        for login in (self._login_tp, self._login_coach):
            login()
            resp = self.url_open(url % self.injury.id)
            self.assertEqual(resp.status_code, 200, login.__name__)
            self.assertIn('no-store', resp.headers.get('Cache-Control', ''))
            body = lxml_html.fromstring('<div>%s</div>' % resp.text)
            self.assertEqual(len(body.xpath('//*[contains(@class, "o_sc_injury_sections")]')), 1)
            self.assertTrue(body.xpath('//*[@data-pk-fragment="sports.patient.injury:%s:read"]' % self.injury.id))
            self.assertEqual(self._status(url % self.injury_b.id), 403, login.__name__)
            self.assertEqual(self._status(url % 999999999), 404, login.__name__)
        # The therapist's body carries the islands and the delete sheet.
        self._login_tp()
        text = self.url_open(url % self.injury.id).text
        self.assertIn('owl-component', text)
        self.assertIn('sc_delete_injury_sheet_%s' % self.injury.id, text)
        self._login_plain()
        self.assertIn(self._status(url % self.injury.id), (403, 404))

    def test_injury_body_home_returns_home(self):
        """Review of #1806 (owner 2026-12-09): a home card's body (``?home=
        dash-<id>``) sends its upload back home with the card open, and its
        delete back home; a forged scope falls back to the player's page."""
        self._login_tp()
        url = '/my/injury/%s/card/body' % self.injury.id
        body = lxml_html.fromstring('<div>%s</div>' % self.url_open(url + '?home=dash-7').text)
        returns = body.xpath('//input[@name="return_url"]/@value')
        self.assertIn('/my/home?sc_list=dash-7&injury=%s#dash-7-injury-%s'
                      % (self.injury.id, self.injury.id), returns)
        self.assertIn('/my/home?sc_list=dash-7', returns)
        self.assertFalse([r for r in returns if r.startswith('/my/player')], returns)
        forged = lxml_html.fromstring('<div>%s</div>' % self.url_open(
            url + '?home=https://evil.example').text)
        self.assertFalse([r for r in forged.xpath('//input[@name="return_url"]/@value')
                          if 'evil' in r or r.startswith('/my/home')])

    # -- UC-3 ----------------------------------------------------------------
    def _queries(self, url):
        self.env.flush_all()
        self.env.invalidate_all()
        self.url_open(url)  # warm-up (assets, session, caches)
        self.env.flush_all()
        self.env.invalidate_all()
        before = self.cr.sql_log_count
        resp = self.url_open(url)
        self.assertEqual(resp.status_code, 200)
        return self.cr.sql_log_count - before

    def _fill(self, team, count, start):
        for n in range(count):
            player = self.env['sports.patient'].create({
                'first_name': 'Synthetic', 'last_name': 'Med %03d' % (start + n),
                'team_ids': [Command.set([team.id])],
            })
            set_medical(player, allergies=[('Synthetic nut %s' % n, True)],
                        conditions=[('Synthetic asthma %s' % n, True, 'Synthetic inhaler')], epipen=True)

    def test_players_page_renders_no_medical_body(self):
        Patient = type(self.env['sports.patient'])
        original = Patient._sc_medical_pills
        calls = []

        def spy(records, *args, **kwargs):
            calls.append(records.ids)
            return original(records, *args, **kwargs)

        self._login_tp()
        with patch.object(Patient, '_sc_medical_pills', spy):
            resp = self.url_open('/my/players')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(calls, [], 'a per-player medical query in the page')
        tree = lxml_html.fromstring(resp.text)
        self.assertTrue(tree.xpath('//button[@data-pk-sheet-url]'))
        self.assertFalse(tree.xpath('//*[contains(@class, "o_sc_med_sheet")]'))
        self.assertNotIn('Synthetic peanut</span>', ''.join(
            lxml_html.tostring(d, encoding='unicode') for d in tree.xpath('//dialog')))

    def test_players_page_queries_flat(self):
        team_small = self.env['sports.team'].create({'name': 'PC Med Small', 'parent_id': self.org.id})
        team_big = self.env['sports.team'].create({'name': 'PC Med Big', 'parent_id': self.org.id})
        for team in (team_small, team_big):
            self.env['sports.team.staff'].create({
                'team_id': team.id, 'partner_id': self.tp.partner_id.id, 'role': 'therapist',
            })
        self._fill(team_small, 3, 0)
        self._fill(team_big, 15, 100)
        self._login_tp()
        small = self._queries('/my/players?team_id=%s' % team_small.id)
        big = self._queries('/my/players?team_id=%s' % team_big.id)
        # 12 more players, each with two medical lists: the former per-player
        # popups cost several queries each (measured before task 1806).
        self.assertLess(big - small, 10, 'players list: %s vs %s queries' % (small, big))


@tagged('post_install', '-at_install')
class TestLazyInjuryCardTour1806(_Player1748, Dashboard1624Common):
    """UC-2 in a browser (phone): the home's injury card unfolds from its
    pencil, its body comes in, its island edits and saves, the card's title
    follows (tour ``sc_1806_lazy_injury_card``)."""
    browser_size = '390x844'

    def test_lazy_injury_card(self):
        self.start_tour('/my/home', 'sc_1806_lazy_injury_card', login='pc.tp@example.com')
        self.inj_yellow.invalidate_recordset()
        self.assertEqual(self.inj_yellow.diagnosis, 'Synthetic lazy edit 1806')
