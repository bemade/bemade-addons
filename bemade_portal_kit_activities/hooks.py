# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Install hook: the kit's version is checked first (``require_kit``): the
to-dos need the kit's notification preferences and the save spec of
``mail.activity`` (kit 1.18), its slim shell (1.21), ``_pk_app_live``
(1.24, task 5694), ``pk_format_date`` (1.25, task 5696) and the
attachments (1.26, task 5691) and the viewing user in the nav's ctx
(``ctx['pk_user']``, 1.29, task 5731), so an install
over an older kit stops before
anything is written.

After install (task 5647): the to-dos' phone switch on for the users who
already get phone notifications (``post_init_hook``)."""
from odoo.addons.bemade_portal_kit.tools.version_guard import require_kit

ACTIVITIES = 'bemade_portal_kit_activities'
# Task 5585: the slim shell's bundles (kit 1.21). Task 5694: the gate reads
# ``portal.kit._pk_app_live`` (kit 1.24). Task 5696: the dates use
# ``tools.pk_format_date`` (kit 1.25). Task 5691: the card's files use
# ``pk_attachments`` / ``_pk_attachment_specs`` (kit 1.26). Task 5731: the
# « To-dos » entry's per-user gate reads ``ctx['pk_user']`` (kit 1.29).
# Upgrades check it too.
ACTIVITIES_MIN_KIT = '19.0.1.29.0'


def pre_init_hook(env):
    require_kit(env.cr, ACTIVITIES_MIN_KIT, caller=ACTIVITIES)


def post_init_hook(env):
    """Task 5647: the users who already get phone notifications get the
    to-dos' phone switch on."""
    env['portal.kit']._pk_activity_push_backfill()
