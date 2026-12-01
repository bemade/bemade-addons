# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5543: the kit's one-release migrations (19.0.1.5.0 … 19.0.1.12.0, the
first consumer's views and data moved into the kit) are gone. A database
below kit 19.0.1.16.0 stops here: upgrade it through kit 19.0.1.18.1 first."""
from odoo.addons.bemade_portal_kit.tools.version_guard import require_upgraded_from

PK_UPGRADE_FLOOR = '19.0.1.16.0'


def migrate(cr, version):
    require_upgraded_from(version, PK_UPGRADE_FLOOR, 'bemade_portal_kit', 'bemade_portal_kit 19.0.1.18.1')
