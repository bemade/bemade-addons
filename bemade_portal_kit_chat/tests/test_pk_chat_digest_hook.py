# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5590: a consumer folds a user's unread conversations into its own
e-mail (hold, rows, done), through the public digest API on ``portal.kit``.

Acceptance criteria:

* UC-DH1 Hold: while ``_pk_chat_digest_held(user, now)`` is True, the kit's
  digest cron sends the user nothing (at 07:00, at 08:00) and does not mark
  them (``pk_digest_date`` stays unset); it asks again on every run. Once
  the hook answers False (released at 09:00), the kit's digest goes out at
  that run. The hook is asked with the user and the cron's ``now``.
* UC-DH2 Rows: ``pk_chat_digest_rows(user)`` is exactly the list the kit's
  digest e-mail renders at that moment (title, count, author, excerpt, url),
  in the user's language.
* UC-DH3 ``text=False`` leaves out the excerpt (no message text).
* UC-DH4 The closed-channel rule (5566: only the messages up to the
  closing count) and the reader alias (5520) apply to the rows.
* UC-DH5 A conversation whose kinds are all in « each » or « off » mode is
  not a row; nothing unread, no row.
* UC-DH6 ``pk_chat_digest_done(user, now)``: the kit's digest skips the user
  that day (even when not held), and sends again the next day.
* UC-DH7 ``done`` marks the user's LOCAL today: the user's tz, else the
  company's (5582).
* UC-DH8 Default (no override): ``_pk_chat_digest_held`` is False, the digest
  goes out as before (the existing digest tests stay unchanged).
* UC-DH9 The section template ``pk_chat_digest_section`` (``rows``) is the
  digest e-mail's rows table: the e-mail embeds it; rows without excerpt
  render without text.
