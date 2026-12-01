# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5588: the badge (overdue + due today).

Acceptance criteria:

* UC-B1 ``GET /my/app/activities/count`` answers ``{count}`` = the user's
  overdue + today to-dos (upcoming ones not counted), never cached.
* UC-B2 The installed app's icon (``_pk_app_badge_count``) adds the same
  count, for the user's app with the to-dos on; 0 when off.
* UC-B3 The count follows a consumer's domain.
Synthetic users only.
"""
from odoo.tests import HttpCase, tagged

from .common import enter, make_todo, pk_activity_people, pk_activity_shell


@tagged('post_install', '-at_install')
class TestPkActivityBadge(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_activity_people(cls)
        make_todo(cls.env, cls.avery, -3, 'Late one')
        make_todo(cls.env, cls.avery, 0, 'Today one')
        make_todo(cls.env, cls.avery, 0, 'Today two')
        make_todo(cls.env, cls.avery, 4, 'Later one')
        make_todo(cls.env, cls.blake, -1, 'Blake late')

    # UC-B1
    def test_count_route(self):
        enter(self, pk_activity_shell(self.env))
        self.authenticate('pka_avery', 'pka_avery')
        res = self.url_open('/my/app/activities/count')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {'count': 3})
        self.assertEqual(res.headers.get('Cache-Control'), 'no-store')

    # UC-B2
    def test_app_badge(self):
        kit = self.env['portal.kit']
        with pk_activity_shell(self.env):
            self.assertEqual(kit._pk_app_badge_count(self.avery), 3)
            self.assertEqual(kit._pk_app_badge_count(self.blake), 1)
            self.assertEqual(kit.with_user(self.avery)._pk_app_badge_count(), 3)
        with pk_activity_shell(self.env, enabled=False):
            self.assertEqual(kit._pk_app_badge_count(self.avery), 0)

    # UC-B3
    def test_count_follows_domain(self):
        team = (self.avery | self.blake).ids
        with pk_activity_shell(self.env, domain=lambda kit, user: [('user_id', 'in', team)]):
            self.assertEqual(self.env['portal.kit'].pk_activity_count(self.avery), 4)
