# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5588: the install hook checks the kit's version first.

Acceptance criteria:

* UC-G1 On a database whose kit is older than 1.18.0, the install hook
  raises ``PkKitVersionError`` before anything is written.
* UC-G2 The kit's version check is the hook's first statement.
* UC-G3 On a database whose kit is new enough, the hook runs.
* UC-G4 (task 5585) The install hook needs the slim shell's kit,
  19.0.1.21.0 (``PK_SHELL_MIN_VERSION``): kit 19.0.1.20.0 stops it.
* UC-G5 (task 5585) The upgrade to this version checks the same minimum
  first (``migrations/19.0.1.1.0/pre-migrate.py``).
* UC-G6 (task 5694) The install hook and the upgrade to 19.0.1.4.0 need
  kit 19.0.1.24.0 (``_pk_app_live``): kit 19.0.1.23.1 stops both. Since
  task 5696 they need 19.0.1.25.0 (the constant they share).
* UC-G7 (task 5696) The upgrade to 19.0.1.5.0 needs kit 19.0.1.25.0
  (``pk_format_date``): kit 19.0.1.24.0 stops it and the install hook.
  Since task 5691 they need 19.0.1.26.0 (the constant they share).
* UC-G8 (task 5691) The upgrade to 19.0.1.6.0 needs kit 19.0.1.26.0
  (the attachments): kit 19.0.1.25.0 stops it and the install hook.
* UC-G9 (task 5731) The upgrade to 19.0.1.8.0 needs kit 19.0.1.29.0
  (``ctx['pk_user']`` in ``pk_visible_nav``): kit 19.0.1.28.0 stops it and
  the install hook. Since then every check above needs 19.0.1.29.0 (the
  constant they share).
