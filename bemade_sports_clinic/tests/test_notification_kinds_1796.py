# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1796 — « Settings › Notifications » holds every e-mail choice of the
staff app. Synthetic people only.

Acceptance criteria:

* UC-P1 The staff app lists « Daily summary » (digest / off, default
  digest) and the chat kinds (direct messages default « each »); the
  client app lists the chat kinds but not the daily summary.
* UC-P2 The old « Receive the daily summary » switch is gone from
  « Settings », and the user can no longer write the old field.
* UC-P3 The morning summary cron skips a user whose choice is « off » and
  sends to one on the default.
* UC-P4 The migration writes « off » only for a user who had turned the
  summary off, keeps an existing choice, and is idempotent.
"""
import importlib.util
from datetime import datetime, time
import os
from unittest.mock import patch

from lxml import html as lxml_html

from odoo.exceptions import AccessError
from odoo.tests import HttpCase, TransactionCase, tagged

from odoo.addons.bemade_sports_clinic.models.sc_app_nav import SC_APP, SC_CLIENT_APP
from odoo.addons.bemade_sports_clinic.tests.chat_common_1796 import chat_people

KIND = 'sc_daily_summary'


def load_migration():
    path = os.path.join(os.path.dirname(__file__), '..', 'migrations', '19.0.2.3.0', 'post-migrate.py')
    spec = importlib.util.spec_from_file_location('sc_migration_1796', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@tagged('post_install', '-at_install')
class TestNotificationKinds1796(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        chat_people(cls)

    def _rows(self, user, app):
        return {row['key']: row for row in self.env['portal.kit'].with_user(user).pk_notification_rows(user, app)}

    def test_staff_rows(self):  # UC-P1
        rows = self._rows(self.cora, SC_APP)
        self.assertIn(KIND, rows)
        self.assertEqual([mode for mode, _label in rows[KIND]['modes']], ['digest', 'off'])
        self.assertEqual(rows[KIND]['current'], 'digest')
        self.assertEqual(rows['chat.direct']['current'], 'each')
        self.assertEqual(self.oscar._pk_notification_mode(KIND), 'digest', 'internal users: on too')

    def test_client_rows(self):  # UC-P1
        rows = self._rows(self.cleo, SC_CLIENT_APP)
        self.assertNotIn(KIND, rows)
        self.assertIn('chat.direct', rows)

    def test_old_field_not_writable(self):  # UC-P2
        with self.assertRaises(AccessError):
            self.cora.with_user(self.cora).write({'digest_daily_enabled': False})

    def test_cron_respects_off(self):  # UC-P3
        Users = self.env['res.users']
        sent = []

        def fake_send(user, *args, **kwargs):
            sent.append(user)

        self.env['portal.kit.notification.pref'].create({'user_id': self.cora.id, 'kind': KIND, 'mode': 'off'})
        eligible = self.cora | self.tess
        with patch.object(type(Users), '_digest_eligible_users', lambda self: eligible), \
                patch.object(type(Users), '_digest_build_for_user', lambda self, *a: (['line'], [])), \
                patch.object(type(Users), '_digest_has_content', lambda self, *a: True), \
                patch.object(type(Users), '_digest_send_one', fake_send), \
                patch.object(type(Users), '_digest_morning_send_time', lambda self: time(0, 0)):
            Users._cron_send_morning_digests(now=datetime(2026, 11, 20, 15, 0))
        self.assertNotIn(self.cora, sent)
        self.assertIn(self.tess, sent)

    def test_migration(self):  # UC-P4
        Pref = self.env['portal.kit.notification.pref'].sudo()
        self.env.cr.execute('UPDATE res_users SET digest_daily_enabled = false WHERE id IN %s',
                            [(self.cora.id, self.tess.id)])
        Pref.create({'user_id': self.tess.id, 'kind': KIND, 'mode': 'digest'})
        migration = load_migration()
        migration.migrate(self.env.cr, '19.0.2.2.0')
        migration.migrate(self.env.cr, '19.0.2.2.0')
        self.env.invalidate_all()
        self.assertEqual(Pref.search([('user_id', '=', self.cora.id), ('kind', '=', KIND)]).mode, 'off')
        self.assertEqual(Pref.search([('user_id', '=', self.tess.id), ('kind', '=', KIND)]).mode, 'digest')
        self.assertFalse(Pref.search([('user_id', '=', self.hana.id), ('kind', '=', KIND)]))
        self.assertEqual(self.cora._pk_notification_mode(KIND), 'off')


@tagged('post_install', '-at_install')
class TestNotificationSettingsPage1796(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        chat_people(cls)

    def test_settings_page(self):  # UC-P1, UC-P2
        self.authenticate('sc1796.cora', 'sc1796.cora-pw-1796')
        resp = self.url_open('/my/app/settings')
        self.assertEqual(resp.status_code, 200)
        tree = lxml_html.fromstring(resp.text)
        self.assertFalse(tree.xpath('//*[@id="sc_morning_summary"]'))
        self.assertFalse(tree.xpath('//input[@name="sc_name" or @name="digest_daily_enabled"]'))
        kinds = tree.xpath('//section[@id="pk_notifications"]//input[@name="kind"]/@value')
        self.assertIn(KIND, kinds)
        self.assertIn('chat.direct', kinds)
