# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1796 round 2 — one morning e-mail: the chat digest rides in the
clinic's morning summary. Synthetic people only (``chat_common_1796``).

Acceptance criteria:

* UC-M1 A staff user with unread direct and team messages (« digest »
  mode) and the summary on gets ONE e-mail: the summary, with an « Unread
  conversations » section (title, count, author, link); the kit's digest
  sends them nothing that day.
* UC-M2 Until the summary is decided for the day (before its send time +
  the grace), the kit's digest cron leaves that user out; afterwards the
  summary carries the rows.
* UC-M3 Summary turned off: no summary, the kit's digest is sent.
* UC-M4 A client (not a summary recipient): the kit's digest is sent.
* UC-M5 An empty briefing that is suppressed: no clinic e-mail, so the
  kit's digest is sent.
* UC-M6 No message text in the summary's section.
* UC-M7 The section's labels are bilingual FR / EN, like the rest of the
  summary (owner 2026-11-29), whatever the user's language.
"""
from datetime import datetime, timedelta
from unittest.mock import patch

import pytz

from odoo import fields
from odoo.tests import TransactionCase, tagged

from odoo.addons.bemade_sports_clinic.tests.chat_common_1796 import chat_people, team_channel

SECRET = 'Synthetic knee detail 1796-r2'
SUMMARY = 'Le Fit Crew — daily briefing%'


def post(channel, user, body):
    return channel.with_user(user).sudo().message_post(
        body=body, message_type='comment', subtype_xmlid='mail.mt_comment')


@tagged('post_install', '-at_install')
class TestChatMorningDigest1796(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        chat_people(cls)

    def setUp(self):
        super().setUp()
        self.kit = self.env['portal.kit']
        Pref = self.env['portal.kit.notification.pref']
        for user in (self.cora, self.cleo):
            Pref.create({'user_id': user.id, 'kind': 'chat.direct', 'mode': 'digest'})
        self.cora.sudo().digest_send_when_empty = True
        chat = self.kit.with_user(self.tess).pk_chat_start(self.cora.partner_id.id)
        post(chat, self.tess, SECRET)
        post(team_channel(self.env, self.team_a), self.tess, SECRET + ' team')
        office_chat = self.kit.with_user(self.cleo).pk_chat_start(self.oscar.partner_id.id)
        post(office_chat, self.oscar, SECRET + ' client')
        # Tomorrow 07:30 in Montréal: past both send times (07:00), inside
        # the summary's grace.
        tz = pytz.timezone('America/Toronto')
        day = datetime.now(tz).date() + timedelta(days=1)
        self.at = tz.localize(datetime.combine(day, datetime.min.time()).replace(hour=7, minute=30)) \
            .astimezone(pytz.utc).replace(tzinfo=None)

    def _summary(self, user):
        return self.env['mail.message'].search([
            ('subject', '=like', SUMMARY), ('partner_ids', 'in', user.partner_id.ids)])

    def _kit_digest(self, user):
        return self.env['mail.mail'].search([
            ('recipient_ids', 'in', user.partner_id.ids), ('subject', '=', 'Your unread conversations')])

    def _clinic(self):
        self.env['res.users']._cron_send_morning_digests(now=self.at)

    def _kit(self):
        self.kit._pk_chat_cron_digest(now=self.at)

    def test_one_email_with_the_section(self):  # UC-M1, UC-M6
        self._clinic()
        self._kit()
        summary = self._summary(self.cora)
        self.assertEqual(len(summary), 1)
        self.assertIn('Conversations non lues / Unread conversations', summary.body)
        self.assertIn('Tess Therapisttest', summary.body)
        self.assertIn('SC1796 Team A', summary.body)
        self.assertIn('/my/app/conversations/', summary.body)
        self.assertNotIn(SECRET, summary.body)
        self.assertFalse(self._kit_digest(self.cora))

    def test_kit_waits_for_the_summary(self):  # UC-M2
        self._kit()
        self.assertFalse(self._kit_digest(self.cora), 'held until the summary is decided')
        self._clinic()
        self._kit()
        self.assertIn('Conversations non lues / Unread conversations', self._summary(self.cora).body)
        self.assertFalse(self._kit_digest(self.cora))

    def test_summary_off_kit_digest(self):  # UC-M3
        self.env['portal.kit.notification.pref'].create(
            {'user_id': self.cora.id, 'kind': 'sc_daily_summary', 'mode': 'off'})
        self._kit()
        self._clinic()
        self.assertFalse(self._summary(self.cora))
        mail = self._kit_digest(self.cora)
        self.assertEqual(len(mail), 1)

    def test_client_kit_digest(self):  # UC-M4
        self._clinic()
        self._kit()
        self.assertFalse(self._summary(self.cleo))
        self.assertEqual(len(self._kit_digest(self.cleo)), 1)

    def test_suppressed_empty_kit_digest(self):  # UC-M5
        self.cora.sudo().digest_send_when_empty = False
        Users = type(self.env['res.users'])
        with patch.object(Users, '_digest_has_content', lambda self, *a: False):
            self._clinic()
        self.assertFalse(self._summary(self.cora))
        self._kit()
        self.assertEqual(len(self._kit_digest(self.cora)), 1)

    def test_section_bilingual(self):  # UC-M7
        rows = [{'title': 'SC1796 Team A', 'count': 2, 'author': 'Tess', 'url': '/my/app/conversations/1'}]
        for lang in ('en_US', 'fr_CA'):
            html = str(self.cora.with_context(lang=lang)._sc_digest_chat_section(rows))
            self.assertIn('Conversations non lues / Unread conversations', html)
            self.assertIn('2 non lu(s) / unread', html)
            self.assertIn('de / from Tess', html)
            self.assertIn('Ouvrir mes conversations / Open my conversations', html)
