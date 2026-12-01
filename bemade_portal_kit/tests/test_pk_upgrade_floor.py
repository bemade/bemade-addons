# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5543: the one-release migrations (kit 1.5 … 1.12) are gone, so a
database below kit 1.16 can no longer upgrade to this version directly.

Acceptance criteria:

* UC-F1 ``version_guard.require_upgraded_from(version, floor, module,
  through)`` raises a ``UserError`` naming the module, the installed version
  and the release to upgrade through first when ``version`` is older than
  ``floor``; it is a no-op at or above the floor, and when there is no
  installed version (a fresh install).
* UC-F2 The kit's ``19.0.1.19.0`` pre-migration stops an upgrade from a kit
  older than 19.0.1.16.0 with that message (« upgrade through kit
  19.0.1.18.1 first ») and lets 19.0.1.16.0 and later through.
"""
import importlib.util
import os

from odoo.exceptions import UserError
from odoo.modules.module import get_module_path
from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import mute_logger

from odoo.addons.bemade_portal_kit.tools.version_guard import require_upgraded_from

SCRIPT = os.path.join(get_module_path('bemade_portal_kit'), 'migrations', '19.0.1.19.0', 'pre-migrate.py')


def load_script():
    spec = importlib.util.spec_from_file_location('pk_pre_upgrade_floor_5543', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@tagged('post_install', '-at_install')
class TestPkUpgradeFloor(TransactionCase):

    # UC-F1
    @mute_logger('odoo.addons.bemade_portal_kit.tools.version_guard')
    def test_helper(self):
        with self.assertRaises(UserError) as ctx:
            require_upgraded_from('19.0.1.2.0', '19.0.1.5.0', 'pk_t_module', 'pk_t_module 19.0.1.4.0')
        message = str(ctx.exception)
        for part in ('pk_t_module', '19.0.1.2.0', '19.0.1.5.0', 'pk_t_module 19.0.1.4.0'):
            self.assertIn(part, message)
        for version in ('19.0.1.5.0', '19.0.1.6.0', '', None):
            with self.subTest(version=version):
                self.assertIsNone(require_upgraded_from(version, '19.0.1.5.0', 'pk_t_module', 'x'))

    # UC-F2
    @mute_logger('odoo.addons.bemade_portal_kit.tools.version_guard')
    def test_kit_migration_stops_below_1_16(self):
        self.assertTrue(os.path.isfile(SCRIPT), SCRIPT)
        for version in ('19.0.1.4.0', '19.0.1.12.0', '19.0.1.15.9'):
            with self.subTest(version=version), self.assertRaises(UserError) as ctx:
                load_script().migrate(self.env.cr, version)
            self.assertIn('bemade_portal_kit 19.0.1.18.1', str(ctx.exception))
            self.assertIn(version, str(ctx.exception))

    def test_kit_migration_passes_from_1_16(self):
        for version in ('19.0.1.16.0', '19.0.1.18.1'):
            with self.subTest(version=version):
                self.assertIsNone(load_script().migrate(self.env.cr, version))
