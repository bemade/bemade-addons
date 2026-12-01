# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5543: the clinic's one-release migrations into the portal kit
(19.0.1.139.0 … 19.0.1.148.0: views adopted, data moved) are gone. A
database below clinic 19.0.1.149.0 stops here: upgrade it through
bemade_sports_clinic 19.0.2.3.3 with bemade_portal_kit 19.0.1.18.1 first."""
from odoo.addons.bemade_portal_kit.tools.version_guard import require_upgraded_from

SC_UPGRADE_FLOOR = '19.0.1.149.0'


def migrate(cr, version):
    require_upgraded_from(
        version, SC_UPGRADE_FLOOR, 'bemade_sports_clinic',
        'bemade_sports_clinic 19.0.2.3.3 with bemade_portal_kit 19.0.1.18.1')
