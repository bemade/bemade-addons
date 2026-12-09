"""Task 1806 — the events calendar's first view (kit 1.23, toolkit #5655).
Synthetic fixtures only.

Acceptance criteria:

* UC-C1 /my/events/calendar carries this week's events with the page: the
  plain day-by-day list (``[data-pk-calendar-static]``) names them, and the
  calendar component's props carry ``initialRange`` (this week) and
  ``initialEvents`` — the kit's calendar answers its first fetch of that week
  from them (no feed request on first paint).
* UC-C2 The first view is the feed's own payload for that week
  (``_sc_events_feed_payload``): the same scope (a coach sees only their
  teams' events) and the same filters as the component's params; an event
  outside the week is not in it.
* UC-C3 The feed route answers as before (the same payload helper).

The « no request on first paint » itself is the kit's (its calendar tour);
on this page it is checked in the /dev-review click-through.
"""
import json
from datetime import timedelta

from lxml import html as lxml_html

from odoo import Command
from odoo.tests import tagged

from odoo.addons.bemade_sports_clinic.tests.test_app_shell_switch_1538 import AppShellCommon


@tagged('post_install', '-at_install')
class TestEventsCalendarFirstView1806(AppShellCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        (cls.coach | cls.tp).write({'tz': 'America/Toronto'})
        week = env['portal.kit'].with_user(cls.tp)._pk_calendar_week()
        start = week['utc_start'] + timedelta(days=1, hours=15)

        def _event(name, at, team, staff=None):
            return env['sports.event'].create({
                'name': name, 'event_type': 'game', 'state': 'confirmed',
                'team_ids': [Command.set([team.id])],
                'date_start': at, 'date_end': at + timedelta(hours=2),
                'assigned_staff_ids': [Command.set(staff.ids if staff else [])],
            })
        # A: the therapist's; B: unassigned, same team; C: another team.
        cls.ev_week_a = _event('Synthetic week game A', start, cls.team_a, cls.tp)
        cls.ev_week_b = _event('Synthetic week game B', start + timedelta(hours=3), cls.team_a)
        cls.ev_week_c = _event('Synthetic week game C', start + timedelta(hours=5), cls.team_b)
        cls.ev_next = _event('Synthetic next week game', week['utc_end'] + timedelta(days=2), cls.team_a, cls.tp)
        cls.week = week

    def setUp(self):
        super().setUp()
        self._switch(True)

    def _calendar(self, query=''):
        resp = self.url_open('/my/events/calendar' + query)
        self.assertEqual(resp.status_code, 200)
        tree = lxml_html.fromstring(resp.text)
        static = tree.xpath('//*[@data-pk-calendar-static]')
        self.assertEqual(len(static), 1)
        comp = tree.xpath('//owl-component[@name="bemade_portal_kit.pk_calendar"]')
        self.assertEqual(len(comp), 1)
        return static[0], json.loads(comp[0].get('props'))

    def test_therapist_first_view(self):
        self._login_tp()
        # Task 1730: a therapist opens on « My events » — the first view
        # follows the component's filters.
        static, props = self._calendar()
        text = static.text_content()
        self.assertIn('Synthetic week game A', text)
        self.assertNotIn('Synthetic week game B', text)
        self.assertNotIn('Synthetic next week game', text)
        self.assertEqual(props['params'].get('view_type'), 'my')
        static_all, _props = self._calendar('?view_type=all')
        self.assertIn('Synthetic week game B', static_all.text_content())
        self.assertEqual(props['feedUrl'], '/my/events/calendar/data')
        self.assertTrue(props.get('initialRange'))
        titles = {event['title'] for event in props['initialEvents']}
        self.assertIn('Synthetic week game A', titles)
        self.assertNotIn('Synthetic next week game', titles)
        # The static rows link to the event.
        self.assertTrue(static.xpath('.//a[@href="/my/event?event_id=%s"]' % self.ev_week_a.id))

    def test_coach_first_view_is_scoped(self):
        self._login_coach()
        static, props = self._calendar()
        text = static.text_content()
        self.assertIn('Synthetic week game A', text)
        self.assertIn('Synthetic week game B', text)
        self.assertNotIn('Synthetic week game C', text)
        self.assertNotIn('Synthetic week game C', {event['title'] for event in props['initialEvents']})

    def test_feed_same_payload(self):
        self._login_tp()
        start = self.week['utc_start'].isoformat() + 'Z'
        end = self.week['utc_end'].isoformat() + 'Z'
        resp = self.url_open('/my/events/calendar/data?start=%s&end=%s' % (start, end))
        self.assertEqual(resp.status_code, 200)
        ids = {item['id'] for item in resp.json()}
        self.assertIn(self.ev_week_a.id, ids)
        self.assertIn(self.ev_week_b.id, ids)
        self.assertNotIn(self.ev_next.id, ids)
        # The filters as the component sends them.
        resp = self.url_open('/my/events/calendar/data?start=%s&end=%s&view_type=my&assigned_user_id=%s'
                             % (start, end, self.tp.id))
        self.assertEqual({item['id'] for item in resp.json()}, {self.ev_week_a.id})
        self._login_plain()
        self.assertEqual(self.url_open('/my/events/calendar/data?start=%s&end=%s' % (start, end)).json(), [])
