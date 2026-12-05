# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5696 (kit 1.25): a date as a reader sees it, in their language.

Acceptance criteria:

* UC-DT1 ``pk_format_date(env, value, lang)`` is babel's ``medium`` style:
  fr_CA and fr_FR « 4 déc. 2026 », en_US « Dec 4, 2026 »; an unknown
  language is English; ``lang`` defaults to ``env.lang``.
* UC-DT2 A date, its ISO string, a naive-UTC datetime or its string: a
  datetime is the date in the time zone (``tz``, else the context's, else
  the user's, else UTC): 2026-12-05 03:30 UTC is 4 Dec in Toronto.
* UC-DT3 Empty (False, None, '') or unreadable: ''.
* UC-DT4 ``pk_display`` of a Date field echoes the same string (the save
  route's display), in the record's language.
* UC-DT5 The shell's render helpers carry ``pk_date(value)``; the calendar
  shares the helper's locale parse (``pk_locale``).
* UC-DT6 No kit template formats a date with Odoo's ``date`` widget or a
  ``t-field`` on a date: the account pages use ``pk_date``.
Synthetic data only.
"""
import os
import re
from datetime import date, datetime

from odoo.modules.module import get_module_path
from odoo.tests import TransactionCase, tagged

from odoo.addons.bemade_portal_kit.controllers.pk_app import pk_render_helpers
from odoo.addons.bemade_portal_kit.tools import calendar as pk_calendar_tools
from odoo.addons.bemade_portal_kit.tools import pk_display, pk_format_date, pk_locale

DAY = date(2026, 12, 4)


@tagged('post_install', '-at_install')
class TestPkDates(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for code in ('fr_CA', 'fr_FR'):
            cls.env['res.lang']._activate_lang(code)

    # UC-DT1
    def test_medium_per_language(self):
        self.assertEqual(pk_format_date(self.env, DAY, 'fr_CA'), '4 déc. 2026')
        self.assertEqual(pk_format_date(self.env, DAY, 'fr_FR'), '4 déc. 2026')
        self.assertEqual(pk_format_date(self.env, DAY, 'en_US'), 'Dec 4, 2026')
        self.assertEqual(pk_format_date(self.env, DAY, 'xx_YY'), 'Dec 4, 2026')
        self.assertEqual(pk_format_date(self.env['base'].with_context(lang='fr_CA').env, DAY), '4 déc. 2026')
        self.assertEqual(pk_format_date(self.env['base'].with_context(lang='en_US').env, DAY), 'Dec 4, 2026')
        self.assertEqual(pk_format_date(self.env, DAY, 'fr_CA', fmt='long'), '4 décembre 2026')

    # UC-DT2
    def test_values_and_time_zone(self):
        env = self.env
        self.assertEqual(pk_format_date(env, '2026-12-04', 'fr_CA'), '4 déc. 2026')
        late = datetime(2026, 12, 5, 3, 30)  # naive UTC, as Odoo stores it
        self.assertEqual(pk_format_date(env, late, 'fr_CA', tz='America/Toronto'), '4 déc. 2026')
        self.assertEqual(pk_format_date(env, late, 'fr_CA', tz='UTC'), '5 déc. 2026')
        self.assertEqual(pk_format_date(env, '2026-12-05 03:30:00', 'en_US', tz='America/Toronto'), 'Dec 4, 2026')
        toronto = env['base'].with_context(tz='America/Toronto').env
        self.assertEqual(pk_format_date(toronto, late, 'en_US'), 'Dec 4, 2026')
        self.env.user.tz = 'America/Toronto'
        self.assertEqual(pk_format_date(env['base'].with_context(tz=False).env, late, 'en_US'), 'Dec 4, 2026')
        self.assertEqual(pk_format_date(env, late, 'en_US', tz='No/Such_Zone'), 'Dec 5, 2026')

    # UC-DT3
    def test_empty(self):
        for value in (False, None, '', '   ', 'not a date'):
            with self.subTest(value=value):
                self.assertEqual(pk_format_date(self.env, value, 'fr_CA'), '')

    # UC-DT4
    def test_display_of_a_date_field(self):
        activity = self.env['mail.activity'].create({
            'res_model_id': self.env['ir.model']._get_id('res.partner'),
            'res_id': self.env.user.partner_id.id,
            'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
            'summary': 'Synthetic date echo',
            'user_id': self.env.user.id,
            'date_deadline': DAY,
        })
        self.assertEqual(pk_display(activity.with_context(lang='fr_CA'), 'date_deadline'), '4 déc. 2026')
        self.assertEqual(pk_display(activity.with_context(lang='en_US'), 'date_deadline'), 'Dec 4, 2026')

    # UC-DT5
    def test_render_helper_and_calendar_locale(self):
        self.assertIn('pk_date', pk_render_helpers())
        self.assertIs(pk_calendar_tools.pk_locale, pk_locale)
        self.assertEqual(str(pk_locale('sr@latin')), 'sr')
        self.assertEqual(str(pk_locale(False)), 'en_US')

    # UC-DT6
    def test_no_odoo_date_widget_in_kit_templates(self):
        views = os.path.join(get_module_path('bemade_portal_kit'), 'views')
        for name in sorted(os.listdir(views)):
            if not name.endswith('.xml'):
                continue
            with open(os.path.join(views, name), encoding='utf-8') as handle:
                arch = handle.read()
            with self.subTest(view=name):
                self.assertNotRegex(arch, r"'widget':\s*'date")
                self.assertFalse(re.findall(r't-field="[^"]*(date|_on)"', arch))
        with open(os.path.join(views, 'pk_app_account.xml'), encoding='utf-8') as handle:
            arch = handle.read()
        for expr in ('pk_date(td.create_date)', 'pk_date(key.create_date)', 'pk_date(key.expiration_date)'):
            self.assertIn(expr, arch)
