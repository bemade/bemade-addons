# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5731: this version's « To-dos » entry hides itself for a user the
to-dos are off for, through the viewing user ``pk_visible_nav`` puts in its
ctx (``ctx['pk_user']``: kit 1.29). On an older kit the entry would show to
everyone: stop before anything changes, naming the command that upgrades
the kit too."""
from odoo.addons.bemade_portal_kit_activities.hooks import ACTIVITIES, ACTIVITIES_MIN_KIT
from odoo.addons.bemade_portal_kit.tools.version_guard import require_kit


def migrate(cr, version):
    require_kit(cr, ACTIVITIES_MIN_KIT, caller=ACTIVITIES)
