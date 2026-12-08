# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1802 — the clinic on the kit's public chat-digest API (kit chat 1.6,
toolkit #5590) and the kit's early « back » check (kit 1.18.1, toolkit
#5589). Synthetic people only (``chat_common_1796``).

Acceptance criteria:

* UC-K1 The clinic no longer overrides the kit's digest internals
  (``_pk_chat_cron_digest``, ``_pk_chat_mail_members``): it answers the
  kit's hook ``_pk_chat_digest_held`` instead.
* UC-K2 ``_pk_chat_digest_held(user, now)`` is the summary's « still due »
  predicate: True for a staff user with the summary on, not decided today,
  before the send time + the grace; False once the summary is decided
  (sent or suppressed), past the grace, with the summary off, and for a
  client.
* UC-K3 Past the grace with no summary sent (the clinic's cron did not
  run), the kit's digest goes out.
* UC-K4 ``sc_back_stale.js`` is gone: the clinic ships no script in
  ``web.assets_frontend_minimal`` and the kit's ``pk_back_stale.js`` is
  there (the early « back » check).
* UC-K5 The clinic's upgrade requires kit >= 19.0.1.18.1 (since toolkit
  #5585, 19.0.1.21.0: the slim shell, above it).
"""
import importlib.util
import os
from datetime import datetime, timedelta

import pytz

from odoo.modules.module import get_module_path
from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import mute_logger

from odoo.addons.bemade_portal_kit.tools.version_guard import PkKitVersionError
from odoo.addons.bemade_sports_clinic.tests.chat_common_1796 import chat_people

GUARD = os.path.join(
    get_module_path('bemade_sports_clinic'), 'migrations', '0.0.0', 'pre-kit-version-guard.py')


def post(channel, user, body):
    return channel.with_user(user).sudo().message_post(
        body=body, message_type='comment', subtype_xmlid='mail.mt_comment')


@tagged('post_install', '-at_install')
class TestKitDigestApi1802(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        chat_people(cls)

    def setUp(self):
        super().setUp()
        self.kit = self.env['portal.kit']
        self.env['portal.kit.notification.pref'].create(
            {'user_id': self.cora.id, 'kind': 'chat.direct', 'mode': 'digest'})
        self.cora.sudo().digest_send_when_empty = True
        chat = self.kit.with_user(self.tess).pk_chat_start(self.cora.partner_id.id)
        post(chat, self.tess, 'Synthetic note 1802')
        self.tz = pytz.timezone('America/Toronto')
        self.day = datetime.now(self.tz).date() + timedelta(days=1)

    def _at(self, hour, minute=0):
        local = self.tz.localize(datetime.combine(self.day, datetime.min.time()).replace(hour=hour, minute=minute))
        return local.astimezone(pytz.utc).replace(tzinfo=None)

    def _kit_digest(self, user):
        return self.env['mail.mail'].search([
            ('recipient_ids', 'in', user.partner_id.ids), ('subject', '=', 'Your unread conversations')])

    def test_no_override_of_kit_internals(self):  # UC-K1
        for name in ('_pk_chat_cron_digest', '_pk_chat_mail_members'):
            owners = [cls._module for cls in type(self.kit).__mro__
                      if name in vars(cls) and getattr(cls, '_module', None)]
            self.assertNotIn('bemade_sports_clinic', owners, name)
            self.assertNotIn('bemade_sports_clinic_bookings', owners, name)
        owners = [cls._module for cls in type(self.kit).__mro__
                  if '_pk_chat_digest_held' in vars(cls) and getattr(cls, '_module', None)]
        self.assertIn('bemade_sports_clinic', owners)

    def test_held_while_the_summary_is_due(self):  # UC-K2
        self.assertTrue(self.kit._pk_chat_digest_held(self.cora, self._at(7, 30)))
        self.assertFalse(self.kit._pk_chat_digest_held(self.cleo, self._at(7, 30)), 'a client')
        self.assertFalse(self.kit._pk_chat_digest_held(self.cora, self._at(9, 30)), 'past the grace')

    def test_released_once_decided(self):  # UC-K2
        self.env['res.users']._cron_send_morning_digests(now=self._at(7, 30))
        self.assertFalse(self.kit._pk_chat_digest_held(self.cora, self._at(7, 31)))

    def test_released_when_summary_off(self):  # UC-K2
        self.env['portal.kit.notification.pref'].create(
            {'user_id': self.cora.id, 'kind': 'sc_daily_summary', 'mode': 'off'})
        self.assertFalse(self.kit._pk_chat_digest_held(self.cora, self._at(7, 30)))

    def test_past_the_grace_kit_digest(self):  # UC-K3
        self.kit._pk_chat_cron_digest(now=self._at(7, 30))
        self.assertFalse(self._kit_digest(self.cora), 'held inside the grace')
        self.kit._pk_chat_cron_digest(now=self._at(9, 30))
        self.assertEqual(len(self._kit_digest(self.cora)), 1)

    def test_back_check_is_the_kits(self):  # UC-K4
        self.assertFalse(os.path.exists(os.path.join(
            get_module_path('bemade_sports_clinic'), 'static', 'src', 'js', 'sc_back_stale.js')))
        files = [path for path, *_ in self.env['ir.asset']._get_asset_paths(
            'bemade_portal_kit.assets_shell_minimal', {})]  # task 5585: the slim shell's
        self.assertFalse([p for p in files if '/bemade_sports_clinic/' in p], files)
        self.assertTrue([p for p in files if p.endswith('bemade_portal_kit/static/src/js/pk_back_stale.js')], files)

    def _load_guard(self):
        spec = importlib.util.spec_from_file_location('sc_pre_kit_version_guard_1802', GUARD)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    @mute_logger('odoo.addons.bemade_portal_kit.tools.version_guard')
    def test_upgrade_needs_kit_1_18_1(self):  # UC-K5
        self.env.cr.execute(
            "UPDATE ir_module_module SET latest_version = '19.0.1.18.0' WHERE name = 'bemade_portal_kit'")
        with self.assertRaises(PkKitVersionError) as ctx:
            self._load_guard().migrate(self.env.cr, '19.0.2.3.1')
        # Task 1806: the minimum is kit 1.23 now (above 1.18.1).
        self.assertIn('>= 19.0.1.23.0', str(ctx.exception))
        self.env.cr.execute(
            "UPDATE ir_module_module SET latest_version = '19.0.1.23.0' WHERE name = 'bemade_portal_kit'")
        self.assertIsNone(self._load_guard().migrate(self.env.cr, '19.0.2.3.1'))
