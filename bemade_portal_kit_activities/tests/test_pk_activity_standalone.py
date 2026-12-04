# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5694: an app served without the kit's switch opts in to the to-dos
by registering ``'standalone': True`` (no override of
``_pk_activities_on_for``).

Acceptance criteria:

* UC-SA1 Switch off, the app registered ``'standalone': True`` with the
  to-dos on: ``_pk_activities_on_for(user)`` is True for its users, the
  installed app's badge counts the to-dos, and the routes answer (the
  count, the list).
* UC-SA2 Switch off, the app NOT standalone: the to-dos are off (False,
  no badge, 404), as before.
* UC-SA3 Switch on: unchanged, standalone or not (on with the to-dos on,
  off with them off, even for a standalone app).
* UC-SA4 The public user and a user without an app role: off, whatever
  the switch and ``standalone``.
Synthetic users only.
"""
from odoo.tests import HttpCase, tagged

from .common import enter, make_todo, pk_activity_people, pk_activity_shell

SWITCH = 'bemade_portal_kit.enabled'


@tagged('post_install', '-at_install')
class TestPkActivityStandalone(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_activity_people(cls)
        make_todo(cls.env, cls.avery, -1, 'Standalone late one')
        make_todo(cls.env, cls.avery, 0, 'Standalone today one')

    def _switch(self, on):
        self.env['ir.config_parameter'].sudo().set_param(SWITCH, 'True' if on else 'False')

    # UC-SA1
    def test_standalone_switch_off_on(self):
        enter(self, pk_activity_shell(self.env, standalone=True))
        self._switch(False)
        kit = self.env['portal.kit']
        self.assertTrue(kit._pk_activities_on_for(self.avery))
        self.assertTrue(kit._pk_activities_on_for(self.dana))
        self.assertTrue(kit.with_user(self.avery)._pk_activities_active())
        self.assertEqual(kit._pk_app_badge_count(self.avery), 2)
        self.authenticate('pka_avery', 'pka_avery')
        res = self.url_open('/my/app/activities/count')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {'count': 2})
        res = self.url_open('/my/app/activities')
        self.assertEqual(res.status_code, 200)
        self.assertIn('Standalone late one', res.text)

    # UC-SA2
    def test_not_standalone_switch_off_off(self):
        enter(self, pk_activity_shell(self.env))
        self._switch(False)
        kit = self.env['portal.kit']
        self.assertFalse(kit._pk_activities_on_for(self.avery))
        self.assertEqual(kit._pk_app_badge_count(self.avery), 0)
        self.authenticate('pka_avery', 'pka_avery')
        self.assertEqual(self.url_open('/my/app/activities/count').status_code, 404)

    # UC-SA3
    def test_switch_on_unchanged(self):
        kit = self.env['portal.kit']
        for standalone in (False, True):
            with pk_activity_shell(self.env, standalone=standalone):
                self._switch(True)
                self.assertTrue(kit._pk_activities_on_for(self.avery), standalone)
            with pk_activity_shell(self.env, enabled=False, standalone=standalone):
                self._switch(True)
                self.assertFalse(kit._pk_activities_on_for(self.avery), standalone)
                self._switch(False)
                self.assertFalse(kit._pk_activities_on_for(self.avery), standalone)

    # UC-SA4
    def test_no_app_user_off(self):
        enter(self, pk_activity_shell(self.env, standalone=True))
        kit = self.env['portal.kit']
        public = self.env.ref('base.public_user')
        for on in (True, False):
            self._switch(on)
            self.assertFalse(kit._pk_activities_on_for(public), on)
            self.assertFalse(kit._pk_activities_on_for(self.env['res.users']), on)
