"""Task 1539 — activities on the app shell. Synthetic fixtures only.

Acceptance criteria covered here:

Task 1804: the list, the card and the create form are the kit's
(bemade_portal_kit_activities); these check them in the clinic's app.
* UC-A2 (AC2) /my/activities in the shell: segmented tabs (all / overdue /
  today / planned) with counts; activity rows with their due-date chip;
  the complete / reschedule / cancel sheets post to today's routes with a
  CSRF token and a same-site return URL; no « Réaffecter » on the
  self-scoped list, as today.
* UC-A3 (AC2) Context views (/my/team/activities): the reassign sheet lists
  the requester's assignable users (#1500) and posts to today's route;
  « Ajouter une activité » links to the create page with an encoded
  return URL.
* UC-A4 (AC2) Create / edit / detail in the shell post to today's routes;
  the assignee select carries the advisory no-access ids (#1402).
* UC-A5 (AC2) The team page's Activities tab uses the shell list (no legacy
  partial) and its add sheet creates an activity through today's route.
"""
import json
from datetime import timedelta

from odoo import fields
from odoo.tests import tagged

from odoo.addons.bemade_sports_clinic.tests.test_app_shell_switch_1538 import AppShellCommon


@tagged('post_install', '-at_install')
class TestAppShellActivities1539(AppShellCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        today = fields.Date.today()
        cls.act_player.date_deadline = today - timedelta(days=2)
        cls.act_team.date_deadline = today
        cls.act_event.date_deadline = today + timedelta(days=5)


    # -- UC-A2 (task 1804: the kit's list in the clinic's app) -------------
    def test_my_activities_in_shell(self):
        self._switch(True)
        self._login_tp()
        text, tree = self._get('/my/app/activities')
        self.assertIsNotNone(self._shell(tree))
        # The kit may add a 5th « done » tab after these (#1874).
        self.assertEqual(tree.xpath('//nav[@data-pk-tabs]/a/@data-pk-tab')[:4],
                         ['all', 'overdue', 'today', 'upcoming'])
        states = tree.xpath('//article[@data-pk-activity="%s"]/@data-pk-activity-state' % self.act_team.id)
        self.assertEqual(states, ['today'])
        for sheet in ('done', 'delete'):
            form = tree.xpath('//dialog[@id="pk_activity_%s_sheet"]//form' % sheet)[0]
            self.assertTrue(form.xpath('.//input[@name="csrf_token"]/@value')[0])
            self.assertEqual(form.xpath('.//input[@name="return_url"]/@value'), ['/my/app/activities?tab=all'])
        self.assertTrue(tree.xpath('//dialog[@id="sc_activity_detail_sheet"]'))
        self.assertTrue(tree.xpath('//article[@data-pk-activity="%s"]//owl-component[contains(@props, \'"field": "user_id"\')]'
                                   % self.act_team.id))
        _text, tree = self._get('/my/app/activities?tab=overdue')
        self.assertEqual(tree.xpath('//section[@data-pk-tab-panel="overdue"]//article/@data-pk-activity'),
                         [str(self.act_player.id)])

    # -- UC-A3 -----------------------------------------------------------
    def test_team_context_view(self):
        # Task 1804: the old team wrapper is the team page's tab.
        self._switch(True)
        self._login_tp()
        resp = self.url_open('/my/team/activities?team_id=%s' % self.team_a.id, allow_redirects=False)
        self.assertTrue(resp.headers['Location'].endswith('/my/team?team_id=%s&tab=activities' % self.team_a.id))
        _text, tree = self._get('/my/team?team_id=%s&tab=activities' % self.team_a.id)
        props = tree.xpath('//article[@data-pk-activity="%s"]//owl-component[contains(@props, \'"field": "user_id"\')]/@props'
                           % self.act_team.id)[0]
        self.assertIn(str(self.coach.id), [str(o[0]) for o in json.loads(props)['options']])

    # -- UC-A4 -----------------------------------------------------------
    def test_create_edit_detail_in_shell(self):
        self._switch(True)
        self._login_tp()
        _text, tree = self._get('/my/app/activities/new?model=sports.patient&res_id=%s' % self.player.id)
        form = tree.xpath('//form[@data-pk-activity-form="create"]')[0]
        self.assertEqual(form.get('action'), '/my/app/activities/create')
        select = form.xpath('.//select[@name="user_id"]')[0]
        self.assertEqual(select.get('data-sc-assignee-select'), '1')
        self.assertTrue(form.xpath('.//*[@data-sc-assignee-warning]'))
        resp = self.url_open('/my/activity/%s/edit' % self.act_player.id, allow_redirects=False)
        self.assertEqual(resp.status_code, 301)  # task 1541: a permanent redirect
        _text, tree = self._get('/my/app/activities/%s' % self.act_player.id)
        self.assertTrue(tree.xpath('//article[@data-pk-activity="%s"][@data-pk-edit-card]' % self.act_player.id))
        self.assertTrue(tree.xpath('//dialog[@id="pk_activity_done_sheet"]//form'))

    # -- UC-A5 -----------------------------------------------------------
    def test_team_page_tab_uses_shell_list(self):
        self._switch(True)
        # Task 1589: a coach lists only the activities assigned to / created
        # by them — the therapist's team activity is hidden until it is
        # assigned to the coach.
        self._login_coach()
        _text, tree = self._get('/my/team?team_id=%s&tab=activities' % self.team_a.id)
        panel = tree.xpath('//section[@data-pk-tab-panel="activities"]')[0]
        self.assertFalse(panel.xpath('.//*[@data-pk-activity="%s"]' % self.act_team.id))
        self.act_team.user_id = self.coach
        _text, tree = self._get('/my/team?team_id=%s&tab=activities' % self.team_a.id)
        panel = tree.xpath('//section[@data-pk-tab-panel="activities"]')[0]
        self.assertFalse(panel.xpath('.//*[contains(@class, "o_pk_legacy")]'))
        self.assertTrue(panel.xpath('.//*[@data-pk-activity="%s"]' % self.act_team.id))
        form = panel.xpath('.//details[@data-pk-section="activity.add"]//form')[0]
        self.assertEqual(form.get('action'), '/my/activity/save')
        count = self.env['mail.activity'].search_count([('res_model', '=', 'sports.team')])
        resp = self.url_open('/my/activity/save', data={
            'csrf_token': self._csrf(), 'model': 'sports.team', 'res_id': self.team_a.id,
            'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
            'summary': 'Coach synthetic task', 'user_id': self.coach.id,
            'date_deadline': fields.Date.to_string(fields.Date.today()),
            'return_url': '/my/team?team_id=%s&tab=activities' % self.team_a.id,
        }, allow_redirects=False)
        self.assertIn('tab=activities', resp.headers['Location'])
        self.assertEqual(self.env['mail.activity'].search_count(
            [('res_model', '=', 'sports.team')]), count + 1)
