# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5587: the consumer's reason when a post is refused.

Acceptance criteria:

* UC-F1 The consumer's ``portal.kit._pk_chat_check_post(channel, parent)``
  raising ``PkChatRefused`` with a message: the kit route answers 422
  ``{error: 'refused', message}`` with that message; nothing is posted.
  The hook gets the channel and the parent message (empty without one);
  the poster is the env's user.
* UC-F2 The hook raising a plain ``AccessError`` (it subclasses
  ``UserError`` and may name models): the route answers 403
  ``{error: 'forbidden'}`` and NOTHING else; the error's text is not in
  the body. Nothing is posted.
* UC-F3 Discuss enforces the same hook: an internal user's ``message_post``
  raises ``PkChatRefused`` (and ``/mail/message/post`` is refused); a
  portal user's ``/mail/message/post`` too. Nothing is posted.
* UC-F4 A closed conversation: 403 ``{error: 'closed', message}`` where
  ``message`` is the channel's closed label (the consumer's, else
  « Ended »).
* UC-F5 Without a refusal (the default hook), posting works as before.
Synthetic users only.
"""
import json

from odoo.exceptions import AccessError
from odoo.tests import HttpCase, tagged
from odoo.tools.misc import mute_logger

from odoo.addons.bemade_portal_kit.tests.common import pk_csrf, pk_frontend_langs
from odoo.addons.bemade_portal_kit_chat.exceptions import PkChatRefused

from .common import enter, pk_chat_people, pk_chat_shell

REASON = 'Posting is paused for this group until Monday.'
SECRET = 'res.partner.secret_field (internal detail)'


@tagged('post_install', '-at_install')
class TestPkChatRefused(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env)
        pk_chat_people(cls)

    def setUp(self):
        super().setUp()
        dana, avery, blake = self.dana.partner_id, self.avery.partner_id, self.blake.partner_id
        self.specs = [{'key': 'rf-1', 'name': 'Paused Group', 'members': {
            dana.id: 'poster', blake.id: 'poster', avery.id: 'reader'}}]
        self.refuse = None  # None, 'refused' or 'access'
        self.seen = []

        def check_post(kit, channel, parent):
            self.seen.append((channel.id, parent.id, kit.env.user.login))
            if self.refuse == 'refused':
                raise PkChatRefused(REASON)
            if self.refuse == 'access':
                raise AccessError(SECRET)

        enter(self, pk_chat_shell(self.env, managed=lambda kit: self.specs, check_post=check_post))
        self.kit = self.env['portal.kit']
        self.kit._pk_chat_sync()
        self.group = self.env['discuss.channel'].search([('pk_managed_key', '=', 'rf-1')])
        self.news = self.group.with_user(self.dana).message_post(
            body='Practice moved', message_type='comment', subtype_xmlid='mail.mt_comment')
        self.seen.clear()

    def _messages(self):
        return self.env['mail.message'].search([('model', '=', 'discuss.channel'), ('res_id', '=', self.group.id)])

    def _kit_post(self, body, parent=None):
        return self.url_open('/my/app/chat/%s/post' % self.group.id, data={
            'csrf_token': pk_csrf(self), 'body': body, 'parent_id': parent.id if parent else ''})

    def _discuss_post(self, body):
        """``/mail/message/post``: its JSON-RPC error (Discuss's dialog)."""
        response = self.url_open('/mail/message/post', data=json.dumps({'jsonrpc': '2.0', 'id': 1, 'params': {
            'thread_model': 'discuss.channel', 'thread_id': self.group.id,
            'post_data': {'body': body, 'message_type': 'comment', 'subtype_xmlid': 'mail.mt_comment'}}}),
            headers={'Content-Type': 'application/json'})
        return response.json().get('error')

    # UC-F1
    def test_refusal_shows_reason(self):
        self.refuse = 'refused'
        before = self._messages()
        self.authenticate('pkc_blake', 'pkc_blake')
        response = self._kit_post('Hello team')
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json(), {'error': 'refused', 'message': REASON})
        self.authenticate('pkc_avery', 'pkc_avery')  # a reader's reply, with its parent
        response = self._kit_post('Thanks', parent=self.news)
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json(), {'error': 'refused', 'message': REASON})
        self.assertEqual(self._messages(), before, 'nothing posted')
        self.assertEqual(self.seen, [(self.group.id, False, 'pkc_blake'),
                                     (self.group.id, self.news.id, 'pkc_avery')])

    # UC-F2
    @mute_logger('odoo.http')
    def test_access_error_stays_generic(self):
        self.refuse = 'access'
        before = self._messages()
        self.authenticate('pkc_blake', 'pkc_blake')
        response = self._kit_post('Hello team')
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json(), {'error': 'forbidden'})
        self.assertNotIn('secret_field', response.text)
        self.assertNotIn('internal detail', response.text)
        self.assertEqual(self._messages(), before, 'nothing posted')

    # UC-F3
    @mute_logger('odoo.http')
    def test_discuss_enforces_hook(self):
        self.refuse = 'refused'
        before = self._messages()
        with self.assertRaisesRegex(PkChatRefused, REASON):
            self.group.with_user(self.dana).message_post(
                body='Staff news', message_type='comment', subtype_xmlid='mail.mt_comment')
        for login in ('pkc_dana', 'pkc_blake'):
            self.authenticate(login, login)
            error = self._discuss_post('Hello?')
            self.assertEqual(error['data']['name'], 'odoo.addons.bemade_portal_kit_chat.exceptions.PkChatRefused')
            self.assertEqual(error['data']['message'], REASON)  # Discuss's dialog shows it
        self.assertEqual(self._messages(), before, 'nothing posted')
        self.assertIn((self.group.id, False, 'pkc_dana'), self.seen)

    # UC-F4
    @mute_logger('odoo.http')
    def test_closed_toasts_label(self):
        self.specs[0]['closed'] = True
        self.kit._pk_chat_sync()
        self.authenticate('pkc_blake', 'pkc_blake')
        response = self._kit_post('Hello?')
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json(), {'error': 'closed', 'message': 'Ended'})
        self.specs[0]['closed_label'] = 'Season over'
        self.kit._pk_chat_sync()
        response = self._kit_post('Hello?')
        self.assertEqual(response.json(), {'error': 'closed', 'message': 'Season over'})

    # UC-F5
    def test_default_posts(self):
        self.authenticate('pkc_blake', 'pkc_blake')
        response = self._kit_post('Hello team')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Hello team', response.json()['message']['body_html'])
        self.assertEqual(self.seen, [(self.group.id, False, 'pkc_blake')])
