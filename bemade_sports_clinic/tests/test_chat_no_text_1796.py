# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1796 — health information stays in the app. Synthetic people only.

Acceptance criteria:

* UC-N1 The « each » chat e-mail of a Fit Crew user names the author and
  links the conversation, and carries NO message text.
* UC-N2 The daily chat digest of a Fit Crew user lists the conversation
  and the author, and carries NO message text.
* UC-N3 The phone notification of a Fit Crew conversation (a direct chat
  or a team channel) says « New message », never the text; a conversation
  between people outside the Fit Crew apps keeps Discuss's text.
* UC-N4 The chat window and the conversation page show the medical
  reminder in the Fit Crew apps, in French for a French user
  (website-aware).
"""
from datetime import datetime, timedelta

import pytz
from lxml import html as lxml_html

from odoo import Command, fields
from odoo.tests import HttpCase, TransactionCase, tagged

from odoo.addons.bemade_sports_clinic.tests.chat_common_1796 import chat_people, team_channel

SECRET = 'Synthetic ankle detail 1796'


def post(channel, user, body):
    return channel.with_user(user).sudo().message_post(
        body=body, message_type='comment', subtype_xmlid='mail.mt_comment')


@tagged('post_install', '-at_install')
class TestChatNoText1796(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        chat_people(cls)

    def setUp(self):
        super().setUp()
        self.kit = self.env['portal.kit']
        self.chat = self.kit.with_user(self.cora).pk_chat_start(self.tess.partner_id.id)
        self.now = fields.Datetime.now()

    def _mails(self, user):
        return self.env['mail.mail'].search([('recipient_ids', 'in', user.partner_id.ids)])

    def test_each_mail_without_text(self):  # UC-N1
        post(self.chat, self.cora, SECRET)
        self.kit._pk_chat_cron_each(now=self.now + timedelta(minutes=11))
        mail = self._mails(self.tess)
        self.assertEqual(len(mail), 1)
        self.assertNotIn(SECRET, mail.body_html)
        self.assertIn('Cora Coachtest', mail.body_html)
        self.assertIn('Cora Coachtest', mail.subject)
        self.assertIn('/my/app/conversations/%s' % self.chat.id, mail.body_html)

    def test_digest_without_text(self):  # UC-N2
        self.env['portal.kit.notification.pref'].create(
            {'user_id': self.tess.id, 'kind': 'chat.direct', 'mode': 'digest'})
        # Round 2: with the morning summary on, the summary carries the chat
        # digest (test_chat_morning_digest_1796); here, the kit's own e-mail.
        self.env['portal.kit.notification.pref'].create(
            {'user_id': self.tess.id, 'kind': 'sc_daily_summary', 'mode': 'off'})
        post(self.chat, self.cora, SECRET)
        tz = pytz.timezone(self.tess.tz)
        day = pytz.utc.localize(self.now).astimezone(tz).date() + timedelta(days=1)
        at = tz.localize(datetime.combine(day, datetime.min.time()).replace(hour=8)).astimezone(
            pytz.utc).replace(tzinfo=None)
        self.kit._pk_chat_cron_digest(now=at)
        mail = self._mails(self.tess)
        self.assertEqual(len(mail), 1)
        self.assertNotIn(SECRET, mail.body_html)
        self.assertIn('Cora Coachtest', mail.body_html)

    def test_push_without_text(self):  # UC-N3
        message = post(self.chat, self.cora, SECRET)
        payload = self.chat.with_context(pk_chat_push=True)._notify_by_web_push_prepare_payload(message)
        self.assertNotIn(SECRET, payload['options']['body'])
        self.assertEqual(payload['options']['body'], 'New message')
        group = team_channel(self.env, self.team_a)
        message = post(group, self.tess, SECRET)
        payload = group._notify_by_web_push_prepare_payload(message)
        self.assertNotIn(SECRET, payload['options']['body'])

    def test_push_outside_fitcrew_keeps_text(self):  # UC-N3
        internal = self.env.ref('base.group_user').id
        one, two = [self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'SC1796 Outside %s' % n, 'login': 'sc1796.out%s' % n,
            'group_ids': [Command.set([internal])]}) for n in (1, 2)]
        chat = self.env['discuss.channel'].with_user(one)._get_or_create_chat([two.partner_id.id])
        message = post(chat, one, SECRET)
        payload = chat._notify_by_web_push_prepare_payload(message)
        self.assertIn(SECRET, payload['options']['body'])


@tagged('post_install', '-at_install')
class TestChatReminder1796(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        chat_people(cls)
        env = cls.env
        env['res.lang']._activate_lang('fr_CA')
        env['ir.module.module']._load_module_terms(
            ['bemade_portal_kit', 'bemade_portal_kit_chat', 'bemade_portal_kit_activities', 'bemade_sports_clinic'], ['fr_CA'], overwrite=True)
        cls.tess.lang = 'fr_CA'
        cls.website_installed = env['ir.module.module']._get('website').state == 'installed'
        if cls.website_installed:
            fr = env.ref('base.lang_fr_CA')
            for website in env['website'].search([]):
                website.language_ids = [Command.link(fr.id)]

    def _page(self, url, login):
        self.authenticate(login, login + '-pw-1796')
        if self.website_installed:
            self.opener.cookies.set('frontend_lang', 'fr_CA')
        resp = self.url_open(url)
        self.assertEqual(resp.status_code, 200, url)
        return lxml_html.fromstring(resp.text)

    def test_window_and_page_reminder_fr(self):  # UC-N4
        chat = self.env['portal.kit'].with_user(self.tess).pk_chat_start(self.cora.partner_id.id)
        tree = self._page('/my/app/conversations/%s' % chat.id, 'sc1796.tess')
        reminders = tree.xpath('//*[@data-sc-chat-reminder]')
        # One in the floating window, one above the page's thread.
        self.assertEqual(len(reminders), 2)
        for node in reminders:
            self.assertEqual(' '.join(node.text_content().split()),
                             'Pour les détails médicaux, utilisez la fiche du joueur.')
        self.assertTrue(tree.xpath('//*[@data-pk-chat-window]//*[@data-sc-chat-reminder]'))
