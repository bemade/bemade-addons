# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5588: the « To-dos » list and its tabs.

Acceptance criteria:

* UC-L1 With the to-dos on, a portal user's list holds their own to-dos
  only (the default domain), and « To-dos » is under « More » with its
  live badge.
* UC-L2 The tabs All / Overdue / Today / Upcoming carry their counts;
  ``?tab=overdue`` lists the overdue to-dos only; an unknown tab is All.
* UC-L3 Overdue / today / upcoming are split on the user's today in THEIR
  time zone, else the company's, else UTC.
* UC-L4 A consumer's ``_pk_activity_domain`` widens the list (a team's
  to-dos), the counts follow.
* UC-L5 Another user's to-do is not listed and its card answers 404.
* UC-L6 With the to-dos off for the app: no nav entry, and every page and
  route answers 404.
* UC-L7 (task 5692) A consumer's ``_pk_activity_view_domain`` (the to-dos
  one may OPEN) wider than its ``_pk_activity_domain`` (the list): a to-do
  outside the list but inside the view domain opens on its card and takes
  « Done » and « Delete » (still subject to ``_pk_activity_can_act``: a
  non-actor gets 403, not 404), yet stays out of the list, the tabs, the
  count and the badge. Without the hook the card follows the list domain.
Synthetic users only.
"""
from datetime import timedelta

import pytz

from odoo.tests import HttpCase, tagged

from odoo.addons.bemade_portal_kit.tests.common import pk_frontend_langs

from .common import enter, local_today, make_todo, pk_activity_people, pk_activity_shell, post


@tagged('post_install', '-at_install')
class TestPkActivityList(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env)
        pk_activity_people(cls)
        cls.overdue = make_todo(cls.env, cls.avery, -2, 'Overdue form')
        cls.today = make_todo(cls.env, cls.avery, 0, 'Today call')
        cls.upcoming = make_todo(cls.env, cls.avery, 5, 'Upcoming meeting')
        cls.blakes = make_todo(cls.env, cls.blake, 0, 'Blake private task')

    def _get(self, url, login='pka_avery'):
        self.authenticate(login, login)
        return self.url_open(url, allow_redirects=False)

    # UC-L1
    def test_own_list_and_nav(self):
        enter(self, pk_activity_shell(self.env))
        res = self._get('/my/app/activities')
        self.assertEqual(res.status_code, 200)
        for summary in ('Overdue form', 'Today call', 'Upcoming meeting'):
            self.assertIn(summary, res.text)
        self.assertNotIn('Blake private task', res.text)
        more = self._get('/my/app/more').text
        self.assertIn('data-pk-nav-key="pk_activities"', more)
        self.assertIn('href="/my/app/activities"', more)
        self.assertIn('data-pk-activity-badge', more)
        self.assertIn('data-pk-live-count-url="/my/app/activities/count"', more)

    # UC-L2
    def test_tabs_and_counts(self):
        enter(self, pk_activity_shell(self.env))
        groups = self.env['portal.kit'].with_user(self.avery).pk_activity_groups(self.avery)
        self.assertEqual({key: len(acts) for key, acts in groups.items()},
                         {'all': 3, 'overdue': 1, 'today': 1, 'upcoming': 1})
        res = self._get('/my/app/activities')
        for tab in ('all', 'overdue', 'today', 'upcoming'):
            self.assertIn('data-pk-tab="%s"' % tab, res.text)
        self.assertIn('data-pk-activity-tab-count="all">3<', res.text)
        self.assertIn('data-pk-activity-tab-count="overdue">1<', res.text)
        overdue = self._get('/my/app/activities?tab=overdue').text
        self.assertIn('Overdue form', overdue)
        self.assertNotIn('Today call', overdue)
        self.assertNotIn('Upcoming meeting', overdue)
        self.assertIn('Upcoming meeting', self._get('/my/app/activities?tab=nonsense').text)

    # UC-L3
    def test_today_in_user_tz(self):
        enter(self, pk_activity_shell(self.env))
        kit = self.env['portal.kit']
        for tz in ('Pacific/Kiritimati', 'Pacific/Pago_Pago'):
            self.avery.tz = tz
            self.assertEqual(kit.pk_activity_today(self.avery), local_today(tz))
        self.avery.tz = False
        self.env.company.partner_id.tz = 'Pacific/Kiritimati'
        self.assertEqual(kit.pk_activity_today(self.avery), local_today('Pacific/Kiritimati'))
        self.env.company.partner_id.tz = False
        self.assertEqual(kit.pk_activity_today(self.avery), local_today(pytz.utc.zone))

    # UC-L4
    def test_consumer_domain_widens(self):
        team = (self.avery | self.blake).ids
        enter(self, pk_activity_shell(self.env, domain=lambda kit, user: [('user_id', 'in', team)]))
        res = self._get('/my/app/activities')
        self.assertIn('Blake private task', res.text)
        self.assertIn('data-pk-activity-tab-count="all">4<', res.text)
        self.assertEqual(self._get('/my/app/activities/%s' % self.blakes.id).status_code, 200)

    # UC-L5
    def test_other_user_todo_hidden(self):
        enter(self, pk_activity_shell(self.env))
        self.assertEqual(self._get('/my/app/activities/%s' % self.blakes.id).status_code, 404)
        self.assertEqual(self._get('/my/app/activities/%s' % self.today.id).status_code, 200)
        self.assertEqual(self._get('/my/app/activities/999999999').status_code, 404)

    # UC-L6
    def test_off_everything_404(self):
        enter(self, pk_activity_shell(self.env, enabled=False))
        more = self._get('/my/app/more').text
        self.assertNotIn('pk_activities', more)
        for url in ('/my/app/activities', '/my/app/activities/%s' % self.today.id, '/my/app/activities/new',
                    '/my/app/activities/count'):
            with self.subTest(url=url):
                self.assertEqual(self._get(url).status_code, 404)
        for url in ('/my/app/activities/create', '/my/app/activities/%s/done' % self.today.id,
                    '/my/app/activities/%s/delete' % self.today.id):
            with self.subTest(url=url):
                self.assertEqual(post(self, url, 'pka_avery', summary='X').status_code, 404)
        self.assertTrue(self.today.exists())

    # UC-L7
    def test_view_domain_wider_than_list(self):
        team = (self.avery | self.blake).ids
        enter(self, pk_activity_shell(self.env, view_domain=lambda kit, user: [('user_id', 'in', team)]))
        kit = self.env['portal.kit'].with_user(self.avery)
        self.assertEqual(kit.pk_activity_get(self.blakes.id, self.avery), self.blakes)
        self.assertEqual(kit.pk_activity_get(self.today.id, self.avery), self.today)
        self.assertNotIn(self.blakes, kit.pk_activity_search(self.avery))
        self.assertEqual(self._get('/my/app/activities/%s' % self.blakes.id).status_code, 200)
        listing = self._get('/my/app/activities').text
        self.assertNotIn('Blake private task', listing)
        self.assertIn('data-pk-activity-tab-count="all">3<', listing)
        self.assertIn('data-pk-activity-tab-count="today">1<', listing)
        self.assertEqual(self._get('/my/app/activities/count').json()['count'], 2)
        self.assertEqual(kit.pk_activity_count(self.avery), 2)
        # Not an actor (neither assignee nor creator): seen, but refused.
        self.assertEqual(post(self, '/my/app/activities/%s/done' % self.blakes.id, 'pka_avery').status_code, 403)
        self.assertEqual(post(self, '/my/app/activities/%s/delete' % self.blakes.id, 'pka_avery').status_code,
                         403)
        self.assertTrue(self.blakes.exists())

    def test_view_domain_actor_done_and_delete(self):
        team = (self.avery | self.blake).ids
        enter(self, pk_activity_shell(self.env, view_domain=lambda kit, user: [('user_id', 'in', team)],
                                      can_act=lambda kit, act: True))
        res = post(self, '/my/app/activities/%s/done' % self.blakes.id, 'pka_avery')
        self.assertEqual(res.status_code, 303, res.text)
        self.assertFalse(self.blakes.exists() and self.blakes.sudo().active)
        other = make_todo(self.env, self.blake, 2, 'Blake second task')
        res = post(self, '/my/app/activities/%s/delete' % other.id, 'pka_avery')
        self.assertEqual(res.status_code, 303, res.text)
        self.assertFalse(other.exists())

    def test_view_domain_defaults_to_list_domain(self):
        team = (self.avery | self.blake).ids
        kit = self.env['portal.kit'].with_user(self.avery)
        with pk_activity_shell(self.env, domain=lambda kit, user: [('user_id', 'in', team)]):
            self.assertEqual(kit._pk_activity_view_domain(self.avery), [('user_id', 'in', team)])
            self.assertEqual(kit.pk_activity_get(self.blakes.id, self.avery), self.blakes)
        with pk_activity_shell(self.env):
            self.assertEqual(kit._pk_activity_view_domain(self.avery), [('user_id', '=', self.avery.id)])
            self.assertFalse(kit.pk_activity_get(self.blakes.id, self.avery))

    def test_upcoming_split_boundary(self):
        """A to-do due tomorrow is upcoming, yesterday overdue (no off-by-one)."""
        enter(self, pk_activity_shell(self.env))
        tomorrow = make_todo(self.env, self.avery, 1, 'Tomorrow')
        groups = self.env['portal.kit'].pk_activity_groups(self.avery)
        self.assertIn(tomorrow, groups['upcoming'])
        self.assertEqual(groups['today'], self.today)
        self.assertEqual(self.today.date_deadline, local_today())
        self.assertEqual(self.overdue.date_deadline, local_today() - timedelta(days=2))
