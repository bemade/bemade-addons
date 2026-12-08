# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Toolkit task 5585: stop an upgrade of the bookings over a kit older than
the slim shell (19.0.1.21.0, ``PK_SHELL_MIN_VERSION``).

This addon lists its app files in ``bemade_portal_kit.assets_shell``; on an
older kit they would land in a bundle no page loads. A ``0.0.0`` script runs
on every upgrade of this module, first among its pre-migrations, and stops
the run before anything is written, naming the command that does it right
(upgrade the kit in the same run). Not run on a fresh install (the clinic,
a dependency, is installed first and its own guard has checked the kit).

Task 1806: kit >= 19.0.1.23.0, the calendar's first view
(``portal.kit._pk_calendar_week`` / ``_pk_calendar_initial``).
"""
from odoo.addons.bemade_portal_kit.tools.version_guard import require_kit

SCB_KIT_MIN_VERSION = '19.0.1.23.0'


def migrate(cr, version):
    require_kit(cr, SCB_KIT_MIN_VERSION, caller='bemade_sports_clinic_bookings')
