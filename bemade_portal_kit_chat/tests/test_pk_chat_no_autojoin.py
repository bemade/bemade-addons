# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5591: a managed group (or a sub-channel of one) is never joined
from Discuss. Odoo 19.0 commit 243f5a4cb4 (« ensure authors are added as
channel members when posting ») makes ``/mail/message/post`` call
``_find_or_create_member_for_self`` before every post in a non-chat
channel; on a managed channel the sync (``portal.kit._pk_chat_sync``) is
the only owner of the memberships.

Only an administrator reaches a group channel they are not a member of
(Odoo's channel rule), so the « staff » non-member is a synthetic system
user (Erin).

Acceptance criteria:

* UC-J1 A non-member calling ``_find_or_create_member_for_self()`` on a
  managed channel gets an empty member; the members are unchanged and no
  notification message is posted in the channel.
* UC-J2 A synced member gets their own member back; nothing is created.
* UC-J3 A non-member posting through ``/mail/message/post`` in a managed
  channel: the post exists, the members are unchanged, no « joined »
  notification.
* UC-J4 ``/discuss/channel/join`` on a managed channel creates no member.
* UC-J5 (control) An unmanaged group keeps Odoo's behaviour: the method
  creates the member, and on a core with 243f5a4cb4 posting through
  ``/mail/message/post`` joins the author. That last assertion is SKIPPED
  on an older core (detected by looking for ``_find_or_create_member_for_self``
  in ``mail/controllers/thread.py``).
* UC-J6 A sub-channel of a managed group follows the same rule, for a
  non-member and for a synced member of the parent alike.
* UC-J7 A consumer ``_pk_chat_check_post`` counting ``channel_member_ids``
  sees only the synced members when staff post from Discuss.
Synthetic users only.
"""
import inspect

from odoo.tests import HttpCase, new_test_user, tagged

from odoo.addons.bemade_portal_kit.tests.common import pk_frontend_langs
from odoo.addons.mail.controllers import thread as mail_thread_controller

from .common import enter, pk_chat_people, pk_chat_shell


def core_post_joins_author():
    """Does this Odoo core's ``/mail/message/post`` join the author
    (243f5a4cb4)?"""
    return '_find_or_create_member_for_self' in inspect.getsource(mail_thread_controller)


@tagged('post_install', '-at_install')
class TestPkChatNoAutojoin(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env)
        pk_chat_people(cls)
        cls.erin = new_test_user(cls.env, login='pkc_erin', name='Erin Adminperson',
                                 groups='base.group_user,base.group_system', lang='en_US',
                                 email='pkc_erin@example.com', tz='America/Toronto')

    def setUp(self):
        super().setUp()
        dana, avery, blake = self.dana.partner_id, self.avery.partner_id, self.blake.partner_id
        self.specs = [{'key': 'nj-team', 'name': 'Synthetic Team', 'members': {
            dana.id: 'poster', blake.id: 'poster', avery.id: 'reader'}}]
        self.seen_members = []

        def check_post(kit, channel, parent):
            self.seen_members.append(channel.sudo().channel_member_ids.partner_id)

        enter(self, pk_chat_shell(self.env, managed=lambda kit: self.specs, check_post=check_post))
        self.env['portal.kit']._pk_chat_sync()
        self.group = self.env['discuss.channel'].search([('pk_managed_key', '=', 'nj-team')])
        self.synced = self.group.channel_member_ids
        self.news = self.group.with_user(self.dana).sudo().message_post(
            body='Synthetic news', message_type='comment', subtype_xmlid='mail.mt_comment')

    def _messages(self, channel, message_type=None):
        domain = [('model', '=', 'discuss.channel'), ('res_id', '=', channel.id)]
        if message_type:
            domain.append(('message_type', '=', message_type))
        return self.env['mail.message'].sudo().search(domain)

    def _discuss_post(self, channel, body):
        return self.make_jsonrpc_request('/mail/message/post', {
            'thread_model': 'discuss.channel', 'thread_id': channel.id,
            'post_data': {'body': body, 'message_type': 'comment', 'subtype_xmlid': 'mail.mt_comment'}})

    def _unmanaged_group(self):
        group = self.env['discuss.channel'].create({'name': 'Plain Group', 'channel_type': 'group'})
        group._add_members(partners=self.dana.partner_id, post_joined_message=False)
        return group

    def _sub_channel(self):
        return self.group.with_user(self.dana)._create_sub_channel(from_message_id=self.news.id)

    # UC-J1
    def test_non_member_gets_nothing(self):
        notices = self._messages(self.group, 'notification')
        member = self.group.with_user(self.erin)._find_or_create_member_for_self()
        self.assertFalse(member)
        self.assertEqual(self.group.channel_member_ids, self.synced)
        self.assertEqual(self._messages(self.group, 'notification'), notices, 'no « joined » notice')

    # UC-J2
    def test_member_gets_own_member(self):
        member = self.group.with_user(self.dana)._find_or_create_member_for_self()
        self.assertEqual(member.sudo().partner_id, self.dana.partner_id)
        self.assertIn(member.sudo(), self.synced)
        self.assertEqual(self.group.channel_member_ids, self.synced)

    # UC-J3
    def test_discuss_post_does_not_join(self):
        notices = self._messages(self.group, 'notification')
        self.authenticate('pkc_erin', 'pkc_erin')
        result = self._discuss_post(self.group, 'Staff note from Discuss')
        message = self.env['mail.message'].browse(result['message_id'])
        self.assertEqual(message.res_id, self.group.id)
        self.assertEqual(message.author_id, self.erin.partner_id)
        self.assertEqual(self.group.channel_member_ids, self.synced)
        self.assertEqual(self._messages(self.group, 'notification'), notices, 'no « joined » notice')

    # UC-J4
    def test_discuss_join_creates_nothing(self):
        self.authenticate('pkc_erin', 'pkc_erin')
        self.make_jsonrpc_request('/discuss/channel/join', {'channel_id': self.group.id})
        self.assertEqual(self.group.channel_member_ids, self.synced)

    # UC-J5
    def test_unmanaged_keeps_core_behaviour(self):
        group = self._unmanaged_group()
        member = group.with_user(self.erin)._find_or_create_member_for_self()
        self.assertEqual(member.sudo().partner_id, self.erin.partner_id)
        if not core_post_joins_author():
            self.skipTest("this Odoo core's /mail/message/post does not join the author (before 243f5a4cb4)")
        other = self._unmanaged_group()
        self.authenticate('pkc_erin', 'pkc_erin')
        self._discuss_post(other, 'Staff note in a plain group')
        self.assertIn(self.erin.partner_id, other.channel_member_ids.partner_id)

    # UC-J6
    def test_sub_channel_of_managed(self):
        sub = self._sub_channel()
        members = sub.sudo().channel_member_ids
        self.assertFalse(sub.with_user(self.erin)._find_or_create_member_for_self())
        self.assertFalse(sub.with_user(self.blake)._find_or_create_member_for_self(),
                         'a synced member of the parent does not join the sub-channel either')
        self.authenticate('pkc_erin', 'pkc_erin')
        result = self._discuss_post(sub, 'Staff reply in the thread')
        self.assertTrue(result['message_id'])
        self.assertEqual(sub.sudo().channel_member_ids, members)

    # UC-J7
    def test_consumer_hook_sees_synced_members(self):
        self.seen_members.clear()
        self.authenticate('pkc_erin', 'pkc_erin')
        self._discuss_post(self.group, 'Staff note seen by the hook')
        self.assertTrue(self.seen_members, 'the consumer hook ran')
        for partners in self.seen_members:
            self.assertEqual(partners, self.synced.partner_id)
