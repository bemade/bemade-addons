# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5588: the to-dos never widen anyone's access.

Acceptance criteria:

* UC-X1 This addon grants no access right and no record rule on
  ``mail.activity`` (nor on any model); a portal user still cannot read a
  to-do through the ORM, even their own.
* UC-X2 A share user's assignable set is themself only; an internal
  user's is the kit's (internal users and themself).
* UC-X3 The list and the count take no domain from the request: query
  parameters naming another user's to-do or user show nothing of theirs.
* UC-X4 A share user's ``_pk_activity_can_act`` is False for a to-do they
  neither hold nor created, whatever the ORM would say.
Synthetic users only.
"""
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, tagged

from .common import enter, make_todo, pk_activity_people, pk_activity_shell

MODULE = 'bemade_portal_kit_activities'


@tagged('post_install', '-at_install')
class TestPkActivityNoLeak(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_activity_people(cls)
        cls.mine = make_todo(cls.env, cls.avery, 0, 'Avery own')
        cls.secret = make_todo(cls.env, cls.blake, 0, 'Blake secret plan')

    # UC-X1
    def test_no_acl_no_rule(self):
        data = self.env['ir.model.data'].sudo().search([
            ('module', '=', MODULE), ('model', 'in', ('ir.model.access', 'ir.rule'))])
        self.assertFalse(data)
        portal = self.env.ref('base.group_portal')
        model = self.env['ir.model']._get('mail.activity')
        self.assertFalse(self.env['ir.model.access'].sudo().search([
            ('model_id', '=', model.id), ('group_id', '=', portal.id)]))
        with self.assertRaises(AccessError):
            self.mine.with_user(self.avery).read(['summary'])

    # UC-X2
    def test_assignable_sets(self):
        enter(self, pk_activity_shell(self.env))
        kit = self.env['portal.kit']
        self.assertEqual(kit.with_user(self.avery)._pk_activity_assignable_users(self.mine), self.avery)
        staff = kit.with_user(self.dana)._pk_activity_assignable_users(self.mine)
        self.assertIn(self.dana, staff)
        self.assertNotIn(self.avery, staff)
        self.assertIn(self.env.ref('base.user_admin'), staff)

    # UC-X3
    def test_request_cannot_widen(self):
        enter(self, pk_activity_shell(self.env))
        self.authenticate('pka_avery', 'pka_avery')
        for query in ('?user_id=%s' % self.blake.id, '?domain=[]', '?id=%s' % self.secret.id,
                      '?tab=all&res_id=%s' % self.blake.partner_id.id):
            with self.subTest(query=query):
                res = self.url_open('/my/app/activities' + query)
                self.assertEqual(res.status_code, 200)
                self.assertNotIn('Blake secret plan', res.text)
                self.assertIn('Avery own', res.text)
        self.assertEqual(self.url_open('/my/app/activities/count?user_id=%s' % self.blake.id).json(), {'count': 1})

    # UC-X4
    def test_can_act_share(self):
        enter(self, pk_activity_shell(self.env))
        kit = self.env['portal.kit'].with_user(self.avery)
        self.assertFalse(kit._pk_activity_can_act(self.secret))
        self.assertTrue(kit._pk_activity_can_act(self.mine))
