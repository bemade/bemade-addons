# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5585: no installed add-on or consumer of the kit leaves an app file in
``web.assets_frontend`` only (the slim shell's silent trap: such a file does
not load on the app pages).

Acceptance criteria:

* UC-A1 On this database, every module depending on the kit (directly or
  not) lists each of its ``web.assets_frontend`` / ``_minimal`` files in a
  shell bundle too, or declares it website-only in its manifest key
  ``pk_frontend_only_assets``.
* UC-A2 A synthetic consumer listing a file only in ``web.assets_frontend``
  is reported (module, bundle, path); the same file in a shell bundle (its
  own or, by glob, any module's), or declared in ``pk_frontend_only_assets``,
  is not.
* UC-A3 Only kit dependents are checked (also through another module), the
  kit included; a module outside the kit's tree is never reported.
* UC-A4 Entries that add no file (``include``, ``remove``) and non-frontend
  files are ignored; directive tuples (``prepend``, ``after``…) are read for
  their path.
"""
from odoo.modules.module import get_manifest
from odoo.tests import TransactionCase, tagged

from odoo.addons.bemade_portal_kit.tools.shell_assets import (
    pk_frontend_only_leaks, pk_kit_dependents,
)

KIT = 'bemade_portal_kit'
SHELL = 'bemade_portal_kit.assets_shell'
FRONT = 'web.assets_frontend'


def fake(depends=(), assets=None, **extra):
    return dict({'depends': list(depends), 'assets': assets or {}}, **extra)


@tagged('post_install', '-at_install')
class TestPkShellAssetsGuard(TransactionCase):

    # UC-A1
    def test_no_installed_dependent_leaves_an_app_file_behind(self):
        names = self.env['ir.module.module'].search([('state', '=', 'installed')]).mapped('name')
        manifests = {name: get_manifest(name) or {} for name in names}
        self.assertIn(KIT, pk_kit_dependents(manifests))
        leaks = pk_frontend_only_leaks(manifests)
        self.assertEqual(leaks, [], (
            'These files are listed in web.assets_frontend only, so they do not load on the '
            'kit\'s app pages (slim shell, kit 1.21). List each in bemade_portal_kit.assets_shell, '
            'or, if it is meant for website / stock portal pages only, in the module\'s manifest '
            'key pk_frontend_only_assets: %s' % leaks))

    # UC-A2
    def test_synthetic_leak_is_reported(self):
        app_js = 'x_consumer/static/src/js/app.js'
        manifests = {
            KIT: fake(['web'], {SHELL: ['bemade_portal_kit/static/src/js/pk_fetch.js']}),
            'x_consumer': fake([KIT], {FRONT: [app_js]}),
        }
        self.assertEqual(pk_frontend_only_leaks(manifests), [('x_consumer', FRONT, app_js)])
        # In both bundles: loads on the shell, fine.
        manifests['x_consumer']['assets'][SHELL] = [app_js]
        self.assertEqual(pk_frontend_only_leaks(manifests), [])
        # Covered by another module's shell glob.
        del manifests['x_consumer']['assets'][SHELL]
        manifests['x_shell_glob'] = fake([KIT], {SHELL: ['x_consumer/static/src/**/*']})
        self.assertEqual(pk_frontend_only_leaks(manifests), [])
        del manifests['x_shell_glob']
        # Declared website-only on purpose (path or glob).
        manifests['x_consumer']['pk_frontend_only_assets'] = [app_js]
        self.assertEqual(pk_frontend_only_leaks(manifests), [])
        manifests['x_consumer']['pk_frontend_only_assets'] = ['x_consumer/static/src/js/*']
        self.assertEqual(pk_frontend_only_leaks(manifests), [])
        # The declaration covers its own paths only.
        other = 'x_consumer/static/src/scss/app.scss'
        manifests['x_consumer']['assets'][FRONT].append(other)
        self.assertEqual(pk_frontend_only_leaks(manifests), [('x_consumer', FRONT, other)])

    # UC-A3
    def test_only_kit_dependents(self):
        manifests = {
            KIT: fake(['web'], {FRONT: ['bemade_portal_kit/static/src/js/stray.js']}),
            'x_addon': fake([KIT]),
            'x_indirect': fake(['x_addon'], {'web.assets_frontend_minimal': ['x_indirect/static/a.js']}),
            'x_unrelated': fake(['portal'], {FRONT: ['x_unrelated/static/b.js']}),
        }
        self.assertEqual(pk_kit_dependents(manifests), {KIT, 'x_addon', 'x_indirect'})
        self.assertEqual(pk_frontend_only_leaks(manifests), [
            (KIT, FRONT, 'bemade_portal_kit/static/src/js/stray.js'),
            ('x_indirect', 'web.assets_frontend_minimal', 'x_indirect/static/a.js'),
        ])

    # UC-A4
    def test_directives(self):
        manifests = {
            KIT: fake(['web']),
            'x_c': fake([KIT], {FRONT: [
                ('include', 'web._assets_helpers'),
                ('remove', 'x_c/static/old.js'),
                'x_c/static/description/icon.png',
                ('prepend', 'x_c/static/first.scss'),
                ('after', 'web/static/a.js', 'x_c/static/after.js'),
            ]}),
        }
        self.assertEqual(pk_frontend_only_leaks(manifests), [
            ('x_c', FRONT, 'x_c/static/first.scss'),
            ('x_c', FRONT, 'x_c/static/after.js'),
        ])
