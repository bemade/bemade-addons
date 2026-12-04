# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5694 (kit 1.24): an app served without the kit's switch.

Acceptance criteria:

* UC-L1 Switch on: ``_pk_app_live(user)`` is the user's app
  (``_pk_app(user)``), standalone or not.
* UC-L2 Switch off: an app registered ``'standalone': True`` is still the
  user's live app; any other app is not (False).
* UC-L3 The public user and a user without an app role have no live app,
  switch on or off.
* UC-L4 ``_pk_app_live()`` defaults to the current user.
* UC-L5 ``_pk_shell_active`` (the kit's own pages) is unchanged: the
  switch AND an app role, ``standalone`` or not (audit, task 5694).
Synthetic users and apps only.
"""
from odoo.tests import TransactionCase, new_test_user, tagged

from .common import pk_extra_roles, pk_hooks

SWITCH = 'bemade_portal_kit.enabled'
ROLES = {
    'pkl_alone': {'groups': (), 'app': 'pkl_alone'},
    'pkl_plain': {'groups': (), 'app': 'pkl_plain'},
    'pkl_staff': {'groups': (), 'app': False},
}
APPS = {'pkl_alone': {'standalone': True}, 'pkl_plain': {}}
HOLDERS = {
    'pk_l_alone': {'pkl_alone'},
    'pk_l_plain': {'pkl_plain'},
    'pk_l_staff': {'pkl_staff'},
}


def _extra_roles(user):
    return frozenset(HOLDERS.get(user.login, ()))


@tagged('post_install', '-at_install')
class TestPkAppLive(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.alone = new_test_user(cls.env, login='pk_l_alone', groups='base.group_portal')
        cls.plain = new_test_user(cls.env, login='pk_l_plain', groups='base.group_portal')
        cls.staff = new_test_user(cls.env, login='pk_l_staff', groups='base.group_user')
        cls.params = cls.env['ir.config_parameter'].sudo()

    def setUp(self):
        super().setUp()
        for ctx in (pk_hooks(self.env, _pk_roles=lambda _orig: ROLES, _pk_apps=lambda _orig: APPS),
                    pk_extra_roles(self.env, _extra_roles)):
            ctx.__enter__()
            self.addCleanup(ctx.__exit__, None, None, None)
        self.kit = self.env['portal.kit']

    def _switch(self, on):
        self.params.set_param(SWITCH, 'True' if on else 'False')

    # UC-L1
    def test_switch_on(self):
        self._switch(True)
        self.assertEqual(self.kit._pk_app_live(self.alone), 'pkl_alone')
        self.assertEqual(self.kit._pk_app_live(self.plain), 'pkl_plain')

    # UC-L2
    def test_switch_off(self):
        self._switch(False)
        self.assertEqual(self.kit._pk_app_live(self.alone), 'pkl_alone')
        self.assertIs(self.kit._pk_app_live(self.plain), False)

    # UC-L3
    def test_no_app(self):
        public = self.env.ref('base.public_user')
        for on in (True, False):
            self._switch(on)
            self.assertIs(self.kit._pk_app_live(self.staff), False, on)
            self.assertIs(self.kit._pk_app_live(public), False, on)

    # UC-L4
    def test_current_user(self):
        self._switch(False)
        self.assertEqual(self.kit.with_user(self.alone)._pk_app_live(), 'pkl_alone')
        self.assertIs(self.kit.with_user(self.plain)._pk_app_live(), False)

    # UC-L5
    def test_shell_active_unchanged(self):
        self._switch(False)
        self.assertFalse(self.kit._pk_shell_active(self.alone))
        self._switch(True)
        self.assertTrue(self.kit._pk_shell_active(self.alone))
        self.assertTrue(self.kit._pk_shell_active(self.plain))