"""
import ast
import inspect

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import mute_logger

from odoo.addons.bemade_portal_kit.tools.version_guard import PkKitVersionError
from odoo.addons.bemade_portal_kit_activities import hooks


def first_call_name(func):
    body = ast.parse(inspect.getsource(func)).body[0].body
    stmt = body[0]
    if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
        stmt = body[1]  # a docstring
    call = stmt.value
    return call.func.id if isinstance(call.func, ast.Name) else call.func.attr


@tagged('post_install', '-at_install')
class TestPkActivityVersionGuard(TransactionCase):

    def _set_kit(self, version):
        self.env.cr.execute(
            "UPDATE ir_module_module SET latest_version = %s WHERE name = 'bemade_portal_kit'", (version,))

    # UC-G1
    @mute_logger('odoo.addons.bemade_portal_kit.tools.version_guard')
    def test_old_kit_stops(self):
        self._set_kit('19.0.1.17.0')
        with self.assertRaises(PkKitVersionError) as ctx:
            hooks.pre_init_hook(self.env)
        self.assertIn('bemade_portal_kit_activities needs bemade_portal_kit >= 19.0.1.29.0', str(ctx.exception))

    # UC-G2
    def test_guard_is_the_first_statement(self):
        self.assertEqual(first_call_name(hooks.pre_init_hook), 'require_kit')
        self.assertEqual(hooks.ACTIVITIES_MIN_KIT, '19.0.1.29.0')  # task 5731: pk_user in the nav ctx

    # UC-G3
    def test_new_enough_kit_runs(self):
        self._set_kit('19.0.1.29.0')
        self.assertIsNone(hooks.pre_init_hook(self.env))

    # UC-G4 (task 5585)
    @mute_logger('odoo.addons.bemade_portal_kit.tools.version_guard')
    def test_install_needs_the_slim_shell(self):
        self._set_kit('19.0.1.20.0')
        with self.assertRaises(PkKitVersionError) as ctx:
            hooks.pre_init_hook(self.env)
        self.assertIn('bemade_portal_kit_activities needs bemade_portal_kit >= 19.0.1.29.0', str(ctx.exception))
        self._set_kit('19.0.1.29.0')
        self.assertIsNone(hooks.pre_init_hook(self.env))

    # UC-G5 (task 5585)
    @mute_logger('odoo.addons.bemade_portal_kit.tools.version_guard')
    def test_upgrade_needs_the_slim_shell(self):
        import importlib.util
        import os
        from odoo.modules.module import get_module_path
        path = os.path.join(get_module_path('bemade_portal_kit_activities'), 'migrations', '19.0.1.1.1', 'pre-migrate.py')
        spec = importlib.util.spec_from_file_location('pk_activities_pre_migrate_5585', path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        self.assertEqual(first_call_name(migration.migrate), 'require_kit')
        self._set_kit('19.0.1.20.0')
        with self.assertRaises(PkKitVersionError) as ctx:
            migration.migrate(self.env.cr, '19.0.1.0.0')
        self.assertIn('bemade_portal_kit_activities needs bemade_portal_kit >= 19.0.1.21.0', str(ctx.exception))
        self._set_kit('19.0.1.21.0')
        self.assertIsNone(migration.migrate(self.env.cr, '19.0.1.0.0'))

    # UC-G6 (task 5694)
    @mute_logger('odoo.addons.bemade_portal_kit.tools.version_guard')
    def test_needs_app_live(self):
        import importlib.util
        import os
        from odoo.modules.module import get_module_path
        path = os.path.join(get_module_path('bemade_portal_kit_activities'), 'migrations', '19.0.1.4.0', 'pre-migrate.py')
        spec = importlib.util.spec_from_file_location('pk_activities_pre_migrate_5694', path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        self.assertEqual(first_call_name(migration.migrate), 'require_kit')
        self._set_kit('19.0.1.23.1')
        for run in (lambda: hooks.pre_init_hook(self.env), lambda: migration.migrate(self.env.cr, '19.0.1.3.0')):
            with self.assertRaises(PkKitVersionError) as ctx:
                run()
            self.assertIn('bemade_portal_kit_activities needs bemade_portal_kit >= 19.0.1.29.0', str(ctx.exception))
        self._set_kit('19.0.1.29.0')
        self.assertIsNone(hooks.pre_init_hook(self.env))
        self.assertIsNone(migration.migrate(self.env.cr, '19.0.1.3.0'))

    # UC-G7 (task 5696)
    @mute_logger('odoo.addons.bemade_portal_kit.tools.version_guard')
    def test_needs_format_date(self):
        import importlib.util
        import os
        from odoo.modules.module import get_module_path
        path = os.path.join(get_module_path('bemade_portal_kit_activities'), 'migrations', '19.0.1.5.0', 'pre-migrate.py')
        spec = importlib.util.spec_from_file_location('pk_activities_pre_migrate_5696', path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        self.assertEqual(first_call_name(migration.migrate), 'require_kit')
        self._set_kit('19.0.1.24.0')
        for run in (lambda: hooks.pre_init_hook(self.env), lambda: migration.migrate(self.env.cr, '19.0.1.4.0')):
            with self.assertRaises(PkKitVersionError) as ctx:
                run()
            self.assertIn('bemade_portal_kit_activities needs bemade_portal_kit >= 19.0.1.29.0', str(ctx.exception))
        self._set_kit('19.0.1.29.0')
        self.assertIsNone(hooks.pre_init_hook(self.env))
        self.assertIsNone(migration.migrate(self.env.cr, '19.0.1.4.0'))

    # UC-G8 (task 5691)
    @mute_logger('odoo.addons.bemade_portal_kit.tools.version_guard')
    def test_needs_attachments(self):
        import importlib.util
        import os
        from odoo.modules.module import get_module_path
        path = os.path.join(get_module_path('bemade_portal_kit_activities'), 'migrations', '19.0.1.6.0', 'pre-migrate.py')
        spec = importlib.util.spec_from_file_location('pk_activities_pre_migrate_5691', path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        self.assertEqual(first_call_name(migration.migrate), 'require_kit')
        self._set_kit('19.0.1.25.0')
        for run in (lambda: hooks.pre_init_hook(self.env), lambda: migration.migrate(self.env.cr, '19.0.1.5.0')):
            with self.assertRaises(PkKitVersionError) as ctx:
                run()
            self.assertIn('bemade_portal_kit_activities needs bemade_portal_kit >= 19.0.1.29.0', str(ctx.exception))
        self._set_kit('19.0.1.29.0')
        self.assertIsNone(hooks.pre_init_hook(self.env))
        self.assertIsNone(migration.migrate(self.env.cr, '19.0.1.5.0'))

    # UC-G9 (task 5731)
    @mute_logger('odoo.addons.bemade_portal_kit.tools.version_guard')
    def test_needs_nav_pk_user(self):
        import importlib.util
        import os
        from odoo.modules.module import get_module_path
        path = os.path.join(get_module_path('bemade_portal_kit_activities'), 'migrations', '19.0.1.8.0', 'pre-migrate.py')
        spec = importlib.util.spec_from_file_location('pk_activities_pre_migrate_5731', path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        self.assertEqual(first_call_name(migration.migrate), 'require_kit')
        self._set_kit('19.0.1.28.0')
        for run in (lambda: hooks.pre_init_hook(self.env), lambda: migration.migrate(self.env.cr, '19.0.1.7.0')):
            with self.assertRaises(PkKitVersionError) as ctx:
                run()
            self.assertIn('bemade_portal_kit_activities needs bemade_portal_kit >= 19.0.1.29.0', str(ctx.exception))
        self._set_kit('19.0.1.29.0')
        self.assertIsNone(hooks.pre_init_hook(self.env))
        self.assertIsNone(migration.migrate(self.env.cr, '19.0.1.7.0'))
