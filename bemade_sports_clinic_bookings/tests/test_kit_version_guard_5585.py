# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Toolkit task 5585: the bookings' upgrade checks the kit's version first.

The bookings list their app files in the kit's slim shell bundle
(``bemade_portal_kit.assets_shell``), which kit 19.0.1.21.0 defines and loads.

Acceptance criteria:

* UC-B1 The check is a ``0.0.0`` pre-migration (run first on every upgrade).
* UC-B2 On a kit older than 19.0.1.23.0 (task 1806: the calendar's first
  view) it raises ``PkKitVersionError`` naming this addon; on 19.0.1.23.0 it
  is a no-op.
* UC-B3 The check is the script's first statement.
"""
import ast
import importlib.util
import os

from odoo.modules.module import get_module_path
from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import mute_logger

from odoo.addons.bemade_portal_kit.tools.version_guard import PkKitVersionError

SCRIPT = os.path.join(
    get_module_path('bemade_sports_clinic_bookings'), 'migrations', '0.0.0', 'pre-kit-version-guard.py')


def load_script():
    spec = importlib.util.spec_from_file_location('scb_pre_kit_version_guard_5585', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@tagged('post_install', '-at_install')
class TestBookingsKitVersionGuard5585(TransactionCase):

    def _set_kit(self, version):
        self.env.cr.execute(
            "UPDATE ir_module_module SET latest_version = %s WHERE name = 'bemade_portal_kit'", (version,))

    # UC-B1
    def test_runs_first_on_every_upgrade(self):
        self.assertTrue(os.path.isfile(SCRIPT), SCRIPT)

    # UC-B2
    @mute_logger('odoo.addons.bemade_portal_kit.tools.version_guard')
    def test_needs_the_slim_shell(self):
        # Task 1806: the calendar's first view, kit 1.23.
        self._set_kit('19.0.1.22.0')
        with self.assertRaises(PkKitVersionError) as ctx:
            load_script().migrate(self.env.cr, '19.0.1.10.0')
        self.assertIn('bemade_sports_clinic_bookings needs bemade_portal_kit >= 19.0.1.23.0', str(ctx.exception))
        self._set_kit('19.0.1.23.0')
        self.assertIsNone(load_script().migrate(self.env.cr, '19.0.1.10.0'))

    # UC-B3
    def test_guard_is_the_first_statement(self):
        with open(SCRIPT) as f:
            tree = ast.parse(f.read())
        migrate = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'migrate')
        call = migrate.body[0].value
        self.assertEqual(call.func.id if isinstance(call.func, ast.Name) else call.func.attr, 'require_kit')
