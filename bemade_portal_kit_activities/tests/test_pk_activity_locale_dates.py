# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5696: the to-dos' dates in the user's language (kit 1.25,
``pk_format_date``), never ISO.

Acceptance criteria:

* UC-LD1 A fr_CA user: the list row and the card head show the due date
  « 4 déc. 2031 »; the card's « Créée le » the creation date in their time
  zone (2026-12-05 03:30 UTC → « 4 déc. 2026 » in Toronto). No ISO date.
* UC-LD2 An en_US user: « Dec 4, 2031 » and « Dec 4, 2026 » in the same
  places.
* UC-LD3 Saving the due date inline echoes the same style
  (« 5 déc. 2031 »), and the refreshed head shows it.
* UC-LD4 The assignment e-mail and the phone notification in fr_CA:
  « Échéance : 4 déc. 2031 » / « Échéance 4 déc. 2031 ».
* UC-LD5 The due date input stays a native date (its value ISO).
* UC-LD6 At a phone width (390 px), in fr_CA: the list row, the card's
  « Créée le » and a due date edited in place show the French style (tour
  ``pk_activity_locale_dates``).
Synthetic users only. fr_CA is added to every website (when ``website`` is
installed) and the ``frontend_lang`` cookie set: the page renders French.
"""
from datetime import date, datetime
from unittest.mock import patch
from urllib.parse import urlsplit

from odoo import fields
from odoo.tests import HttpCase, tagged

from odoo.addons.bemade_portal_kit.tests.common import pk_csrf, pk_frontend_langs

from .common import enter, make_todo, pk_activity_people, pk_activity_shell

DEADLINE = date(2031, 12, 4)
CREATED = datetime(2026, 12, 5, 3, 30)  # UTC: 4 Dec 22:30 in Toronto
ISO_DEADLINE = '2031-12-04'


@tagged('post_install', '-at_install')
class TestPkActivityLocaleDates(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env, 'en_US', ('fr_CA',))
        cls.env['ir.module.module']._load_module_terms(
            ['mail', 'bemade_portal_kit', 'bemade_portal_kit_activities'], ['fr_CA'], overwrite=True)
        pk_activity_people(cls)
        cls.avery.lang = 'fr_CA'
        cls.todo = make_todo(cls.env, cls.avery, 1, 'Synthetic dated task', creator=cls.dana)
        cls.todo.date_deadline = DEADLINE
        cls.todo_en = make_todo(cls.env, cls.blake, 1, 'Synthetic dated task en', creator=cls.dana)
        cls.todo_en.date_deadline = DEADLINE
        cls.env.flush_all()
        cls.env.cr.execute('UPDATE mail_activity SET create_date = %s WHERE id IN %s',
                           (CREATED, tuple((cls.todo | cls.todo_en).ids)))
        (cls.todo | cls.todo_en).invalidate_recordset(['create_date'])

    def _login(self, login, lang):
        self.authenticate(login, login)
        self.opener.cookies.set('frontend_lang', lang, domain=urlsplit(self.base_url()).hostname, path='/')

    def _get(self, url):
        res = self.url_open(url)
        self.assertEqual(res.status_code, 200, res.text[:500])
        return res.text

    # UC-LD1
    def test_french_list_and_card(self):
        enter(self, pk_activity_shell(self.env))
        self._login('pka_avery', 'fr_CA')
        listing = self._get('/my/app/activities')
        self.assertIn('lang="fr-CA"', listing)
        self.assertIn('<span data-pk-activity-deadline="1">4 déc. 2031</span>', listing)
        self.assertNotIn('>%s<' % ISO_DEADLINE, listing)
        card = self._get('/my/app/activities/%s' % self.todo.id)
        self.assertIn('<span data-pk-activity-deadline="1">4 déc. 2031</span>', card)
        self.assertIn('Créée le', card)
        self.assertIn('<dd data-pk-activity-created-on="1">4 déc. 2026</dd>', card)
        self.assertNotIn('>2026-12-04<', card)
        self.assertNotIn('>2026-12-05<', card)

    # UC-LD2
    def test_english_list_and_card(self):
        enter(self, pk_activity_shell(self.env))
        self._login('pka_blake', 'en_US')
        self.assertIn('<span data-pk-activity-deadline="1">Dec 4, 2031</span>',
                      self._get('/my/app/activities'))
        card = self._get('/my/app/activities/%s' % self.todo_en.id)
        self.assertIn('<span data-pk-activity-deadline="1">Dec 4, 2031</span>', card)
        self.assertIn('<dd data-pk-activity-created-on="1">Dec 4, 2026</dd>', card)

    # UC-LD3 + UC-LD5
    def test_inline_deadline_echo(self):
        enter(self, pk_activity_shell(self.env))
        self._login('pka_avery', 'fr_CA')
        card = self._get('/my/app/activities/%s' % self.todo.id)
        self.assertIn('pk_mail_activity_%s_date_deadline' % self.todo.id, card)
        self.assertIn('&#34;value&#34;: &#34;%s&#34;' % ISO_DEADLINE, card)
        self.todo.invalidate_recordset()
        res = self.url_open('/my/app/save/mail.activity/%s' % self.todo.id, data={
            'field': 'date_deadline', 'value': '2031-12-05',
            'write_date': fields.Datetime.to_string(self.todo.write_date),
            'csrf_token': pk_csrf(self, '/my/app/activities'),
        }, allow_redirects=False)
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual((body['value'], body['display']), ('2031-12-05', '5 déc. 2031'))
        self.assertIn('<span data-pk-activity-deadline="1">5 déc. 2031</span>',
                      self._get('/my/app/activities/%s' % self.todo.id))

    # UC-LD4
    def test_french_mail_and_push(self):
        enter(self, pk_activity_shell(self.env))
        mail = self.todo._pk_activity_mail_assigned(self.avery)
        self.assertIn('Échéance : 4 déc. 2031', mail.body_html)
        self.assertNotIn(ISO_DEADLINE, mail.body_html)
        with patch.object(type(self.todo), '_pk_activity_assigner', lambda self: ''):
            payload = self.todo._pk_activity_push_payload(self.avery)
        self.assertEqual(payload['options']['body'], 'Échéance 4 déc. 2031')
        self.assertIn('Dec 4, 2031', self.todo_en._pk_activity_mail_assigned(self.blake).body_html)

    # UC-LD6
    def test_phone_tour_french(self):
        enter(self, pk_activity_shell(self.env))
        self.browser_size = '390x844'
        self.touch_enabled = True
        self.start_tour('/my/app/activities', 'pk_activity_locale_dates', login='pka_avery',
                        cookies={'frontend_lang': 'fr_CA'})
        self.todo.invalidate_recordset()
        self.assertEqual(self.todo.date_deadline, date(2031, 12, 5))
