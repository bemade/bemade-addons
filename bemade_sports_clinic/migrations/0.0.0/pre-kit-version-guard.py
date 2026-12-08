# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5388: stop an upgrade of the clinic over an older kit before any
pre-migration moves kit data.

A ``0.0.0`` script runs on every upgrade of this module, FIRST among its
pre-migrations (Odoo's ``MigrationManager``), so the versioned ones that
adopt views and move columns into the kit never run against an old kit.
When the kit is upgraded in the same run, it loads first and the check
passes. Not run on a fresh install.

Task 1802: kit >= 19.0.1.18.1, whose ``pk_back_stale.js`` replaces the
clinic's own early « back » check (deleted).

Toolkit task 5585: kit >= 19.0.1.21.0 (``PK_SHELL_MIN_VERSION``), whose slim
shell bundles carry the clinic's app styles and scripts.

Task 1806: kit >= 19.0.1.23.0 — lazy bodies that behave like inline ones
(1.22: the cards' medical popups, the home's injury cards) and the
calendar's first view (1.23: ``_pk_calendar_week`` / ``_pk_calendar_initial``).

Task 1807: kit >= 19.0.1.27.0 — the to-dos' hooks of bemade_portal_kit_activities
1.7 (view domain, linked records, standalone app, files on the card, « Postpone »)
need the kit's files (1.26) and locale dates (1.25 / 1.27). Upgrading the kit
upgrades bemade_portal_kit_activities with it (a kit dependent).
"""
from odoo.addons.bemade_portal_kit.tools.version_guard import require_kit

# Task 1802: the kit's early « back » check (toolkit #5589), 19.0.1.18.1;
# toolkit #5585: the slim shell bundles, 19.0.1.21.0; task 1806: lazy
# bodies + the calendar's first view (toolkit #5654 / #5655), 19.0.1.23.0;
# task 1807: the to-dos 1.7 hooks, files and locale dates, 19.0.1.27.0.
SC_KIT_MIN_VERSION = '19.0.1.27.0'


def migrate(cr, version):
    require_kit(cr, minimum=SC_KIT_MIN_VERSION, caller='bemade_sports_clinic')
