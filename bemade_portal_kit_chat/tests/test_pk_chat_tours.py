# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5516: browser tours of the portal chat (static/tests/tours/).

Acceptance criteria:

* UC-T1 A portal user opens the bubble, starts a chat with a contact (the
  kit's picker) and sends; the internal user sees the message in their
  Discuss chat (server-side assert).
* UC-T2 A portal reader of an announcement group has no composer and no
  member list; « Reply » on the announcement sends a reply that shows its
  quote; the poster sees the reply in Discuss.
* UC-T3 The open window follows the user to the next page.
* UC-T4 (task 5566) A closed group, for a portal reader and a poster:
  under « Ended conversations » with its chip, the history reads, no
  composer, no « Reply ».
* UC-T5 (task 5566) The same group in the internal user's Discuss: its
  chip, no composer; reopened: the composer is back, no chip.
* UC-T6 (task 5520) A reader's open group updates live (the bus's
  ``pk_chat.ping``, then the kit routes): the coach's new announcement and
  another reader's reply show without a reload, the reply as « A member ».
* UC-T7 (task 5606) B's page is open, its bus connected, when A starts a
  NEW chat with B (the kit's start) and writes: B's badge and the chat in
  the open list arrive without a reload; once B opens it, A's next message
  arrives live in B's window (B is subscribed to the new channel). A's own
  side (the starter re-subscribes) is covered by the hoot tests and the
  two-browser UAT.
* UC-T8 (task 5589) Chat on (the bus's live connection keeps the pages out
  of the back/forward cache): « More » → « Settings », a save there (the
  « Done » buttons switch, a shell POST), « back »: Settings as first drawn
  reloads and shows the save, the nav stack steps back (not reset); its
  back arrow → « More » reloads too and shows the save. A page restored
  from the back/forward cache fails the tour (not the path under test).
* UC-T9 (task 1839, fitcrew) Avery's page is open, its bus connected and
  its first count read, when Dana writes in their chat: the toast « New
  message from Dana Staffperson » shows, its button opens the conversation
  in the window; the menu's « New message sound » switch turns the chime
  off for Avery (saved on the user).
Synthetic users only.
"""
from unittest.mock import patch

from odoo.http import request
from odoo.tests import HttpCase, tagged

from odoo.addons.bemade_portal_kit.tests.common import pk_frontend_langs

from .common import enter, everyone, pk_chat_people, pk_chat_shell


@tagged('post_install', '-at_install')
class TestPkChatTours(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env)
        pk_chat_people(cls)

    def setUp(self):
        super().setUp()
        self.specs = [{'key': 'tour-1', 'name': 'Team Tour parents', 'members': {
            self.dana.partner_id.id: 'poster', self.avery.partner_id.id: 'reader',
            self.blake.partner_id.id: 'reader'}}]
        enter(self, pk_chat_shell(
            self.env, managed=lambda kit: self.specs,
            contacts=lambda kit, user: kit.env['res.partner'].sudo().search(
                [('user_ids.login', 'in', ('pkc_dana', 'pkc_blake'))]) - user.partner_id))

    # UC-T1
    def test_start_and_send(self):
        self.start_tour('/my/app/more', 'pk_chat_start_and_send', login='pkc_avery')
        chat = self.env['discuss.channel'].with_user(self.dana).search(
            [('channel_type', '=', 'chat'), ('is_member', '=', True)])
        chat = chat.filtered(lambda c: self.avery.partner_id in c.sudo().channel_member_ids.partner_id)
        self.assertEqual(len(chat), 1)
        bodies = [str(b) for b in chat.with_user(self.dana).message_ids.mapped('body')]
        self.assertTrue(any('Hello from the tour' in b for b in bodies), bodies)

    # UC-T2
    def test_reply_to_announcement(self):
        self.env['portal.kit']._pk_chat_sync()
        group = self.env['discuss.channel'].search([('pk_managed_key', '=', 'tour-1')])
        news = group.with_user(self.dana).message_post(body='Practice moved to 6 pm', message_type='comment',
                                                       subtype_xmlid='mail.mt_comment')
        self.start_tour('/my/app/more', 'pk_chat_reply_announcement', login='pkc_avery')
        reply = group.with_user(self.dana).message_ids.filtered(lambda m: m.parent_id == news)
        self.assertEqual(reply.author_id, self.avery.partner_id)

    # UC-T3
    def test_window_follows(self):
        channel = self.env['portal.kit'].with_user(self.avery).pk_chat_start(self.dana.partner_id.id)
        channel.with_user(self.dana).message_post(body='Hello again', message_type='comment',
                                                  subtype_xmlid='mail.mt_comment')
        self.start_tour('/my/app/more', 'pk_chat_window_follows', login='pkc_avery')

    def _closed_group(self):
        self.specs.append({'key': 'tour-closed', 'name': 'Team Ended parents', 'closed': False, 'members': {
            self.dana.partner_id.id: 'poster', self.avery.partner_id.id: 'reader',
            self.blake.partner_id.id: 'poster'}})
        kit = self.env['portal.kit']
        kit._pk_chat_sync()
        group = self.env['discuss.channel'].search([('pk_managed_key', '=', 'tour-closed')])
        group.with_user(self.dana).message_post(body='Last practice of the season', message_type='comment',
                                                subtype_xmlid='mail.mt_comment')
        self.specs[-1]['closed'] = True
        kit._pk_chat_sync()
        return group

    # UC-T4
    def test_closed_group_portal(self):
        group = self._closed_group()
        before = group.message_ids
        for login in ('pkc_avery', 'pkc_blake'):
            self.start_tour('/my/app/more', 'pk_chat_closed_portal', login=login)
        self.assertEqual(group.message_ids, before)

    # UC-T5
    def test_closed_group_discuss(self):
        group = self._closed_group()
        url = '/odoo/discuss?active_id=discuss.channel_%s' % group.id
        self.start_tour(url, 'pk_chat_closed_discuss', login='pkc_dana')
        self.specs[-1]['closed'] = False
        self.env['portal.kit']._pk_chat_sync()
        self.start_tour(url, 'pk_chat_reopened_discuss', login='pkc_dana')

    # UC-T6
    def test_reader_live_update(self):
        self.env['portal.kit']._pk_chat_sync()
        group = self.env['discuss.channel'].search([('pk_managed_key', '=', 'tour-1')])
        news = group.with_user(self.dana).message_post(body='Practice moved to 6 pm', message_type='comment',
                                                       subtype_xmlid='mail.mt_comment')
        member_cls = type(self.env['discuss.channel.member'])
        original = member_cls._mark_as_read
        done = []

        def mark_as_read(member, last_message_id):
            res = original(member, last_message_id)
            # The reader's open thread is on screen (it marks it read): the
            # coach posts and another reader replies, in another « session ».
            # Posted through the request's env, never the test's own cursor:
            # that cursor's now() is the class transaction's start, so its
            # bus.bus rows carry an old create_date and the websocket's first
            # poll (last=0: create_date within bus TIMEOUT, 50 s) skips them
            # once the class has run longer than that (CI, 2026-12-22).
            if member.partner_id == self.avery.partner_id and not done:
                done.append(True)
                live = group.with_env(member.env)
                live.with_user(self.dana).message_post(
                    body='Live announcement from the coach', message_type='comment',
                    subtype_xmlid='mail.mt_comment')
                live.with_user(self.blake).sudo().message_post(
                    body='Live reply from a reader', message_type='comment', subtype_xmlid='mail.mt_comment',
                    parent_id=news.id)
            return res

        with patch.object(member_cls, '_mark_as_read', mark_as_read):
            self.start_tour('/my/app/more', 'pk_chat_reader_live', login='pkc_avery')
        self.assertTrue(done)

    # UC-T7
    def test_live_join(self):
        enter(self, pk_chat_shell(self.env, managed=lambda kit: self.specs, contacts=everyone))
        websocket_cls = type(self.env['ir.websocket'])
        member_cls = type(self.env['discuss.channel.member'])
        original_after = websocket_cls._after_subscribe_data
        original_read = member_cls._mark_as_read
        state = {}

        def after_subscribe(websocket, data):
            res = original_after(websocket, data)
            # B's (Avery's) page subscribed: its channel list is built; now
            # A (Blake) starts a NEW chat with B and writes.
            if websocket.env.user == self.avery and 'chat' not in state:
                kit = websocket.env['portal.kit'].with_user(self.blake)
                chat = kit.pk_chat_start(self.avery.partner_id.id)
                chat.with_user(self.blake).sudo().message_post(
                    body='Live hello from Blake', message_type='comment', subtype_xmlid='mail.mt_comment')
                state['chat'] = chat.id
            return res

        def mark_as_read(member, last_message_id):
            res = original_read(member, last_message_id)
            if member.channel_id.id == state.get('chat') and member.partner_id == self.avery.partner_id \
                    and 'second' not in state:
                state['second'] = True
                member.channel_id.with_user(self.blake).sudo().message_post(
                    body='Second live message', message_type='comment', subtype_xmlid='mail.mt_comment')
            return res

        with patch.object(websocket_cls, '_after_subscribe_data', after_subscribe), \
                patch.object(member_cls, '_mark_as_read', mark_as_read):
            self.start_tour('/my/app/more', 'pk_chat_live_join', login='pkc_avery')
        self.assertTrue(state.get('second'))

    # UC-T8
    def test_back_after_save_reloads(self):
        self.assertFalse(self.avery.pk_show_done_buttons)
        self.start_tour('/my/app/more', 'pk_chat_back_after_save', login='pkc_avery')
        self.assertTrue(self.avery.pk_show_done_buttons)

    # UC-T9
    def test_new_message_alert(self):
        chat = self.env['portal.kit'].with_user(self.avery).pk_chat_start(self.dana.partner_id.id)
        websocket_cls = type(self.env['ir.websocket'])
        kit_cls = type(self.env['portal.kit'])
        original_after = websocket_cls._after_subscribe_data
        original_count = kit_cls.pk_chat_unread_count
        state = {}

        def post(env):
            # Once both the page's first count is read and its bus is
            # subscribed (either order), Dana writes.
            if state.get('subscribed') and state.get('counted') and 'posted' not in state:
                state['posted'] = True
                chat.with_env(env).with_user(self.dana).sudo().message_post(
                    body='Alert hello from Dana', message_type='comment', subtype_xmlid='mail.mt_comment')

        def after_subscribe(websocket, data):
            res = original_after(websocket, data)
            if websocket.env.user == self.avery:
                state['subscribed'] = True
                post(websocket.env)
            return res

        def unread_count(kit, user=None):
            res = original_count(kit, user=user)
            # The bubble's own first count (the route), not the page's render.
            if (user or kit.env.user) == self.avery and request and \
                    request.httprequest.path == '/my/app/chat/unread':
                state['counted'] = True
                post(kit.env)
            return res

        with patch.object(websocket_cls, '_after_subscribe_data', after_subscribe), \
                patch.object(kit_cls, 'pk_chat_unread_count', unread_count):
            self.start_tour('/my/app/more', 'pk_chat_new_message_alert', login='pkc_avery')
        self.assertTrue(state.get('posted'))
        self.assertFalse(self.avery.pk_chat_sound)
