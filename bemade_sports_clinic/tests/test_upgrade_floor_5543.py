# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5543: the clinic's one-release migrations into the kit (19.0.1.139.0
… 19.0.1.148.0) are gone, so a database below clinic 19.0.1.149.0 can no
longer upgrade to this version directly.

Acceptance criteria:

* UC-F1 The ``19.0.2.3.4`` pre-migration stops an upgrade from a clinic
  older than 19.0.1.149.0 with a ``UserError`` naming the installed version
  and the releases to upgrade through first (bemade_sports_clinic 19.0.2.3.3
  with kit 19.0.1.18.1).
* UC-F2 From 19.0.1.149.0 and later it is a no-op.
* UC-F3 The removed migrations are gone (no script imports the kit's
  removed adoption names).
"""
import importlib.util
import os

from odoo.exceptions import UserError
from odoo.modules.module import get_module_path
from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import mute_logger

ROOT = get_module_path('bemade_sports_clinic')
SCRIPT = os.path.join(ROOT, 'migrations', '19.0.2.3.4', 'pre-migrate.py')


def load_script():
    spec = importlib.util.spec_from_file_location('sc_pre_upgrade_floor_5543', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@tagged('post_install', '-at_install')
class TestUpgradeFloor5543(TransactionCase):

    # UC-F1
    @mute_logger('odoo.addons.bemade_portal_kit.tools.version_guard')
    def test_old_clinic_stops(self):
        for version in ('19.0.1.133.11', '19.0.1.140.0', '19.0.1.148.0'):
            with self.subTest(version=version), self.assertRaises(UserError) as ctx:
                load_script().migrate(self.env.cr, version)
            message = str(ctx.exception)
            for part in (version, 'bemade_sports_clinic 19.0.2.3.3', 'bemade_portal_kit 19.0.1.18.1'):
                self.assertIn(part, message)

    # UC-F2
    def test_recent_clinic_passes(self):
        for version in ('19.0.1.149.0', '19.0.2.3.3'):
            with self.subTest(version=version):
                self.assertIsNone(load_script().migrate(self.env.cr, version))

    # UC-F3
    def test_removed_migrations_are_gone(self):
        names = os.listdir(os.path.join(ROOT, 'migrations'))
        for minor in range(139, 149):
            self.assertNotIn('19.0.1.%s.0' % minor, names)