Synthetic users only.
"""
from datetime import datetime, timedelta
from unittest.mock import patch

import pytz

from odoo import fields
from odoo.tests import TransactionCase, new_test_user, tagged

from ..models.pk_chat_mail import PortalKit
from .common import enter, pk_chat_people, pk_chat_shell

SUBJECT = 'Your unread conversations'


@tagged('post_install', '-at_install')
class TestPkChatDigestHook(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_chat_people(cls)
        Pref = cls.env['portal.kit.notification.pref']
        for kind in ('chat.direct', 'chat.announcement', 'chat.reply'):
            Pref.create({'user_id': cls.avery.id, 'kind': kind, 'mode': 'digest'})

    def setUp(self):
        super().setUp()
        self.held = set()
        self.asked = []

        def digest_held(kit, user, now):
            self.asked.append((user, now))
            return user in self.held

        dana, avery, casey = self.dana.partner_id, self.avery.partner_id, self.casey.partner_id
        self.specs = [{'key': 'dh-1', 'name': 'Team Hook parents', 'members': {
            dana.id: 'poster', avery.id: 'reader', casey.id: 'reader'}}]
        enter(self, pk_chat_shell(self.env, managed=lambda kit: self.specs, digest_held=digest_held,
                                  contacts=lambda kit, user: kit.env['res.partner'].sudo().search(
                                      [('user_ids.login', 'like', 'pkc_%')])))
        self.kit = self.env['portal.kit']
        self.kit._pk_chat_sync()
        self.group = self.env['discuss.channel'].search([('pk_managed_key', '=', 'dh-1')])
        self.chat = self.env['discuss.channel'].with_user(self.dana)._get_or_create_chat([self.avery.partner_id.id])
        self.news = self._post(self.group, self.dana, 'Practice moved to Thursday')
        self._post(self.group, self.casey, 'We will be there', parent_id=self.news.id)
        self._post(self.chat, self.dana, 'Can you confirm the time?')
        self.day = pytz.utc.localize(fields.Datetime.now()).astimezone(
            pytz.timezone(self.avery.tz)).date() + timedelta(days=1)

    def _post(self, channel, user, body, **kw):
        return channel.with_user(user).sudo().message_post(
            body=body, message_type='comment', subtype_xmlid='mail.mt_comment', **kw)

    def _at(self, hour, day=None, tz=None):
        tz = pytz.timezone(tz or self.avery.tz)
        local = datetime.combine(day or self.day, datetime.min.time()).replace(hour=hour)
        return tz.localize(local).astimezone(pytz.utc).replace(tzinfo=None)

    def _mails(self, user=None):
        user = user or self.avery
        return self.env['mail.mail'].search([('recipient_ids', 'in', user.partner_id.ids),
                                             ('subject', '=', SUBJECT)])

    def _members(self, user=None):
        user = user or self.avery
        return self.env['discuss.channel.member'].sudo().search([
            ('partner_id', '=', user.partner_id.id), ('channel_id', 'in', (self.group | self.chat).ids)])

    def _sent_rows(self, now):
        """Run the kit's cron at ``now``; the rows its digest e-mail got."""
        sent = []
        kit_cls = type(self.kit)
        original = kit_cls._pk_chat_send

        def spy(kit, user, subject, template, values, record_name):
            if template == 'bemade_portal_kit_chat.pk_chat_mail_digest':
                sent.append((user, values['rows']))
            return original(kit, user, subject, template, values, record_name)

        with patch.object(kit_cls, '_pk_chat_send', spy):
            self.kit._pk_chat_cron_digest(now=now)
        return dict(sent).get(self.avery)

    # UC-DH1
    def test_held_then_released(self):
        self.held.add(self.avery)
        for hour in (7, 8):
            self.kit._pk_chat_cron_digest(now=self._at(hour))
            self.assertFalse(self._mails(), 'held at %s:00: no kit digest' % hour)
            self.assertFalse(any(self._members().mapped('pk_digest_date')), 'held: not marked')
        self.assertIn((self.avery, self._at(8)), self.asked, 'the hook gets the user and the run\'s now')
        self.held.clear()
        self.kit._pk_chat_cron_digest(now=self._at(9))
        mails = self._mails()
        self.assertEqual(len(mails), 1, 'released: the digest goes out at the next run')
        self.assertIn('Can you confirm the time?', mails.body_html)
        self.assertEqual(set(self._members().mapped('pk_digest_date')), {self.day})
        self.kit._pk_chat_cron_digest(now=self._at(10))
        self.assertEqual(len(self._mails()), 1, 'once per day')

    def test_hold_only_concerns_its_user(self):
        self.held.add(self.avery)
        self.env['portal.kit.notification.pref'].create(
            {'user_id': self.casey.id, 'kind': 'chat.announcement', 'mode': 'digest'})
        self._post(self.group, self.dana, 'Bring water')
        self.kit._pk_chat_cron_digest(now=self._at(7))
        self.assertFalse(self._mails())
        self.assertEqual(len(self._mails(self.casey)), 1, 'another user is not held')

    def test_not_asked_before_the_hour(self):
        self.kit._pk_chat_cron_digest(now=self._at(6))
        self.assertNotIn(self.avery, [user for user, _now in self.asked])

    # UC-DH2
    def test_rows_equal_the_email(self):
        rows = self.kit.pk_chat_digest_rows(self.avery)
        self.assertEqual(rows, self._sent_rows(self._at(7)))
        by_title = {row['title']: row for row in rows}
        self.assertEqual(set(by_title), {'Team Hook parents', 'Dana Staffperson'})
        chat_row = by_title['Dana Staffperson']
        self.assertEqual(chat_row['count'], 1)
        self.assertEqual(chat_row['author'], 'Dana Staffperson')
        self.assertEqual(chat_row['excerpt'], 'Can you confirm the time?')
        self.assertTrue(chat_row['url'].endswith('/my/app/conversations/%s' % self.chat.id))
        self.assertEqual(by_title['Team Hook parents']['count'], 2)
        html = self._mails().body_html
        for row in rows:
            for key in ('title', 'author', 'excerpt', 'url'):
                self.assertIn(row[key], html)

    def test_rows_in_the_users_language(self):
        self.env['res.lang']._activate_lang('fr_FR')
        self.avery.lang = 'fr_FR'
        calls = []
        kit_cls = type(self.kit)
        original = kit_cls._pk_chat_title

        def title(kit, member):
            calls.append(kit.env.lang)
            return original(kit, member)

        with patch.object(kit_cls, '_pk_chat_title', title):
            self.kit.with_context(lang='en_US').pk_chat_digest_rows(self.avery)
        self.assertEqual(set(calls), {'fr_FR'})

    # UC-DH3
    def test_rows_without_text(self):
        rows = self.kit.pk_chat_digest_rows(self.avery, text=False)
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertEqual(set(row), {'title', 'count', 'author', 'url'})
        self.assertEqual([{k: v for k, v in row.items() if k != 'excerpt'}
                          for row in self.kit.pk_chat_digest_rows(self.avery)], rows)

    # UC-DH4
    def test_closed_channel_and_reader_alias(self):
        group_row = {row['title']: row for row in self.kit.pk_chat_digest_rows(self.avery)}['Team Hook parents']
        self.assertEqual(group_row['author'], 'A member', 'another reader is the alias')
        self.assertEqual(group_row['excerpt'], 'We will be there')
        self.assertNotIn('Casey', str(self.kit.pk_chat_digest_rows(self.avery)))
        self.specs[0]['closed'] = True
        self.kit._pk_chat_sync()
        self.group.message_post(body='After the closing', message_type='comment',
                                subtype_xmlid='mail.mt_comment', author_id=self.dana.partner_id.id)
        group_row = {row['title']: row for row in self.kit.pk_chat_digest_rows(self.avery)}['Team Hook parents']
        self.assertEqual(group_row['count'], 2, 'only the messages up to the closing count')
        self.assertEqual(group_row['excerpt'], 'We will be there', 'the last message before the closing')

    # UC-DH5
    def test_each_and_off_kinds_excluded(self):
        prefs = self.env['portal.kit.notification.pref'].search([('user_id', '=', self.avery.id)])
        prefs.filtered(lambda p: p.kind == 'chat.direct').mode = 'each'
        self.assertEqual([row['title'] for row in self.kit.pk_chat_digest_rows(self.avery)], ['Team Hook parents'])
        prefs.filtered(lambda p: p.kind in ('chat.announcement', 'chat.reply')).mode = 'off'
        self.assertEqual(self.kit.pk_chat_digest_rows(self.avery), [])
        self.assertEqual(self.kit.pk_chat_digest_rows(self.blake), [], 'nothing unread: no row')

    # UC-DH6
    def test_done_skips_the_day(self):
        self.held.add(self.avery)
        self.kit._pk_chat_cron_digest(now=self._at(7))
        self.kit.pk_chat_digest_done(self.avery, self._at(7))
        self.held.clear()
        self.kit._pk_chat_cron_digest(now=self._at(8))
        self.assertFalse(self._mails(), 'the consumer carried it: no kit digest that day')
        self.kit._pk_chat_cron_digest(now=self._at(7, day=self.day + timedelta(days=1)))
        self.assertEqual(len(self._mails()), 1, 'still unread: the kit sends the next day')

    def test_done_early_never_sends(self):
        self.kit.pk_chat_digest_done(self.avery, self._at(5))
        self.kit._pk_chat_cron_digest(now=self._at(7))
        self.assertFalse(self._mails(), 'a consumer that sent before 07:00: the kit never sends')

    # UC-DH7
    def test_done_marks_the_local_day(self):
        # 22:00 in Toronto is the next day in UTC: the mark is Toronto's day.
        self.kit.pk_chat_digest_done(self.avery, self._at(22))
        self.assertEqual(set(self._members().mapped('pk_digest_date')), {self.day})

    def test_done_company_tz_fallback(self):
        self.env.company.partner_id.tz = 'Asia/Tokyo'
        notz = new_test_user(self.env, login='pkc_dh_notz', name='Noel Testperson', groups='base.group_portal',
                             lang='en_US', email='pkc_dh_notz@example.com')
        notz.tz = False
        chat = self.env['discuss.channel'].with_user(self.dana)._get_or_create_chat([notz.partner_id.id])
        # 08:00 in Tokyo on the day is still the day before in UTC.
        self.kit.pk_chat_digest_done(notz, self._at(8, tz='Asia/Tokyo'))
        member = chat.sudo().channel_member_ids.filtered(lambda m: m.partner_id == notz.partner_id)
        self.assertEqual(member.pk_digest_date, self.day)

    # UC-DH8
    def test_default_not_held(self):
        # Under the test patch: this addon's own definition.
        self.assertFalse(PortalKit._pk_chat_digest_held(self.kit, self.avery, self._at(7)))

    # UC-DH9
    def test_section_template(self):
        rows = self.kit.pk_chat_digest_rows(self.avery)
        section = str(self.env['ir.qweb']._render('bemade_portal_kit_chat.pk_chat_digest_section', {'rows': rows}))
        self.kit._pk_chat_cron_digest(now=self._at(7))
        self.assertIn(section.strip(), self._mails().body_html, 'the e-mail embeds the section')
        bare = str(self.env['ir.qweb']._render('bemade_portal_kit_chat.pk_chat_digest_section',
                                               {'rows': self.kit.pk_chat_digest_rows(self.avery, text=False)}))
        self.assertIn('Team Hook parents', bare)
        self.assertNotIn('Can you confirm the time?', bare)
        self.assertNotIn('Dana Staffperson:', bare)
