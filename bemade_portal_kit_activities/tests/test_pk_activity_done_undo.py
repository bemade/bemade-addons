# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5698: « Done » offers « Undo », like « Delete ».

Acceptance criteria:

* UC-U1 « Done » answers a toast « To-do done. » with « Undo » (« Annuler »
  in French): the hidden undo form posts to
  ``/my/app/activities/restore/<token>``.
* UC-U2 The undo puts the to-do back exactly as it was: open (active, no
  done date, no feedback), the same summary, due date, note, assignee,
  type, linked record and creator, the same id, and its attachments back
  on it.
* UC-U3 The undo removes the « done » message Odoo posted on the record:
  the chatter holds no done entry for a to-do that is open again.
* UC-U4 The token is single-use: a second undo with it changes nothing.
* UC-U5 Only someone who may act on it (``_pk_activity_can_act``) undoes
  it: another user with the token (session) is refused; the to-do stays
  done.
* UC-U6 The token is time-limited: past ``UNDO_TTL`` the undo does
  nothing (the delete's undo too).
Synthetic users only.
"""
import re
import time
from unittest.mock import patch

from odoo.tests import HttpCase, tagged

from odoo.addons.bemade_portal_kit.tests.common import pk_frontend_langs

from ..controllers import activities as ctrl
from .common import enter, make_todo, pk_activity_people, pk_activity_shell, post

FIELDS = ['summary', 'date_deadline', 'note', 'user_id', 'res_model', 'res_id', 'activity_type_id', 'create_uid',
          'active', 'date_done', 'feedback']


@tagged('post_install', '-at_install')
class TestPkActivityDoneUndo(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env, 'en_US', ('fr_FR',))
        pk_activity_people(cls)
        cls.household = cls.env['res.partner'].create({'name': 'Synthetic Household Undo'})

    def setUp(self):
        super().setUp()
        self.todo = make_todo(self.env, self.avery, 2, 'Sign the sheet', note='<p>Blue folder</p>',
                              creator=self.dana, record=self.household)
        self.attachment = self.env['ir.attachment'].sudo().create({
            'name': 'synthetic.txt', 'raw': b'synthetic', 'res_model': 'mail.activity', 'res_id': self.todo.id})
        self.todo.sudo().attachment_ids = self.attachment

    def _done_messages(self):
        return self.env['mail.message'].sudo().search([
            ('model', '=', 'res.partner'), ('res_id', '=', self.household.id),
            ('mail_activity_type_id', '=', self.env.ref('mail.mail_activity_data_todo').id)])

    def _done(self, login='pka_avery', **data):
        res = post(self, '/my/app/activities/%s/done' % self.todo.id, login,
                   return_url='/my/app/activities?tab=upcoming', **data)
        self.assertEqual(res.status_code, 303, res.text)
        page = self.url_open(res.headers['Location']).text
        match = re.search(r'action="([^"]*/my/app/activities/restore/\w+)"', page)
        return page, match and match.group(1)

    def _snapshot(self):
        self.todo.invalidate_recordset()
        return self.todo.sudo().with_context(active_test=False).read(FIELDS)[0]

    # UC-U1
    def test_done_offers_undo(self):
        enter(self, pk_activity_shell(self.env))
        page, undo_url = self._done(feedback='All signed')
        self.assertIn('data-pk-notify="To-do done."', page)
        self.assertIn('data-pk-undo="1"', page)
        self.assertIn('data-pk-toast-action="Undo"', page)
        self.assertTrue(undo_url)

    def test_done_offers_undo_french(self):
        enter(self, pk_activity_shell(self.env))
        self.env['ir.module.module']._load_module_terms(
            ['bemade_portal_kit', 'bemade_portal_kit_activities'], ['fr_FR'], overwrite=True)
        self.avery.lang = 'fr_FR'
        self.authenticate('pka_avery', 'pka_avery')
        self.url_open('/fr/my/app/more')
        page, undo_url = self._done()
        self.assertIn('data-pk-toast-action="Annuler"', page)
        self.assertTrue(undo_url)
        # With ``website``, the action carries the language prefix: it still undoes.
        post(self, undo_url, 'pka_avery')
        self.assertTrue(self.todo.sudo().active)

    # UC-U2, UC-U3
    def test_undo_restores_everything(self):
        enter(self, pk_activity_shell(self.env))
        before = self._snapshot()
        self.assertTrue(before['active'])
        page, undo_url = self._done(feedback='All signed')
        self.assertFalse(self.todo.sudo().active)
        self.assertEqual(len(self._done_messages()), 1)
        self.assertEqual(self.attachment.res_model, 'mail.message', "Odoo moved it to the done message")
        res = post(self, undo_url, 'pka_avery')
        self.assertEqual(res.status_code, 303, res.text)
        after = self._snapshot()
        for key in FIELDS:
            self.assertEqual(after[key], before[key], key)
        self.assertFalse(self._done_messages(), 'the done message is gone')
        self.attachment.invalidate_recordset()
        self.assertTrue(self.attachment.exists(), 'the attachment survives the message')
        self.assertEqual((self.attachment.res_model, self.attachment.res_id), ('mail.activity', self.todo.id))
        self.assertEqual(self.todo.sudo().attachment_ids, self.attachment)
        self.assertIn(self.todo, self.env['portal.kit'].with_user(self.avery).pk_activity_get(self.todo.id))
        page = self.url_open(res.headers['Location']).text
        self.assertIn('To-do restored.', page)

    # UC-U4
    def test_token_single_use(self):
        enter(self, pk_activity_shell(self.env))
        _page, undo_url = self._done()
        post(self, undo_url, 'pka_avery')
        self.assertTrue(self.todo.sudo().active)
        # Done again (a new token); the old one must not undo it.
        self._done()
        self.assertFalse(self.todo.sudo().active)
        post(self, undo_url, 'pka_avery')
        self.assertFalse(self.todo.sudo().active, 'a used token does nothing')
        self.assertEqual(len(self._done_messages()), 1)

    # UC-U5
    def test_non_actor_cannot_undo(self):
        enter(self, pk_activity_shell(self.env))
        _page, undo_url = self._done()
        # The same session, now someone who may not act on it.
        with patch.object(type(self.env['portal.kit']), '_pk_activity_can_act', lambda kit, activity: False):
            res = post(self, undo_url, 'pka_avery')
        self.assertIn(res.status_code, (303, 403))
        self.assertFalse(self.todo.sudo().active)
        self.assertEqual(len(self._done_messages()), 1)
        # Another user's session never holds the token.
        res = post(self, undo_url, 'pka_blake')
        self.assertFalse(self.todo.sudo().active)
        self.assertEqual(len(self._done_messages()), 1)

    # UC-U6
    def test_token_expires(self):
        enter(self, pk_activity_shell(self.env))
        _page, undo_url = self._done()
        later = time.time() + ctrl.UNDO_TTL + 60
        with patch.object(ctrl.time, 'time', return_value=later):
            post(self, undo_url, 'pka_avery')
        self.assertFalse(self.todo.sudo().active)
        other = make_todo(self.env, self.avery, 1, 'Delete me')
        res = post(self, '/my/app/activities/%s/delete' % other.id, 'pka_avery')
        page = self.url_open(res.headers['Location']).text
        undo_url = re.search(r'action="([^"]*/my/app/activities/restore/\w+)"', page).group(1)
        with patch.object(ctrl.time, 'time', return_value=later):
            post(self, undo_url, 'pka_avery')
        self.assertFalse(self.env['mail.activity'].sudo().search_count([('summary', '=', 'Delete me')]))
