# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5588: acting on a to-do from its card.

Acceptance criteria:

* UC-A1 « Done » with a comment: the to-do is done (``action_feedback``),
  the comment is in the done message, a success toast; without a
  comment too.
* UC-A2 « Done » by a non-actor (a consumer domain shows them the to-do)
  is refused (403), the to-do stays.
* UC-A3 « Delete »: the to-do is gone and the next page offers « Undo »;
  the undo puts it back with the same fields (summary, due date, note,
  assignee, record, type, creator) and sends no e-mail; a second undo of
  the same token does nothing.
* UC-A4 A new due date in the past is refused through the save route
  (400); today is accepted.
* UC-A5 Reassign is hidden on the card when the assignable set is only
  me (a portal user's default), shown when it holds someone else.
* UC-A6 Reassigning to someone outside the set is refused (400), inside
  it is saved.
* UC-A7 The assignee and the creator may act (this addon's default);
  through the save route, a portal assignee edits the summary.
Synthetic users only.
"""
import re
from datetime import timedelta

from odoo import fields
from odoo.tests import HttpCase, tagged

from odoo.addons.bemade_portal_kit.tests.common import pk_frontend_langs

from .common import enter, local_today, make_todo, pk_activity_people, pk_activity_shell, post


@tagged('post_install', '-at_install')
class TestPkActivityActions(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env)
        pk_activity_people(cls)

    def setUp(self):
        super().setUp()
        self.todo = make_todo(self.env, self.avery, 2, 'Sign the sheet', note='<p>Blue folder</p>',
                              creator=self.dana)

    def _save(self, activity, field, value, login='pka_avery'):
        activity.invalidate_recordset()
        return post(self, '/my/app/save/mail.activity/%s' % activity.id, login, field=field, value=value,
                    write_date=fields.Datetime.to_string(activity.sudo().write_date))

    def _done_messages(self, partner):
        return self.env['mail.message'].sudo().search([
            ('model', '=', 'res.partner'), ('res_id', '=', partner.id),
            ('mail_activity_type_id', '=', self.env.ref('mail.mail_activity_data_todo').id)])

    # UC-A1
    def test_done_with_and_without_comment(self):
        enter(self, pk_activity_shell(self.env))
        res = post(self, '/my/app/activities/%s/done' % self.todo.id, 'pka_avery', feedback='All signed')
        self.assertEqual(res.status_code, 303, res.text)
        self.assertFalse(self.todo.exists() and self.todo.sudo().active)
        message = self._done_messages(self.avery.partner_id)
        self.assertEqual(len(message), 1)
        self.assertIn('All signed', str(message.body))
        self.assertEqual(message.author_id, self.avery.partner_id)
        other = make_todo(self.env, self.avery, 0, 'Quick one')
        res = post(self, '/my/app/activities/%s/done' % other.id, 'pka_avery')
        self.assertEqual(res.status_code, 303)
        self.assertFalse(other.exists() and other.sudo().active)
        page = self.url_open(res.headers['Location']).text
        self.assertIn('data-pk-notify="To-do done."', page)

    # UC-A2
    def test_done_by_non_actor_refused(self):
        team = (self.avery | self.blake).ids
        with pk_activity_shell(self.env, domain=lambda kit, user: [('user_id', 'in', team)]):
            res = post(self, '/my/app/activities/%s/done' % self.todo.id, 'pka_blake')
        self.assertEqual(res.status_code, 403)
        self.assertTrue(self.todo.exists())
        with pk_activity_shell(self.env):
            res = post(self, '/my/app/activities/%s/done' % self.todo.id, 'pka_blake')
        self.assertEqual(res.status_code, 404, 'outside the domain: not found')

    # UC-A3
    def test_delete_and_undo(self):
        enter(self, pk_activity_shell(self.env))
        before = self.todo.sudo().read(['summary', 'date_deadline', 'note', 'user_id', 'res_model', 'res_id',
                                        'activity_type_id', 'create_uid'])[0]
        mails = self.env['mail.mail'].sudo().search_count([])
        messages = self.env['mail.message'].sudo().search_count([])
        res = post(self, '/my/app/activities/%s/delete' % self.todo.id, 'pka_avery',
                   return_url='/my/app/activities?tab=upcoming')
        self.assertEqual(res.status_code, 303)
        self.assertFalse(self.todo.exists())
        self.assertTrue(res.headers['Location'].endswith('/my/app/activities?tab=upcoming'))
        page = self.url_open(res.headers['Location']).text
        self.assertIn('data-pk-undo="1"', page)
        self.assertIn('To-do deleted.', page)
        match = re.search(r'action="(/my/app/activities/restore/\w+)"', page)
        self.assertTrue(match)
        undo_url = match.group(1)
        res = post(self, undo_url, 'pka_avery')
        self.assertEqual(res.status_code, 303)
        restored = self.env['mail.activity'].sudo().search([('summary', '=', 'Sign the sheet')])
        self.assertEqual(len(restored), 1)
        after = restored.read([k for k in before if k != 'id'])[0]
        for key in before:
            if key != 'id':
                self.assertEqual(after[key], before[key], key)
        self.assertEqual(self.env['mail.mail'].sudo().search_count([]), mails, 'no e-mail on restore')
        self.assertEqual(self.env['mail.message'].sudo().search_count([]), messages)
        post(self, undo_url, 'pka_avery')
        self.assertEqual(self.env['mail.activity'].sudo().search_count([('summary', '=', 'Sign the sheet')]), 1)

    def test_delete_by_non_actor_refused(self):
        team = (self.avery | self.blake).ids
        enter(self, pk_activity_shell(self.env, domain=lambda kit, user: [('user_id', 'in', team)]))
        self.assertEqual(post(self, '/my/app/activities/%s/delete' % self.todo.id, 'pka_blake').status_code, 403)
        self.assertTrue(self.todo.exists())

    # UC-A4
    def test_reschedule_not_in_past(self):
        enter(self, pk_activity_shell(self.env))
        res = self._save(self.todo, 'date_deadline', fields.Date.to_string(local_today() - timedelta(days=1)))
        self.assertEqual(res.status_code, 400, res.text)
        res = self._save(self.todo, 'date_deadline', fields.Date.to_string(local_today()))
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(self.todo.sudo().date_deadline, local_today())

    # UC-A5
    def test_reassign_hidden_when_only_me(self):
        enter(self, pk_activity_shell(self.env))
        self.authenticate('pka_avery', 'pka_avery')
        html = self.url_open('/my/app/activities/%s' % self.todo.id).text
        self.assertNotIn('pk_mail_activity_%s_user_id' % self.todo.id, html)
        enter(self, pk_activity_shell(self.env, assignable=lambda kit, act: self.avery | self.blake))
        html = self.url_open('/my/app/activities/%s' % self.todo.id).text
        self.assertIn('pk_mail_activity_%s_user_id' % self.todo.id, html)
        self.assertIn('Blake Uatperson', html)

    # UC-A6
    def test_reassign_outside_set_refused(self):
        enter(self, pk_activity_shell(self.env))
        res = self._save(self.todo, 'user_id', str(self.blake.id))
        self.assertEqual(res.status_code, 400, res.text)
        self.assertEqual(self.todo.sudo().user_id, self.avery)
        enter(self, pk_activity_shell(self.env, assignable=lambda kit, act: self.avery | self.blake))
        res = self._save(self.todo, 'user_id', str(self.blake.id))
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(self.todo.sudo().user_id, self.blake)

    # UC-A7
    def test_assignee_and_creator_act(self):
        enter(self, pk_activity_shell(self.env))
        kit = self.env['portal.kit']
        self.assertTrue(kit.with_user(self.avery)._pk_activity_can_act(self.todo))
        self.assertFalse(kit.with_user(self.blake)._pk_activity_can_act(self.todo))
        mine = make_todo(self.env, self.blake, 1, 'Made by Avery', creator=self.avery)
        self.assertTrue(kit.with_user(self.avery)._pk_activity_can_act(mine))
        res = self._save(self.todo, 'summary', 'Sign both sheets')
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()['display'], 'Sign both sheets')
        self.assertEqual(self.todo.sudo().summary, 'Sign both sheets')
