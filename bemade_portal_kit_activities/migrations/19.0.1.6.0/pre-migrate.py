# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5691: this version's card shows the kit's attachments
(``pk_attachments``, ``_pk_attachment_specs``: kit 1.26). On an older kit
every to-do page would fail: stop before anything changes, naming the
command that upgrades the kit too."""
from odoo.addons.bemade_portal_kit_activities.hooks import ACTIVITIES, ACTIVITIES_MIN_KIT
from odoo.addons.bemade_portal_kit.tools.version_guard import require_kit


def migrate(cr, version):
    require_kit(cr, ACTIVITIES_MIN_KIT, caller=ACTIVITIES)
