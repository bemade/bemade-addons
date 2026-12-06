# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5703 (kit 1.27): a date with its time as a reader sees it.

Odoo's ``format_datetime`` shows a Datetime field with the language's ISO
date and seconds (« 2026-12-04 10:32:00 » in fr_CA). The kit shows it as
babel's ``medium`` date and ``short`` time, joined by « · ».

Acceptance criteria:

* UC-DTM1 ``pk_format_datetime(env, value, lang)``: fr_CA
  « 4 déc. 2026 · 10 h 32 », fr_FR « 4 déc. 2026 · 10:32 », en_CA
  « Dec 4, 2026 · 10:32 a.m. »; ``lang`` defaults to ``env.lang``, an
  unknown language is English.
* UC-DTM2 A naive-UTC datetime (as Odoo stores it) or its string is shown in
  the time zone (``tz``, else the context's, else the user's, else UTC):
  2026-12-05 03:30 UTC is « 4 déc. 2026 · 22 h 30 » in Toronto, « 5 déc.
  2026 · 03 h 30 » in UTC (fr_CA pads the hour, CLDR ``HH 'h' mm``). A plain
  date has no time: its date alone.
* UC-DTM3 Empty (False, None, '') or unreadable: ''.
* UC-DTM4 ``pk_display`` of a Datetime field is that string (first render),
  in the record's language; the save route's echo of a Datetime field
  (``display``) is the same string (after a save).
* UC-DTM5 The shell's render helpers carry ``pk_datetime(value)``; the
  style guide shows a « Date et heure » sample with it in fr_CA.
Synthetic data only.
"""
import re
from datetime import date, datetime

from odoo import fields
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

from odoo.addons.bemade_portal_kit.controllers.pk_app import pk_render_helpers
from odoo.addons.bemade_portal_kit.tools import pk_display, pk_format_datetime

from .common import pk_csrf, pk_frontend_langs, pk_hooks, pk_no_apps

MOMENT = datetime(2026, 12, 4, 10, 32)  # naive UTC
LATE = datetime(2026, 12, 5, 3, 30)     # naive UTC: 4 Dec 22:30 in Toronto


def _plain(text):
    """Babel's spaces (narrow / no-break, per CLDR version) as plain ones."""
    return re.sub(r'[  ]', ' ', text)


