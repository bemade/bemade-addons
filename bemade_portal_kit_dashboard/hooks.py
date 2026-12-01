# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Install hook: the kit's version is checked (``require_kit``, task 5388), so
an upgrade that would install this addon over an older kit stops before
anything is written.

Task 5585: the minimum is the slim shell's (kit 1.21,
``PK_SHELL_MIN_VERSION``): this addon lists its app files in
``bemade_portal_kit.assets_shell``; upgrades check it too
(``migrations/<this version>/pre-migrate.py``).

Task 5543: the one-release adoption of the first consumer's dashboard
templates and the move of its layout column are gone."""
from odoo.addons.bemade_portal_kit.tools.version_guard import PK_SHELL_MIN_VERSION, require_kit

DASH = 'bemade_portal_kit_dashboard'


def pre_init_hook(env):
    require_kit(env.cr, PK_SHELL_MIN_VERSION, caller=DASH)
