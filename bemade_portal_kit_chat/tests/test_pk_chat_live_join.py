# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5606: a new conversation reaches an open page (the server's side).

The portal client re-subscribes the bus (``forceUpdateChannels``) when it
learns that the user is in a new conversation; the server then rebuilds the
subscription (``_build_bus_channel_list``, then the kit's
``_prepare_subscribe_data``).

Acceptance criteria:

* UC-LJ1 When A starts a direct chat with B (the kit route), B's partner
  receives a ``mail.record/insert`` carrying the new ``discuss.channel``'s
  header (with ``channel_type``), and so does A's: the signal the client
  re-subscribes on (a new chat sends no ``discuss.channel/joined``).
* UC-LJ2 A re-subscribe after the start includes the new chat, for B and
  for A.
* UC-LJ3 A reader added to a NEW managed group gets
  ``discuss.channel/joined``; their re-subscribe still yields only
  ``(group, "pk_reader")`` for it, never the group (task 5520's privacy
  filter applies on every re-subscribe).
* UC-LJ4 The start route still answers ``{id}`` and the hook's contacts
  check (no change for a non-contact).
Synthetic users only.
"""
import json

from odoo.tests import HttpCase, tagged

from odoo.addons.bemade_portal_kit.tests.common import pk_csrf, pk_frontend_langs
from odoo.addons.http_routing.tests.common import MockRequest

from ..models.bus_bus import PK_READER_SUBCHANNEL
from .common import enter, everyone, pk_chat_people, pk_chat_shell


@tagged('post_install', '-at_install')
class TestPkChatLiveJoin(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env)
        pk_chat_people(cls)

    def setUp(self):
        super().setUp()
        self.specs = []
        enter(self, pk_chat_shell(self.env, contacts=everyone, managed=lambda kit: self.specs))

    # helpers ------------------------------------------------------------
    def _capture(self, action):
        """The bus rows ``action`` sends: ``[(target, type, payload)]``."""
        self.env.cr.precommit.run()
        Bus = self.env['bus.bus'].sudo()
        last = Bus.search([], order='id desc', limit=1).id or 0
        result = action()
        self.env.cr.precommit.run()
        rows = []
        for row in Bus.search([('id', '>', last)], order='id'):
            channel = json.loads(row.channel)
            message = json.loads(row.message)
            rows.append((tuple(channel[1:]) if isinstance(channel, list) else channel,
                         message['type'], message['payload']))
        return result, rows

    def _subscribed(self, user):
        env = self.env(user=user)
        with MockRequest(env) as request:
            request.session.uid = user.id
            return env['ir.websocket']._prepare_subscribe_data([], 0)['channels']

    @staticmethod
    def _inserted_channel_ids(rows, partner):
        ids = set()
        for target, notification_type, payload in rows:
            if target == ('res.partner', partner.id) and notification_type == 'mail.record/insert':
                # The channel's header (``channel_type``), as the client checks.
                ids.update(record['id'] for record in payload.get('discuss.channel', [])
                           if record.get('channel_type'))
        return ids

    # UC-LJ1 / UC-LJ2
    def test_start_signals_both_and_resubscribe_includes_it(self):
        self.assertFalse(self.env['discuss.channel'].search([
            ('channel_type', '=', 'chat'), ('channel_member_ids.partner_id', '=', self.blake.partner_id.id)]))
        channel, rows = self._capture(
            lambda: self.env['portal.kit'].with_user(self.avery).pk_chat_start(self.blake.partner_id.id))
        self.assertTrue(channel)
        self.assertIn(channel.id, self._inserted_channel_ids(rows, self.blake.partner_id))
        self.assertIn(channel.id, self._inserted_channel_ids(rows, self.avery.partner_id))
        self.assertIn(channel, self._subscribed(self.blake))
        self.assertIn(channel, self._subscribed(self.avery))

    # UC-LJ3
    def test_reader_resubscribe_keeps_the_privacy_filter(self):
        kit = self.env['portal.kit']
        self.specs.append({'key': 'lj-1', 'name': 'Team Live parents', 'members': {
            self.dana.partner_id.id: 'poster', self.avery.partner_id.id: 'reader',
            self.blake.partner_id.id: 'reader'}})
        _result, rows = self._capture(lambda: kit._pk_chat_sync())
        group = self.env['discuss.channel'].search([('pk_managed_key', '=', 'lj-1')])
        self.assertTrue(group)
        joined = [p for target, t, p in rows
                  if target == ('res.partner', self.avery.partner_id.id) and t == 'discuss.channel/joined']
        self.assertEqual([p['channel_id'] for p in joined], [group.id])
        mine = self._subscribed(self.avery)
        self.assertNotIn(group, mine)
        self.assertIn((group, PK_READER_SUBCHANNEL), mine)
        poster = self._subscribed(self.dana)
        self.assertIn(group, poster)
        self.assertNotIn((group, PK_READER_SUBCHANNEL), poster)

    # UC-LJ4
    def test_start_route_unchanged(self):
        self.authenticate('pkc_avery', 'pkc_avery')
        response = self.url_open('/my/app/chat/start', data={
            'csrf_token': pk_csrf(self), 'partner_id': self.blake.partner_id.id})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.json()), {'id'})