@tagged('post_install', '-at_install')
class TestPkFormatDatetime(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for code in ('fr_CA', 'fr_FR', 'en_CA'):
            cls.env['res.lang']._activate_lang(code)

    def fmt(self, value, lang=None, env=None, **kw):
        return _plain(pk_format_datetime(env or self.env, value, lang, **kw))

    # UC-DTM1
    def test_medium_date_short_time_per_language(self):
        self.assertEqual(self.fmt(MOMENT, 'fr_CA', tz='UTC'), '4 déc. 2026 · 10 h 32')
        self.assertEqual(self.fmt(MOMENT, 'fr_FR', tz='UTC'), '4 déc. 2026 · 10:32')
        self.assertEqual(self.fmt(MOMENT, 'en_CA', tz='UTC'), 'Dec 4, 2026 · 10:32 a.m.')
        self.assertEqual(self.fmt(MOMENT, 'xx_YY', tz='UTC'), 'Dec 4, 2026 · 10:32 AM')
        french = self.env['base'].with_context(lang='fr_CA', tz='UTC').env
        self.assertEqual(self.fmt(MOMENT, env=french), '4 déc. 2026 · 10 h 32')

    # UC-DTM2
    def test_time_zone_and_values(self):
        self.assertEqual(self.fmt(LATE, 'fr_CA', tz='America/Toronto'), '4 déc. 2026 · 22 h 30')
        self.assertEqual(self.fmt('2026-12-05 03:30:00', 'fr_CA', tz='America/Toronto'), '4 déc. 2026 · 22 h 30')
        self.assertEqual(self.fmt(LATE, 'fr_CA', tz='UTC'), '5 déc. 2026 · 03 h 30')
        toronto = self.env['base'].with_context(tz='America/Toronto').env
        self.assertEqual(self.fmt(LATE, 'fr_CA', env=toronto), '4 déc. 2026 · 22 h 30')
        self.env.user.tz = 'America/Toronto'
        self.assertEqual(self.fmt(LATE, 'fr_CA', env=self.env['base'].with_context(tz=False).env),
                         '4 déc. 2026 · 22 h 30')
        self.assertEqual(self.fmt(LATE, 'fr_CA', tz='No/Such_Zone'), '5 déc. 2026 · 03 h 30')
        self.assertEqual(self.fmt(date(2026, 12, 4), 'fr_CA'), '4 déc. 2026')
        self.assertEqual(self.fmt('2026-12-04', 'fr_CA'), '4 déc. 2026')

    # UC-DTM3
    def test_empty(self):
        for value in (False, None, '', '   ', 'not a date', 42):
            with self.subTest(value=value):
                self.assertEqual(pk_format_datetime(self.env, value, 'fr_CA'), '')

    # UC-DTM4 (first render)
    def test_display_of_a_datetime_field(self):
        message = self.env['mail.message'].create({
            'model': 'res.partner', 'res_id': self.env.user.partner_id.id,
            'body': 'Synthetic datetime echo', 'date': LATE,
        })
        shown = message.with_context(lang='fr_CA', tz='America/Toronto')
        self.assertEqual(_plain(pk_display(shown, 'date')), '4 déc. 2026 · 22 h 30')
        shown = message.with_context(lang='en_CA', tz='America/Toronto')
        self.assertEqual(_plain(pk_display(shown, 'date')), 'Dec 4, 2026 · 10:30 p.m.')

    # UC-DTM5
    def test_render_helper(self):
        self.assertIn('pk_datetime', pk_render_helpers())


def _echo_write(ctrl, partner, field, value):
    partner.write({field: value or False})
    return {'also_fields': ['write_date']}


@tagged('post_install', '-at_install')
class TestPkDatetimeHttp(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env, 'en_US', ('fr_CA',))
        cls.env['ir.module.module']._load_module_terms(['bemade_portal_kit'], ['fr_CA'], overwrite=True)
        cls.user = new_test_user(cls.env, login='pk_dtm_editor', groups='base.group_user,base.group_partner_manager',
                                 lang='fr_CA', tz='America/Toronto')
        cls.partner = cls.env['res.partner'].create({'name': 'Synthetic Partner', 'function': 'Tester'})

    def setUp(self):
        super().setUp()
        self.authenticate('pk_dtm_editor', 'pk_dtm_editor')
        self.opener.cookies.set('frontend_lang', 'fr_CA')

    # UC-DTM4 (after a save)
    def test_save_echo_of_a_datetime_field(self):
        spec = {'fields': {'function': ('editor',)}, 'check': lambda ctrl, partner: None, 'write': _echo_write}
        with pk_hooks(self.env, _pk_roles=lambda _orig: {'editor': {'groups': ('base.group_user',)}},
                      _pk_save_specs=lambda _orig: {'res.partner': spec}):
            self.partner.invalidate_recordset()
            res = self.url_open('/my/app/save/res.partner/%s' % self.partner.id, data={
                'field': 'function', 'value': 'Changed',
                'write_date': fields.Datetime.to_string(self.partner.write_date),
                'csrf_token': pk_csrf(self)}, allow_redirects=False)
        self.assertEqual(res.status_code, 200, res.text)
        echo = _plain(res.json()['also']['write_date']['display'])
        self.partner.invalidate_recordset()
        reader = self.partner.with_user(self.user).with_context(lang='fr_CA', tz='America/Toronto')
        self.assertEqual(echo, _plain(pk_display(reader, 'write_date')))
        self.assertRegex(echo, r'^\d{1,2} \w+\.? \d{4} · \d{1,2} h \d{2}$')

    # UC-DTM5
    def test_styleguide_sample_in_french(self):
        with pk_no_apps(self.env):
            html = _plain(self.url_open('/pk/styleguide').text)
        self.assertIn('Date et heure', html)
        self.assertIn('1 janv. 2026 · 09 h 30', html)
