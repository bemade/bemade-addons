# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1839 (fitcrew): new-message alerts in the app, the server's side.

The bubble (pk_chat_bubble.js) chimes and toasts « New message from X »
when the unread count rises; these routes give it what it needs.

Acceptance criteria:

* UC-A1 ``res.users.pk_chat_sound`` (« New message sound ») is on for a new
  user.
* UC-A2 A portal user turns it off and on for THEMSELF through the kit's
  ``POST /my/app/pref`` (``pk_chat_sound`` = '1' / '0', JSON answer:
  ``portal.kit._pk_pref_fields()`` lists it); another user's id is refused
  and nothing is written.
* UC-A3 ``GET /my/app/chat/unread`` answers ``latest``: the newest unread
  message written by someone else, ``{channel_id, message_id,
  author_name, title, kind}``; ``null`` when nothing is unread.
* UC-A4 The user's own message is never ``latest`` (a direct chat where
  only they wrote: ``latest`` is null).
* UC-A5 A reader of a managed group sees another reader's message as the
  alias (« A member »), never the name, in ``latest``.
* UC-A6 The bubble carries the user's choice (``data-pk-chat-sound`` '1' /
  '0') and the switch (« New message sound ») in its menu, checked or not.
Synthetic users only.
"""
from lxml import html

from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

from odoo.addons.bemade_portal_kit.tests.common import pk_csrf, pk_frontend_langs

from .common import enter, everyone, pk_chat_people, pk_chat_shell


def _post(channel, user, body, parent=None):
    return channel.with_user(user).sudo().message_post(
        body=body, message_type='comment', subtype_xmlid='mail.mt_comment',
        parent_id=parent.id if parent else False)


@tagged('post_install', '-at_install')
class TestPkChatSoundPref(TransactionCase):

    # UC-A2 (the kit's save path accepts the field)
    def test_pref_fields_list_the_sound(self):
        self.assertEqual(self.env['portal.kit']._pk_pref_fields().get('pk_chat_sound'), ('1', '0'))


@tagged('post_install', '-at_install')
class TestPkChatAlerts(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env)
        pk_chat_people(cls)

    def setUp(self):
        super().setUp()
        self.specs = [{'key': 'alerts-1', 'name': 'Team Alerts parents', 'members': {
            self.dana.partner_id.id: 'poster', self.avery.partner_id.id: 'reader',
            self.blake.partner_id.id: 'reader'}}]
        enter(self, pk_chat_shell(self.env, contacts=everyone, managed=lambda kit: self.specs))

    def _unread(self, login):
        self.authenticate(login, login)
        response = self.url_open('/my/app/chat/unread')
        self.assertEqual(response.status_code, 200)
        return response.json()

    # UC-A1
    def test_sound_on_by_default(self):
        user = new_test_user(self.env, login='pkc_alerts_new', groups='base.group_portal')
        self.assertTrue(user.pk_chat_sound)
        self.assertTrue(self.avery.pk_chat_sound)

    # UC-A2
    def test_user_turns_own_sound_off_and_on(self):
        self.authenticate('pkc_avery', 'pkc_avery')
        csrf = pk_csrf(self)
        response = self.url_open('/my/app/pref', data={'csrf_token': csrf, 'pk_chat_sound': '0'},
                                 headers={'Accept': 'application/json'})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.avery.pk_chat_sound)
        self.url_open('/my/app/pref', data={'csrf_token': csrf, 'pk_chat_sound': '1'},
                      headers={'Accept': 'application/json'})
        self.assertTrue(self.avery.pk_chat_sound)
        refused = self.url_open('/my/app/pref', data={
            'csrf_token': csrf, 'pk_chat_sound': '0', 'user_id': self.blake.id},
            headers={'Accept': 'application/json'})
        self.assertEqual(refused.status_code, 403)
        self.assertTrue(self.blake.pk_chat_sound)
        self.assertTrue(self.avery.pk_chat_sound)

    # UC-A3
    def test_latest_unread_from_someone_else(self):
        self.assertIsNone(self._unread('pkc_avery')['latest'])
        chat = self.env['portal.kit'].with_user(self.avery).pk_chat_start(self.blake.partner_id.id)
        _post(chat, self.blake, 'First hello')
        second = _post(chat, self.blake, 'Second hello')
        data = self._unread('pkc_avery')
        self.assertEqual(data['count'], 2)
        self.assertEqual(data['latest'], {
            'channel_id': chat.id, 'message_id': second.id, 'author_name': 'Blake Testperson',
            'title': 'Blake Testperson', 'kind': 'direct'})

    # UC-A4
    def test_own_message_is_never_latest(self):
        chat = self.env['portal.kit'].with_user(self.avery).pk_chat_start(self.blake.partner_id.id)
        _post(chat, self.avery, 'Only me so far')
        data = self._unread('pkc_avery')
        self.assertEqual(data['count'], 0)
        self.assertIsNone(data['latest'])
        # Blake, for whom it is unread, gets it.
        self.assertEqual(self._unread('pkc_blake')['latest']['author_name'], 'Avery Testperson')

    # UC-A5
    def test_reader_sees_alias(self):
        self.env['portal.kit']._pk_chat_sync()
        group = self.env['discuss.channel'].search([('pk_managed_key', '=', 'alerts-1')])
        news = _post(group, self.dana, 'Practice moved')
        data = self._unread('pkc_avery')
        self.assertEqual(data['latest']['author_name'], 'Dana Staffperson')
        self.assertEqual(data['latest']['kind'], 'group')
        self.assertEqual(data['latest']['title'], 'Team Alerts parents')
        reply = _post(group, self.blake, 'Thanks', parent=news)
        data = self._unread('pkc_avery')
        self.assertEqual(data['latest']['message_id'], reply.id)
        self.assertEqual(data['latest']['author_name'], 'A member')
        self.assertNotIn('Blake', str(data))

    # UC-A6
    def test_bubble_carries_the_choice_and_switch(self):
        self.authenticate('pkc_avery', 'pkc_avery')
        tree = html.fromstring(self.url_open('/my/app/more').content)
        [bubble] = tree.xpath('//*[@data-pk-chat-bubble]')
        self.assertEqual(bubble.get('data-pk-chat-sound'), '1')
        [switch] = bubble.xpath('.//input[@data-pk-chat-sound-switch]')
        self.assertIsNotNone(switch.get('checked'))
        self.assertIn('New message sound', bubble.text_content())
        self.assertTrue(bubble.get('data-pk-chat-new-from'))
        self.avery.pk_chat_sound = False
        tree = html.fromstring(self.url_open('/my/app/more').content)
        [bubble] = tree.xpath('//*[@data-pk-chat-bubble]')
        self.assertEqual(bubble.get('data-pk-chat-sound'), '0')
        [switch] = bubble.xpath('.//input[@data-pk-chat-sound-switch]')
        self.assertIsNone(switch.get('checked'))
