# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5588: browser tours of the to-dos (static/tests/tours/), at a phone
(390 px) and a laptop (1280 px) width.

Acceptance criteria:

* UC-T1 « More » › « To-dos » (its badge shows overdue + today), the
  list's tabs; open a card; « Done » with a comment: the to-do is done,
  the comment in its done message.
* UC-T2 « New to-do » from the list: the form, saved; its card opens.
* UC-T3 On a card: the pencil, the trash, confirm; the list's toast
  « Undo » puts it back.
* UC-T4 (task 5698) On a card: « Done », confirm; the list's toast
  « Undo » puts it back open, without its done message.
Synthetic users only.
"""
from odoo.tests import HttpCase, tagged

from odoo.addons.bemade_portal_kit.tests.common import pk_frontend_langs

from .common import enter, make_todo, pk_activity_people, pk_activity_shell


class PkActivityTours:
    allow_inherited_tests_method = True

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env)
        pk_activity_people(cls)

    def setUp(self):
        super().setUp()
        enter(self, pk_activity_shell(self.env))
        self.late = make_todo(self.env, self.avery, -1, 'Tour late form', creator=self.dana)
        self.today = make_todo(self.env, self.avery, 0, 'Tour call today', creator=self.dana)
        self.later = make_todo(self.env, self.avery, 3, 'Tour later visit', creator=self.dana)

    # UC-T1
    def test_done_with_comment(self):
        self.start_tour('/my/app/more', 'pk_activity_done_comment', login='pka_avery')
        self.assertFalse(self.today.exists() and self.today.sudo().active)
        done = self.env['mail.message'].sudo().search([
            ('model', '=', 'res.partner'), ('res_id', '=', self.avery.partner_id.id),
            ('body', 'ilike', 'Called them back')])
        self.assertEqual(len(done), 1)

    # UC-T2
    def test_create(self):
        self.start_tour('/my/app/activities', 'pk_activity_create', login='pka_avery')
        todo = self.env['mail.activity'].sudo().search([('summary', '=', 'Tour new to-do')])
        self.assertEqual(todo.user_id, self.avery)
        self.assertEqual(todo.res_id, self.avery.partner_id.id)

    # UC-T3
    def test_delete_undo(self):
        self.start_tour('/my/app/activities/%s' % self.later.id, 'pk_activity_delete_undo', login='pka_avery')
        self.assertEqual(self.env['mail.activity'].sudo().search_count([('summary', '=', 'Tour later visit')]), 1)

    # UC-T4
    def test_done_undo(self):
        self.start_tour('/my/app/activities/%s' % self.later.id, 'pk_activity_done_undo', login='pka_avery')
        self.assertTrue(self.later.sudo().active)
        self.assertFalse(self.later.sudo().date_done)
        self.assertFalse(self.env['mail.message'].sudo().search([
            ('model', '=', 'res.partner'), ('res_id', '=', self.avery.partner_id.id),
            ('mail_activity_type_id', '=', self.env.ref('mail.mail_activity_data_todo').id)]))


@tagged('post_install', '-at_install')
class TestPkActivityToursPhone(PkActivityTours, HttpCase):
    browser_size = '390x844'
    touch_enabled = True


@tagged('post_install', '-at_install')
class TestPkActivityToursLaptop(PkActivityTours, HttpCase):
    browser_size = '1280x800'
