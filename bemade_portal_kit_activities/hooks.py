# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Install hook: the kit's version is checked first (``require_kit``): the
to-dos need the kit's notification preferences and the save spec of
``mail.activity`` (kit 1.18), so an install over an older kit stops before
anything is written.

After install (task 5647): the to-dos' phone switch on for the users who
already get phone notifications (``post_init_hook``)."""
from odoo.addons.bemade_portal_kit.tools.version_guard import require_kit

ACTIVITIES = 'bemade_portal_kit_activities'
ACTIVITIES_MIN_KIT = '19.0.1.18.0'


def pre_init_hook(env):
    require_kit(env.cr, ACTIVITIES_MIN_KIT, caller=ACTIVITIES)


def post_init_hook(env):
    """Task 5647: the users who already get phone notifications get the
    to-dos' phone switch on."""
    env['portal.kit']._pk_activity_push_backfill()
