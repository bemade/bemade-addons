# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5585: this version registers its app files in the kit's slim shell
bundles (``bemade_portal_kit.assets_shell``), which kit 1.21 defines and
loads. On an older kit they would land in a bundle no page loads: stop
before anything changes, naming the command that upgrades the kit too."""
from odoo.addons.bemade_portal_kit.tools.version_guard import PK_SHELL_MIN_VERSION, require_kit


def migrate(cr, version):
    require_kit(cr, PK_SHELL_MIN_VERSION, caller='bemade_portal_kit_activities')
